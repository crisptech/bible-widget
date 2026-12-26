"""Work out when each verse begins in the recordings of the Berean Standard Bible, into study/times_<reader>.txt.

    python tools/make_verse_times.py <folder> [reader ...]

<folder>/mp3/<reader>/ holds a reader's 1,189 files from https://openbible.com/audio/<reader>/, and <folder>/model/
the speech model facebook/wav2vec2-base-960h (Apache 2.0). What was worked out for each chapter is kept in
<folder>/times/, so it can be interrupted. Needs torch, transformers, numba, FFmpeg and a graphics card; about
15 minutes for each reader. Run it again when a reader's files or the Bible's text change.

The model hears letters. The path through the chapter that fits its text best (Viterbi, CTC) says when each
letter is read. Between the verses, before the first and after the last, anything else may be heard: the name
of the chapter, or a word of an earlier edition. A verse begins in the quietest moment just before its first letter.

The file has a line for each chapter, as recordings.Chapter reads it, or "-" for a file that holds another
chapter: a few of Jordan Scott Gilbert's do, and he leaves out a few verses."""

import concurrent.futures
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

import numba
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bible_loader as bl  # noqa: E402
import verses  # noqa: E402
from settings import READERS, RECORDED_BIBLE  # noqa: E402

RATE, STEP = 16000, 320  # samples in a second, and for each frame of the model (0.02 s)
WINDOW, MARGIN = 30 * RATE, 125 * STEP  # heard at once; and at each end of that, left to the next window
ANYTHING, PENALTY = -2, 0.15  # the letter that stands for any sound, and what a frame of it costs
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen").split()
NOT_READ = -6  # a verse that fits this badly is not there; others were heard to be, in other words
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()


def in_words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")
    size, name = (100, " hundred") if n < 1000 else (1000, " thousand")
    return in_words(n // size) + name + (" " + in_words(n % size) if n % size else "")


def letters(text):
    """The text as the model writes what it hears: capitals and apostrophes, "|" between words."""
    text = re.sub(r"\d[\d,]*\d|\d", lambda m: f" {in_words(int(m[0].replace(',', '')))} ", text)
    text = re.sub(r"[^A-Z' ]", " ", text.replace("\u2019", "'").upper())
    return "|".join(word for word in (w.strip("'") for w in text.split()) if word)


@numba.njit(cache=True)
def best_path(heard, anything, labels, band):
    """The label of each frame. labels has a blank (0) before, between and after the letters. Only paths
    within `band` labels of an even pace are tried."""
    frames, count = len(heard), len(labels)
    back, lows = np.zeros((frames, 2 * band + 2), np.int8), np.zeros(frames, np.int64)
    before, now = np.full(count, -1e30, np.float32), np.full(count, -1e30, np.float32)
    for t in range(frames):
        middle = int(t * count / frames)
        low, high = max(0, middle - band), min(count, middle + band + 1)
        lows[t] = low
        now[:] = -1e30
        for s in range(low, high):
            score = anything[t] if labels[s] == ANYTHING else heard[t, labels[s]]
            if t == 0:
                if s <= 3:  # labels[1] is ANYTHING, and may be left out
                    now[s] = score
                continue
            best, step = before[s], 0
            if s >= 1 and before[s - 1] > best:
                best, step = before[s - 1], 1
            # Past a blank between two different letters, or past ANYTHING
            if s >= 2 and before[s - 2] > best and (labels[s] != labels[s - 2] if s % 2 else labels[s - 1] == ANYTHING):
                best, step = before[s - 2], 2
            now[s] = best + score
            back[t, s - low] = step
        before, now = now, before
    s = count - 3 + int(np.argmax(before[count - 3:]))
    path = np.zeros(frames, np.int64)
    for t in range(frames - 1, -1, -1):
        path[t] = s
        s -= back[t, s - lows[t]]
    return path


def sound_of(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


class Ear:
    def __init__(self, folder):
        import torch
        from transformers import Wav2Vec2ForCTC
        self.torch = torch
        with open(os.path.join(folder, "vocab.json")) as f:
            self.vocabulary = json.load(f)
        self.model = Wav2Vec2ForCTC.from_pretrained(folder, torch_dtype=torch.float16, local_files_only=True).cuda().eval()

    def hear(self, sound):
        """How likely each letter is, in each frame."""
        step = WINDOW - 2 * MARGIN
        padded = np.concatenate([np.zeros(MARGIN, np.float32), sound, np.zeros(WINDOW, np.float32)])
        windows = np.stack([padded[at:at + WINDOW] for at in range(0, len(sound), step)])
        windows = (windows - windows.mean(1, keepdims=True)) / (windows.std(1, keepdims=True) + 1e-5)
        found = []
        with self.torch.inference_mode():
            for i in range(0, len(windows), 6):
                scores = self.model(self.torch.from_numpy(windows[i:i + 6]).cuda().half()).logits.float()
                for window in self.torch.log_softmax(scores, -1).cpu().numpy():
                    found.append(window[MARGIN // STEP:(MARGIN + step) // STEP])
        return np.concatenate(found)[:len(sound) // STEP + 1]

    def find(self, sound, texts):
        """[(first letter, last letter, how well it fits)] of each text, in seconds, or None for one that is not
        read. 0 is a perfect fit. A verse that is not there takes words from its neighbours: without it they are
        looked for again."""
        heard, there = self.hear(sound), list(range(len(texts)))
        while True:
            found = self._path(heard, [texts[i] for i in there])
            fits = [f[2] if f else -99 for f in found]
            if min(fits) > NOT_READ or sum(fit > -1.5 for fit in fits) < len(fits) / 2:  # or another chapter
                return [found[there.index(i)] if i in there else None for i in range(len(texts))]
            del there[fits.index(min(fits))]

    def _path(self, heard, texts):
        labels, owners = [ANYTHING], [None]
        for i, text in enumerate(texts):
            for letter in letters(text):
                labels.append(self.vocabulary[letter])
                owners.append(i)
            labels.append(ANYTHING)
            owners.append(None)
        spaced = np.zeros(2 * len(labels) + 1, np.int64)
        spaced[1::2] = labels
        path = best_path(heard, (heard.max(1) - PENALTY).astype(np.float32), spaced, max(4000, len(spaced) * 3 // 10))
        found = [[] for _ in texts]
        for t, s in enumerate(path):
            if s % 2 and owners[s // 2] is not None:
                found[owners[s // 2]].append((t, float(heard[t, spaced[s]])))
        return [(f[0][0] * STEP / RATE, f[-1][0] * STEP / RATE, sum(x for _, x in f) / len(f)) if f else None for f in found]


def begins(sound, first, last_before):
    """The quietest tenth of a second of the last 0.4 before the first letter, after the verse before."""
    start, end = int(max(0, last_before + 0.04, first - 0.4) * RATE), int(first * RATE)
    piece = int(0.05 * RATE)
    if end - start < 2 * piece:
        return first
    loud = [float(np.square(sound[max(0, at - piece):at + piece]).mean()) for at in range(start, end, STEP)]
    return (start + STEP * int(np.argmin(loud))) / RATE


def chapter_line(name, data, starts):
    steps, at = [], 0
    for start in starts:
        if start is None:
            steps.append("-")
        else:
            tenths = max(at + 1, round(start * 10))
            steps.append(str(tenths - at))
            at = tenths
    return " ".join([name, str(len(data)), hashlib.sha256(data).hexdigest()[:16], *steps])


def run(folder, reader, ear):
    os.makedirs(os.path.join(folder, "times", reader), exist_ok=True)
    places = [(b, book, n) for b, book in enumerate(bl.get_books(RECORDED_BIBLE), 1) for n in bl.get_chapters(RECORDED_BIBLE, book)]

    def load(place):
        b, book, n = place
        path, = glob.glob(os.path.join(folder, "mp3", reader, f"BSB_{b:02}_*_{n:03}*.mp3"))
        with open(path, "rb") as f:
            return place, os.path.basename(path), f.read(), sound_of(path)

    lines, waiting, doubtful = [], [], 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        ahead = iter(places)
        for place in ahead:
            waiting.append(pool.submit(load, place))
            if len(waiting) < 8 and place != places[-1]:
                continue
            while waiting:
                (b, book, n), name, data, sound = waiting.pop(0).result()
                kept = os.path.join(folder, "times", reader, f"{b:02}_{n:03}.json")
                if os.path.exists(kept):
                    with open(kept) as f:
                        found = [v and tuple(v) for v in json.load(f)]
                else:
                    found = ear().find(sound, [text for _, text, _ in verses.chapter_verses(RECORDED_BIBLE, book, n)])
                    with open(kept, "w") as f:
                        json.dump(found, f)
                fits = sum(verse is not None and verse[2] > -1.5 for verse in found)
                if fits < len(found) / 2 or len(sound) / RATE - max(verse[1] for verse in found if verse) > 10:
                    print(f"{reader}: {name} is another chapter, or goes on into one")
                    lines.append("-")
                    if place != places[-1]:
                        break
                    continue
                starts, last = [], 0
                for verse in found:
                    starts.append(verse and begins(sound, verse[0], last))
                    last = verse[1] if verse else last
                    doubtful += verse is None or verse[2] < -0.5
                lines.append(chapter_line(name, data, starts))
                if place != places[-1]:
                    break
    with open(os.path.join(ROOT, "study", f"times_{reader}.txt"), "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(reader, len(lines), "chapters,", doubtful, "verses that do not fit the text well")


if __name__ == "__main__":
    made = []

    def ear():  # only if there is something left to hear
        if not made:
            made.append(Ear(os.path.join(sys.argv[1], "model")))
        return made[0]
    for name in sys.argv[2:] or READERS:
        run(sys.argv[1], name, ear)
