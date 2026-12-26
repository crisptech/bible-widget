"""Work out when each verse begins in the recordings for Listen, into study/times_<reader>.txt.

    python tools/make_verse_times.py <folder> [reader ...]

<folder>/mp3/<reader>/ holds a reader's files: for the Berean Standard Bible 1,189 from
https://openbible.com/audio/<reader>/, for the others the *_64kb.mp3 of LibriVox at archive.org (see
recordings.SOURCES) and the item's https://archive.org/metadata/<item> as files.json. <folder>/model/ holds the
speech model facebook/wav2vec2-base-960h (Apache 2.0). What was worked out for each chapter is kept in
<folder>/times/, so it can be interrupted. Needs torch, transformers, numba, FFmpeg and a graphics card; about
15 minutes for each reader. Run it again when a reader's files or the Bible's text change.

The model hears letters. The path through the chapter that fits its text best (Viterbi, CTC) says when each
letter is read. Between the verses, before the first and after the last, anything else may be heard: the name
of the chapter, or a word of an earlier edition. A verse begins in the quietest moment just before its first letter.

The file has a line for each chapter, as recordings.Chapter reads it, or "-" for a chapter that is not there:
a few of Jordan Scott Gilbert's files hold another one, and he leaves out a few verses. LibriVox's files are about
an hour long and hold many chapters: a chapter there is a part of a file, from the silence before the reader
says its number to the silence after its last verse, in whole MP3 frames."""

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
from settings import RECORDED  # noqa: E402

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


@numba.njit(cache=True, nogil=True)
def best_path(heard, anything, labels):
    """The label of each frame. labels has a blank (0) before, between and after the letters."""
    frames, count = len(heard), len(labels)
    back = np.zeros((frames, count), np.int8)
    before, now = np.full(count, -1e30, np.float32), np.full(count, -1e30, np.float32)
    for t in range(frames):
        now[:] = -1e30
        for s in range(count):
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
            back[t, s] = step
        before, now = now, before
    s = count - 3 + int(np.argmax(before[count - 3:]))
    path = np.zeros(frames, np.int64)
    for t in range(frames - 1, -1, -1):
        path[t] = s
        s -= back[t, s]
    return path


def sound_of(path):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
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

    def find(self, heard, texts):
        """[(first letter, last letter, how well it fits)] of each text, in seconds, or None for one that is not
        read. 0 is a perfect fit. A verse that is not there takes words from its neighbours: without it they are
        looked for again."""
        there = list(range(len(texts)))
        while True:
            found = self._path(heard, [texts[i] for i in there])
            fits = [99, *(f[2] if f else -99 for f in found), 99]
            worst = [i for i in range(len(there)) if fits[i + 1] <= NOT_READ and fits[i + 1] <= min(fits[i], fits[i + 2])]
            if not worst or sum(fit > -1.5 for fit in fits[1:-1]) < len(there) / 2:  # or another chapter
                return [found[there.index(i)] if i in there else None for i in range(len(texts))]
            there = [i for at, i in enumerate(there) if at not in worst]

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
        path = best_path(heard, (heard.max(1) - PENALTY).astype(np.float32), spaced)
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


def quietest(sound, start, end):
    """The middle of the quietest 0.2 seconds between the two."""
    start, end, piece = int(start * RATE), int(min(end, len(sound) / RATE) * RATE), int(0.1 * RATE)
    loud = [(float(np.square(sound[at:at + 2 * piece]).mean()), at) for at in range(start, end - 2 * piece, STEP)]
    return (min(loud)[1] + piece) / RATE if loud else start / RATE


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


def chapters_in(title, places):
    """The chapters a LibriVox file says it holds: "121 - 1 John 1 - 5, 2 John 1", "050 - Job Ch. 1 - 22", "Ruth"."""
    found = []
    for part in title.split(" - ", 1)[1].replace("Phillipians", "Philippians").split(","):
        book, first, last = re.fullmatch(r"\s*(.*?[a-z])\s*(?:Ch\.\s*)?(?:(\d+)\s*(?:-\s*(\d+))?)?\s*", part).groups()
        here = [p for p in places if p[1] == book and int(first or 1) <= p[2] <= int(last or first or 999)]
        assert here, title
        found += here
    return found


def frames_of(data):
    """Where each MP3 frame begins, after the tag; the first one only describes the file."""
    at = 10 + (data[6] << 21 | data[7] << 14 | data[8] << 7 | data[9]) if data[:3] == b"ID3" else 0
    found = []
    while at < len(data):
        assert data[at] == 0xFF and data[at + 1] == 0xF3 and data[at + 2] & 0xFC == 0x80, "not 64 kbit/s at 22,050 Hz"
        found.append(at)
        at += 208 + (data[at + 2] >> 1 & 1)
    return [*found, at]


FRAME, DELAY = 576 / 22050, 1105 / 22050  # seconds in a frame, and those the encoder put before the sound


def run_parts(folder, reader, translation, ear):
    """The same for LibriVox's files, which hold many chapters each."""
    os.makedirs(os.path.join(folder, "times", reader), exist_ok=True)
    places = [(b, book, n) for b, book in enumerate(bl.get_books(translation), 1) for n in bl.get_chapters(translation, book)]
    with open(os.path.join(folder, "mp3", reader, "files.json"), encoding="utf-8") as f:
        files = sorted((f["name"], f["title"]) for f in json.load(f)["files"] if f["name"].endswith("_64kb.mp3"))

    def load(file):
        with open(os.path.join(folder, "mp3", reader, file[0]), "rb") as f:
            return *file, f.read(), sound_of(f.name)

    def verses_of(file):
        here = chapters_in(file[1], places)
        return here, [[text for _, text, _ in verses.chapter_verses(translation, book, n)] for _, book, n in here]

    def align(heard, here, texts):
        """The words before the first chapter, "Chapter 15" or "Psalm 15", then every verse, or None if not there."""
        def look(start, end, texts):
            start = max(0, int(start * RATE / STEP))
            part = heard[start:int(end * RATE / STEP)]
            return [v and (v[0] + start * STEP / RATE, v[1] + start * STEP / RATE, v[2])
                    for v in (ear().find(part, texts) if len(part) else [None] * len(texts))]
        chapters, at = [], 0
        for chapter in texts:  # one after the other, each from where the one before it ended
            letters_in_it = sum(map(len, chapter))
            for pace, more in ((10, 30), (7, 120)):  # letters in a second, and seconds for what is said before
                end = at + letters_in_it / pace + more
                there = look(at, end, chapter)
                last = there[-1]
                if last and last[2] > -1 and last[1] < end - 3 and sum(v is not None and v[2] > -1.5 for v in there) > 0.9 * len(there):
                    break
            if sum(v is not None and v[2] > -1.5 for v in there) < len(there) / 2:
                there = [None] * len(there)  # not in this file
            chapters.append(there)
            # A last verse that was not read may have been found in the next chapter: that one begins sooner
            at = next((v[1] for v in reversed(there) if v and v[2] > -1.5), at)
        # A chapter that seems to be missing may be read before or after its place
        for i, chapter in enumerate(chapters):
            if not any(chapter):
                read = sorted((next(v for v in c if v)[0], max(v[1] for v in c if v)) for c in chapters if any(c))
                for (_, start), (end, _) in zip([(0, 0), *read], [*read, (len(heard) * STEP / RATE, 0)]):
                    if end - start > 30 and not any(chapter):
                        there = look(start, end, texts[i])
                        if sum(v is not None and v[2] > -1.5 for v in there) >= len(there) / 2:
                            chapter[:] = there
        # The title of a psalm, or the note at the end of a letter, is in the text but not always read
        begin = [next((v[0] for v in c if v), None) for c in chapters]
        for chapter, its_texts, started in zip(chapters, texts, begin):
            for i in (0, -1):
                if len(chapter) < 2 or started is None or chapter[i] and chapter[i][2] > -1.5:
                    continue
                sentences = re.split(r"(?<=[.!?:;,]) +", its_texts[i])
                tries = [" ".join(sentences[n:] if i == 0 else sentences[:n]) for n in range(1, len(sentences))]
                tries.sort(key=len, reverse=True)  # as much of it as is read
                if i == 0:
                    end = next((v[0] for v in chapter[1:] if v), started)
                    start = max([v[1] for c in chapters for v in c if v and v is not chapter[0] and v[1] < end - 0.1] + [end - 60])
                else:
                    start = max(v[1] for v in chapter[:-1] if v) if any(chapter[:-1]) else started
                    end = min([t for t in begin if t and t > start] + [start + 60])
                chapter[i] = next((v for t in tries if len(t) > 15 for v in look(start, end, [t]) if v and v[2] > -0.6),
                                  chapter[i])
        # A verse that was passed over may still be there, between the two around it
        for chapter, its_texts, started in zip(chapters, texts, begin):
            for i, verse in enumerate(chapter if started is not None else ()):
                start = max((v[1] for v in chapter[:i] if v), default=max(0, started - 60))
                end = next((v[0] for v in chapter[i + 1:] if v), start)
                if verse is None and end - start > 2:
                    there = look(start, end, [its_texts[i]])[0]
                    if there and there[2] > -0.6:
                        chapter[i] = there
        found = [v for chapter in chapters for v in chapter]
        first = min((v for v in found if v), default=(0,))[0]
        word = "Psalm" if here[0][1] == "Psalms" else "Chapter"
        return look(first - 15, first + 0.1, [f"{word} {here[0][2]}"]) + found

    def results():
        """The files in order, each with what was found in it. One is heard while three others are worked on."""
        with concurrent.futures.ThreadPoolExecutor(1) as loading, concurrent.futures.ThreadPoolExecutor(3) as aligning:
            loaded = [loading.submit(load, file) for file in files[:2]]
            working = []
            for i in range(len(files)):
                name, title, data, sound = file = loaded.pop(0).result()
                loaded += [loading.submit(load, f) for f in files[i + 2:i + 3]]
                here, texts = verses_of(file)
                kept = os.path.join(folder, "times", reader, name + ".json")
                task = None if os.path.exists(kept) else aligning.submit(align, ear().hear(sound), here, texts)
                working.append((name, data, sound, here, texts, kept, task))
                while working and (len(working) > 3 or i == len(files) - 1):
                    *file, kept, task = working.pop(0)
                    if task:
                        found = task.result()
                        if None in found:  # not read, or a graphics card short of memory: listen once more
                            again = align(ear().hear(file[2]), *file[3:])
                            found = min(found, again, key=lambda f: sum(v is None or v[2] < -1.5 for v in f))
                        with open(kept + ".tmp", "w") as f:
                            json.dump(found, f)
                        os.replace(kept + ".tmp", kept)
                    with open(kept) as f:
                        yield *file, [v and tuple(v) for v in json.load(f)]

    lines = {}
    for name, data, sound, here, texts, found in results():
        said, frames = found.pop(0), frames_of(data)
        spans, end, chapters = {}, None, []
        for chapter in texts:
            chapters.append(found[:len(chapter)])
            del found[:len(chapter)]
        begin = {i: next(v for v in c if v)[0] for i, c in enumerate(chapters) if any(c)}
        for i in sorted(begin, key=begin.get):
            after = min((t for t in begin.values() if t > begin[i]), default=len(sound) / RATE)
            chapters[i] = [v if v and v[1] <= after else None for v in chapters[i]]
            read = [v for v in chapters[i] if v]
            start = end
            if start is None:
                first = said[0] if said and said[2] > -1.5 else read[0][0]
                start = quietest(sound, max(0, first - 0.6), first)
            # Words in front of it that are not its own: what is said about the recording, or the end of the
            # chapter before it, where a verse of that has no time
            book, number = here[i][1:]
            first = read[0][0]
            if first - start > 7.5 and (end is None or book != "Psalms") and (end is None or None in chapters[before] or chapters[before][-1][2] < -1.5):
                from_ = max(start, first - 12)
                piece = sound[int(from_ * RATE):int((first + 0.1) * RATE)]
                named = ear().find(ear().hear(piece), [f"{'Psalm' if book == 'Psalms' else 'Chapter'} {number}"])[0]
                if named and named[2] > -1.5 and first - from_ - named[1] < 4:
                    first = from_ + named[0]
                start = quietest(sound, max(start, first - 0.6), first)
                if end is not None:
                    spans[before] = spans[before][0], start
            end = quietest(sound, read[-1][1] + 0.1, min(read[-1][1] + 1.2, after))
            spans[i], before = (start, end), i
        for i, (place, chapter) in enumerate(zip(here, chapters)):
            unread = sum(v is None for v in chapters[i])
            if i not in spans or unread > len(chapter) / 4:  # with a large part left out it is no recording of it
                print(f"{reader}: {place[1]} {place[2]} is not in {name} ({unread} of {len(chapter)} verses are missing)")
                continue
            start, end = spans[i]
            fits = [v[2] if v else -99 for v in chapter]
            score = sum(fit > -1.5 for fit in fits) / len(fits)
            a, z = (max(1, min(len(frames) - 1, round((t + DELAY) / FRAME) + 1)) for t in (start, end))
            start = (a - 1) * FRAME - DELAY
            starts, last, part = [], 0, sound[int(start * RATE):int(end * RATE)]
            for verse in chapter:
                starts.append(verse and begins(part, verse[0] - start, last))
                last = verse[1] - start if verse else last
            if place not in lines or score > lines[place][0]:
                lines[place] = (score, chapter_line(f"{name}@{frames[a]}", data[frames[a]:frames[z]], starts), sum(f < -0.5 for f in fits))
    with open(os.path.join(ROOT, "study", f"times_{reader}.txt"), "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines[p][1] if p in lines else "-" for p in places) + "\n")
    print(reader, len(lines), "chapters,", sum(x[2] for x in lines.values()), "verses that do not fit the text well")


def run(folder, reader, translation, ear):
    os.makedirs(os.path.join(folder, "times", reader), exist_ok=True)
    places = [(b, book, n) for b, book in enumerate(bl.get_books(translation), 1) for n in bl.get_chapters(translation, book)]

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
                    found = ear().find(ear().hear(sound), [text for _, text, _ in verses.chapter_verses(translation, book, n)])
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
    for bible, readers in RECORDED.items():
        for name in readers:
            if name in (sys.argv[2:] or readers):
                (run if bible == "en_bsb" else run_parts)(sys.argv[1], name, bible, ear)
