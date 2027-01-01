# Bible Widget

A transparent desktop widget that displays Bible verses on your screen, with a whole Bible behind it to read and study. It sits on your desktop, stays out of the way, and gives you a new verse every hour, every 15 minutes or once a day: from the whole Bible, on a topic such as hope or comfort, or from your own favorites. Follow a reading plan, learn verses by heart, or have a chapter read aloud to you. You can drag it anywhere, give it a painted theme or your own colors, and it'll snap to the nearest screen corner when you let go.

![The widget on the desktop](screenshots/screenshot.png)

![Plain and the seven painted themes](screenshots/themes-ss.png)

![Your own picture, fonts and colors on the widget and its menus](screenshots/looks-ss.png)

![Reading John 3, with highlights, a note and related verses](screenshots/read-ss.png)

![Learning John 3:16 by heart, with some of its words left blank](screenshots/learn-ss.png)

| Follow a reading plan | Have a chapter read aloud |
|---|---|
| ![Reading plan](screenshots/plan-ss.png) | ![Listen](screenshots/listen-ss.png) |

| Three Bibles side by side | Your notes and highlights |
|---|---|
| ![Side by Side](screenshots/side-by-side-ss.png) | ![Notes](screenshots/notes-ss.png) |

| Settings: 36 translations, menus in 29 languages | Pick a theme, or your own picture |
|---|---|
| ![Settings, General](screenshots/settings-ss.png) | ![Settings, Appearance](screenshots/colors-ss.png) |

| Right-click the widget | Find, Favorites and History |
|---|---|
| ![Right-click menu](screenshots/context-menu-ss.png) | ![Find](screenshots/verses-ss.png) |

![Prayer window](screenshots/prayer-ss.png)

## A correction

Versions 1.1.0 to 2.0.2 shipped ten Bible translations we did not have the right to share, and said that every Bible in the app was public domain. That was wrong, and we are sorry, to the translators and publishers of those Bibles and to everyone who downloaded them trusting they were free to share. Version 2.1.0 removes all ten, and the old releases that contained them are taken down. Every Bible the app ships now has its license, year and source checked and listed in [LICENSE](LICENSE), and the build refuses any Bible without that record. The [CHANGELOG](CHANGELOG.md) names each one and what replaced it.

## Download

Get it from the [latest release](https://github.com/crisptech/bible-widget/releases/latest), either way:

- **Installer**: run `BibleWidget-<version>-setup.exe`. It needs no admin rights, adds Bible Widget to the Start menu and to Windows' list of apps, and uninstalls like any other app. `/VERYSILENT` installs without questions.
- **Portable zip**: unzip `BibleWidget-<version>-win64.zip` anywhere you can write to, for example your `Documents` folder, and run `BibleWidget.exe` in the `BibleWidget` folder. Nothing is installed, and everything stays in that one folder, so avoid `Program Files` (if the app can't save there, a notification tells you).

Nothing else is needed: no Python, no setup.

| | Installer | Portable zip |
|---|---|---|
| Program | `%LOCALAPPDATA%\Programs\Bible Widget` | the folder you unzipped |
| Your settings, favorites, notes, reading plans, verses to learn, history and logs | `%LOCALAPPDATA%\Bible Widget` | next to `BibleWidget.exe` |
| Second copy of your favorites | `%APPDATA%\Bible Widget\Favorites` | `%APPDATA%\Bible Widget\Favorites` |
| Second copy of your notes | `%APPDATA%\Bible Widget\Notes` | `%APPDATA%\Bible Widget\Notes` |
| Second copy of your reading plans | `%APPDATA%\Bible Widget\Plans` | `%APPDATA%\Bible Widget\Plans` |
| Second copy of the verses you are learning | `%APPDATA%\Bible Widget\Learn` | `%APPDATA%\Bible Widget\Learn` |
| Bibles you add | `%LOCALAPPDATA%\Bible Widget\bibles` | `bibles` next to `BibleWidget.exe` |

The first start puts the menus in the language Windows is set to, and takes the verses from a Bible in that language, or the Berean Standard Bible where there is none. Settings → General changes both; All (Random) there gives a different Bible each time.

**Settings → About → Open Settings Folder** opens the right one. Uninstalling asks whether to delete your settings too, and keeps them unless you say yes.

The first time, Windows SmartScreen may say "Windows protected your PC", because the app is not code-signed yet (see [Code signing policy](#code-signing-policy)). Click **More info**, then **Run anyway**. To check a download first, compare it with the `.sha256` file next to it on the release page: `Get-FileHash <file>` in PowerShell shows the same number.

Updates install from inside the app: when a new version is out you get a notification and an **Update to...** item in the tray menu. Your settings, favorites, notes, reading plans, verses to learn, history and any Bibles you added are kept. If the new version fails to start, the one you had is put back automatically.

An update replaces the Bible and prayer files that come with the app, and removes the ones a new version no longer includes. If you edited one of them, your version is kept next to it as `<name>.edited-<date>`. Files you added yourself are never touched, even if a later version ships a file with the same name.

### Moving your settings

- **Updating from 2.1.0**: nothing to do. The first start brings your settings into one file, `settings.json`, and leaves the old text files as they were.
- **From the zip to the installer**: your favorites, notes, reading plans and verses to learn come along by themselves. For the rest, exit the widget, then copy `settings.json`, `history.json` and, if you chose a picture of your own, `my_picture.jpg` from its folder into `%LOCALAPPDATA%\Bible Widget` (make that folder if it isn't there yet).
- **From version 2.0.2** (which ran from source): exit the old widget, then copy `colors.txt`, `translation.txt`, `language.txt`, `corner.txt` and `mode.txt` from its folder to where the new version keeps your settings (see the table above), before its first start. Any that are missing are settings you never changed. If you used Run on Startup, turn it on again in Settings.

While an old copy is still running, a new one brings it forward instead of starting a second widget.

## Features

- **Read the Bible**: double-click the widget to open its verse in the whole chapter. Pick any book and chapter in any of the 36 Bibles, turn pages with the arrows or Ctrl+Left and Ctrl+Right, go from verse to verse with Ctrl+Up and Ctrl+Down, and click a verse (Shift+click for several) to show it on the widget, add it to your favorites, copy it or save it as an image. Read Chapter opens the chapter of any verse in Find, Favorites, Notes and History
- **Reading plans**: five to choose from: the Bible in a year, the Old and New Testament together in a year, the New Testament in 90 days, the four Gospels in 30 days, or Psalms and Proverbs in a month. The Plan tab shows each day's chapters, 9 to 14 minutes a day on average, and Mark as Read under a chapter ticks it off. Days are counted by what you read, not by the calendar, so a day you miss waits for you. Changing plans keeps your place in the old one, and only Start Over clears it. A second copy is kept in another folder, as for favorites. Chapters open in the Bible you last chose in the Read tab
- **Listen**: have a chapter read aloud, from the verse you choose or from the top, with each verse marked as it is read. Pause, Stop, and four speeds in Settings. Real people read four of the English Bibles to you: the King James Version (Michael Armenta), the World English Bible (Ron Altman), the Old Testament in Basic English (KHand and Mark Penfold), and the Berean Standard Bible (Barry Hays, Bob Souer or Jordan Scott Gilbert, as you choose in Settings → Listen). The first time, the app asks. A chapter is downloaded when you first listen to it, 2 to 5 MB on average, and then kept on your PC, where Settings shows how much there is and can delete it. The other Bibles are read by the voices Windows has, which work offline; in the English ones, Hear a Person Read takes you to the same verse in the King James Version or the Berean Standard Bible. If Windows has no voice for a Bible's language, the app says so and offers to open Windows' speech settings, where you may be able to add one
- **Text size and fonts**: nine sizes for the Bible text, with A− and A+, Ctrl+Plus, Ctrl+Minus, Ctrl+0 or Ctrl and the mouse wheel. The widget comes in Small, Normal, Large and Extra Large, and both can use any font installed in Windows, also one you added yourself, or OpenDyslexic, a dyslexia-friendly font that comes with the app (for every Bible except the Arabic, Persian, Hebrew, Hindi, Japanese and Tamil ones, whose letters it does not have). The words on the widget can stand left, in the center or right, with a shadow behind them if you like. All of it is in Settings → Text
- **Learn by heart**: choose Learn This Verse in the widget's right-click menu or the Bible window. The Learn tab takes you there in five steps: the whole verse, a third of its words blank, two thirds, first letters only, and all blank. Click a blank to see its word, then say I Knew It or Not Yet. After the last step a verse comes back after 1, 3, 7, 14, 30 and then every 60 days. On the day it is due it shows once on the widget, with its blanks; double-click it to practise, or turn that off in Settings. Copy, Save as Image and Listen always use the full verse. Works in all 36 Bibles. Only you can take a verse off the list: a second copy is kept in another folder, as for favorites
- **Verses on a topic**: Comfort, Hope, Strength, Peace, Faith, Love, Thanks, Joy, Forgiveness, Guidance, Wisdom or Praise, with 69 to 111 passages each, chosen by hand (Settings → General → Verses from)
- **Your favorites on the widget**: choose My favorites in the same list, and the widget shows the verses you saved, each in the Bible you saved it from
- **Well-known verses**: 640 well-known passages, which a new user starts with. Choose The whole Bible in the same list for any verse there is
- **Daily reminder**: a notification at a time you choose, with today's reading if you follow a plan, or else the verse on the widget. Click it to open it. Off unless you turn it on
- **Highlights and notes**: mark verses in five colors and write a note on any verse, saved as you type. They belong to the verse, not to one Bible: a highlight made in the King James Version is there in Spanish too, even where the two number their verses differently. The Notes tab lists them all. Only you can erase one: a second copy is kept in another folder, as for favorites
- **Related verses**: choose a verse and see the ones that belong with it, with their text in the Bible you are reading. Click one to go there, and Back to return. More than 300,000 links, from [OpenBible.info](https://www.openbible.info/labs/cross-references/)
- **Compare translations**: the chosen verse in up to three more Bibles, or Side by Side for the whole chapter in two or three columns, lined up verse by verse
- **Verse numbers that match**: Bibles do not all count alike (Psalm 23 is Psalm 22 in the Latin and Russian ones). The app knows how each of its Bibles counts, so notes, related verses and comparisons always land on the right verse
- **One Settings window**: translation, how often the verse changes, text size and fonts, pictures, colors, the look of the menus and windows, the daily reminder, menu language, Run on Startup, Always on Top, snapping, updates and stats in one place. Open it from the tray menu or by right-clicking the widget
- **Transparent overlay**: blends into your desktop, just shows the verse
- **Drag anywhere**: click and drag to move it; release and it snaps to the nearest screen corner
- **Smart corner snap**: the widget smoothly animates to the closest corner (top-left, top-right, bottom-left, or bottom-right) with a 20px margin
- **Snap toggle**: turn corner snapping on or off in Settings
- **Always on Top**: keep the widget above your other windows (Settings → General). Off unless you turn it on
- **Stays on your chosen corner**: the widget reopens in the same spot every launch, even on the same monitor if you have more than one
- **Bottom corners respect the taskbar**: the widget won't get hidden behind the taskbar
- **9 themes**: the see-through card (Plain), a picture of your own, or a painted one: Starry Night, Aurora, Sunrise, Ocean, Heavenly Light, Nebula or Soft Lights. Settings → Appearance shows each as it would look on your widget, and a click puts it there. A painted picture changes every day, with every verse or never, and Change Picture paints another one right away. Every picture is darkened just enough to keep the verse and its reference readable on all of it
- **Your own picture**: choose My Picture in Settings → Appearance to put a JPEG, PNG, WebP or BMP picture behind the verse. The app keeps a copy (`my_picture.jpg`, next to your settings), darkened as it is drawn just enough to read the verse on all of it, and never changes the original. Save as Image uses it too
- **Color customization**: on the Plain theme, pick your own colors for the verse text, background, and separator line, and set how see-through the card is, with changes shown at once. They are kept while you use another theme
- **Corners and shadow**: square, slightly rounded, rounded or very rounded corners, with or without the shadow around the card, on every theme
- **Menus and windows in your colors**: Settings → Menus and Windows has seven sets of colors for the app's windows (Light, Dark, Sepia, Rose, Midnight, Forest, Plum), and your own colors, font and text size for the right-click menus. Words that could not be read on the color you choose are drawn in black or white. Unless you change them, both look as Windows is set
- **Reset to defaults**: restore the original dark style with one click
- **Show Widget button**: if the widget ever goes missing, click the tray icon, or right-click it → "Show Widget", to bring it back
- **Card shadow**: a soft drop shadow makes it look like a floating card on your desktop
- **Smart text fit**: the widget is sized for the screen it is on (20% of its width at the Normal size) and the font shrinks to fit long verses. If a passage is still too long, it is shortened by a verse or two; a single very long verse makes the widget taller just for that verse, and on a small screen wider too, so the whole verse always shows
- **36 Bible translations in 27 languages**: Arabic, Czech, Danish, Dutch, English (×10), Esperanto, Finnish, French, German, Greek, Hebrew, Hindi, Hungarian, Italian, Japanese, Latin, Persian, Polish, Portuguese, Russian, Spanish, Swahili, Swedish, Tagalog, Tamil, Ukrainian, Vietnamese. Every one is public domain or under CC BY-SA 4.0. Each one's source and copyright status is listed under License
- **Menu Language picker**: menus and windows in any of 29 languages, independent from your Bible translation. Arabic, Hebrew and Persian menus and windows read from right to left. Language names come from Unicode CLDR, and OK, Cancel, Close and Reset to Defaults from Qt's own translations (in the 20 menu languages Qt covers); the rest of the menu text in languages other than English is machine translated (Settings has a link to suggest a better wording)
- **Prayers**: right-click the tray icon → Prayers → choose from 6 prayers (The Lord's Prayer, Jonah's Prayer, Mary's Magnificat, Job's Prayer, Acts 4:24-26, Solomon's Prayer) with prev/next navigation, scrollable text, and Amen button (arrow keys switch prayers, Esc closes). It opens on the widget's screen
- **A new verse every hour, every 15 minutes or every day**: every day shows the same verse all day and changes at midnight
- **Native book names**: references use the book names of the translation's language
- **Copy Verse**: right-click the tray icon → Copy Verse to copy the current text and reference, with the translation (John 11:35 (KJV)), to your clipboard
- **Next Verse**: get a new verse right away, from the tray menu or the widget's right-click menu
- **Stats**: Settings → About shows the current verse and translation, how many verses you have been shown, and when the next one comes
- **Send Feedback**: Settings → About has a button that opens the discussions page on GitHub, for ideas, questions and feedback
- **Run on Startup**: turn it on or off in Settings (running from source also offers With console, which shows live stats). If you move or rename the folder, the startup entry is repaired the next time you open the widget. If it still starts another copy (an older version, say), it shows as off, and choosing Off leaves it alone; turning it on makes it start this one.
- **One copy at a time**: launching it again just brings the running widget forward, even if that is an older version
- **Error log**: if anything goes wrong it is written to `widget.log`, crashes included: if the widget ever ends without being closed, the next start writes down when it was last seen running, its memory use, where it crashed and Windows' own crash report for it. If it was the PC that restarted or lost power, the log says so instead of blaming the widget. Please attach `widget.log` (and `crash.log` if there is one) when you report a problem
- **Settings save automatically**: everything is remembered between launches in one file, `settings.json`. Windows open again where you left them. If that file, your favorites, your notes, your reading plans, the verses you are learning or your history is ever damaged, the app keeps a copy of it aside and still starts
- **Find a verse**: type a reference (John 3:16, Jn 3:16-18, Juan 3:16, 1 Cor 13, Jude 3) to see its whole chapter with your verse highlighted, or a few words to list every verse in the Bible that has them, then show any result on the widget. The search box beside the tabs does the same while you read, in the Bible you are reading; a reference typed there opens in the Read tab. With a chapter number, book names work in any of the Bibles' languages, and numbered books can be typed with a number whatever way the Bible writes them (1 Jana for I Jana, 1 Ιωάννου for Α' Ιωάννου). Names work with or without the words in front of them (К Римлянам, Księga Rodzaju) and in older forms (Første Kongebog, コリント前書), and English short forms (Dan 7:13, Ro 1:1) work in every Bible. A word on its own counts as a book name only in the translation's language or in English, otherwise it is searched for, and so is a book name that is mostly another word in its own Bible (the Hebrew יהודה is Judah as well as Jude). Numbers typed with a Japanese or Chinese keyboard (ヨハネ３：１６) work too. Searches find words typed the way keyboards type them: Vietnamese without accents, Japanese with modern kanji (国 finds 國), Persian without the zero-width non-joiner, Hindi with or without the zero-width joiner, any kind of apostrophe (l'Éternel finds l’Éternel), and Arabic and Persian yeh and kaf as the same letters. Open it from the tray menu (Bible...) or the widget's right-click menu
- **Favorites and History**: save verses you love, and look back at every verse the widget has shown (the last 100). A pop-up confirms every verse you add or remove, and for one that is already a favorite the button says Remove from Favorites. Only you can erase a favorite: a second copy is kept in another folder, and puts them back if the file or the widget's whole folder is lost. A new version unzipped somewhere else starts with them too. Every list can show, copy or save the selected verse as an image, from its buttons or a right-click menu. Keys: Enter shows the verse, Ctrl+C copies it, Delete removes a favorite, Ctrl+F jumps to Find, Esc closes. Clear History asks first
- **Back**: right-click the widget and choose Back to bring back the verse that just changed
- **Save as Image**: turns the current verse into a card image, saved to `Pictures\Bible Widget` and copied to your clipboard, ready to paste anywhere (click the notification to open it). Every image gets its own one-of-a-kind background (starry night, aurora, sunrise, ocean, heavenly light, nebula or bokeh, each with random colors and shapes), and the verse is always kept readable. With a painted theme, the image is painted in that theme
- **Right-click the widget** for quick actions: Back, Next Verse, Add to Favorites, Learn This Verse, Copy Verse, Save as Image, Read Chapter, Listen, Find a Verse..., Favorites & History..., Settings...
- **Sharp tray icon**: the cross stays crisp at every display scale and stays visible on light taskbars (it follows the taskbar's own light or dark setting)
- **Updates from inside the app**: choose Check for Updates in the tray menu, or let it check automatically (shortly after it starts, then once a day). In the downloaded app, one click installs the new version and restarts the widget; running from source opens the download page instead
- **Works offline**: all Bible data is included. It goes online for a quick update check on GitHub (shortly after it starts, then once a day), to download an update you accept, and, if you chose to hear a person read, to get a chapter from openbible.com (Berean Standard Bible) or archive.org (the others) when you first listen to it. The check sends no personal data and can be turned off in Settings → Updates. As with any download, that site sees your internet address and which chapter it is; Windows' voice reads without going online

## Requirements

- **Windows** (10 or 11)
- The download needs nothing else. Running from source needs Python 3.9 to 3.14 and PySide6 (see below).

## Quick Start

1. Run the installer, or unzip the portable download and run `BibleWidget.exe` (see **Download** above)
2. The widget appears in the top-right corner of your screen
3. Right-click the widget for quick actions, or right-click the cross icon in your system tray for prayers and updates. **Settings...** is in both menus

## Running from source

1. Install Python 3.9 or newer (up to 3.14) with "Add Python to PATH" checked
2. Run `dependencies.bat` to install the packages in `requirements.txt` (PySide6)
3. Double-click `start_widget.vbs` to launch the widget without a terminal window

To build the standalone version yourself: use Python 3.9 to 3.13 from python.org (PyInstaller 6.11 does not support 3.14 yet, and `build.py` copies the license file the python.org installer adds), run `pip install -r requirements-dev.txt`, then `python build.py`. The result is in `dist\`. With [Inno Setup](https://jrsoftware.org/isinfo.php) 6 or 7 installed, it also makes the installer (`--no-installer` skips it). The build stops if a Bible's license is not recorded, or if LICENSE names another Python or PySide6 version than the one building it.

To run the tests: `python tests/run_tests.py` (about a minute; add a word such as `widget` to run only the matching files). GitHub runs them on every pull request, with Python 3.9, 3.13 and 3.14. They run offscreen with their files in a temp folder, so your settings, favorites, notes, reading plans, verses to learn, history and Pictures folder are never touched. `python tests/e2e/update_e2e.py` tests updating with real builds (about 4 minutes).

### Stopping the widget

- `stop_widget.bat` stops the widget, or choose Exit in the tray menu

## Files

| File | What it does |
|------|-------------|
| `BibleWidget.exe` | The app (in the download) |
| `dependencies.bat` | Installs `requirements.txt` for running from source |
| `requirements.txt` / `requirements-dev.txt` | Packages for running from source / for building the exe |
| `start_widget.vbs` | Launch widget silently (no terminal; running from source) |
| `stop_widget.bat` | Stop the widget (running from source) |
| `widget_window.py` | Where the app starts: one copy at a time, logging |
| `app_controller.py` | The app itself: tray menu, timers, windows, and which verse is shown |
| `verse_card.py` | The card on your desktop: size, position, snapping |
| `settings.py` / `settings_window.py` | `settings.json`, and the Settings window |
| `startup.py` | Run on Startup |
| `prayer_window.py` | Prayer window: scrollable, cycle through 6 prayers |
| `menu_strings.py` | Tray menu text translations (29 languages) |
| `bible_loader.py` | Loads Bible data and picks verses |
| `verses.py` / `verses_window.py` | Find a verse, Favorites and History, and the Bible window |
| `reader_view.py` / `study_panel.py` | The Read tab, and the panel beside it: related verses, compare, note |
| `notes.py` | Notes and highlights |
| `plans.py` / `plan_view.py` | Reading plans, and the Plan tab |
| `learn.py` / `learn_view.py` | Verses to learn by heart: which words are blank and when a verse comes back, and the Learn tab |
| `speech.py` | Listen: reading aloud with Windows' voices |
| `recordings.py` / `player.py` | Listen: the recordings of people reading, and playing them |
| `well_known.py` | The well-known verses, topics and favorites the widget can keep to |
| `versification.py` / `crossrefs.py` | The same verse in Bibles that count differently; related verses |
| `app_style.py` | How the app's windows look, light and dark |
| `popup.py` | The short message when a favorite is added or removed |
| `share_image.py` / `backgrounds.py` | Save as Image, and the painted backgrounds it shares with the themes |
| `tray_icon.py` | The tray and app icon |
| `updater.py` / `update_window.py` | Update checks and in-app updates |
| `installer.iss` / `installed.py` | The installer, and what it asks of the app |
| `crash_log.py` | Records how the app ended (crashes, Windows shutting down) in `widget.log` |
| `selftest.py` | `BibleWidget.exe --self-test`: checks a build works |
| `tests/` | The test suite (`python tests/run_tests.py`) |
| `paths.py` / `version.py` | Where the app's files live; the version number |
| `build.py` / `BibleWidget.spec` | Builds the standalone download |
| `themes.py` / `own_picture.py` | The themes: which picture is painted, and how it is kept readable; your own picture |
| `colors.py` | The widget's colors, and the contrast check |
| `bibles/` | All 36 Bible JSON files, plus index.json (names, license, year and source of each) and book_names.json |
| `fonts/` | OpenDyslexic, the dyslexia-friendly font |
| `study/` | How each Bible numbers its verses, the related verses, the length of each chapter and when each verse begins in the recordings, made by the scripts in `tools/`, and the lists of well-known passages and of passages by topic |
| `screenshots/` | The pictures in this README (also in the download) |
| `prayers/` | 6 prayers in all 36 translations (prayers.json) |
| `licenses/` | License texts of the software the download is built with (Qt, PySide6, FFmpeg, and the third-party code inside Qt; Python's is added by `build.py`), of the CLDR language names, and of the OpenDyslexic font |
| `settings.json` | All your settings |
| `favorites.json` / `notes.json` / `plan.json` / `learn.json` / `history.json` | Your saved verses, your notes and highlights, how far you are in your reading plans, the verses you are learning, and recent verses |
| `my_picture.jpg` | The copy of the picture you chose for the widget |
| `recordings/` | The chapters you listened to, read by a person. Can be deleted in Settings → Listen |
| `widget.log` / `update.log` | Error and status log / log of installed updates |
| `crash.log` | Where a fatal error inside the app is written as it happens (copied into `widget.log` at the next start, then emptied) |
| `widget.pid` | The running widget's process number, and when it was last seen running (every 10 minutes) |

## Known Issues

- **Chapters no person reads**: the King James recording lacks Exodus 22, 2 Chronicles 4 and 8, Job 14 and much of 2 Samuel 19, and the Basic English one lacks part of Zechariah 4 and the New Testament. Windows' voice reads those, and Hear a Person Read takes you to the Berean Standard Bible. The readers also skipped or moved about 80 single verses, which are not marked.
- **Four chapters in another voice**: four of Jordan Scott Gilbert's files hold another chapter than they should (Judges 17, 2 Samuel 7, 2 Chronicles 16 and Luke 14), so Barry Hays reads those. Gilbert leaves out four verses, and Bob Souer read an earlier edition, so a few words differ from the text.
- **SmartScreen warning on first run**: the app is not code-signed, so Windows may show "Windows protected your PC". Choose More info, then Run anyway.

## How It Works

The widget loads only the translation it needs, keeping a few recent ones cached, so memory use stays low even with all 36 installed. Each time a new verse is requested, it picks a random book, chapter, and starting verse, then grabs 1-5 consecutive verses. With Well-known passages, a topic or My favorites chosen, it goes through that list in a random order instead, and none comes twice before all have come. The font shrinks to keep the widget at a fixed size: long passages get smaller text and short ones larger text. If a passage still does not fit, its last verses are dropped, and a single very long verse makes the widget slightly taller for that verse only.

When you drag the widget and release, it calculates which of the four screen corners is closest and animates to that corner with a 200ms ease-out animation. The corner choice is saved so the widget reopens in the same spot every time. If you have multiple monitors, the specific monitor is also saved: if you disconnect that monitor, the widget falls back to your primary monitor.

The widget sits at the bottom of the window stack like a desktop gadget. When the desktop itself is in focus (for example after Win+D), it rises above it so it stays visible. With Always on Top turned on, it stays above other windows instead, full-screen ones included.

In daily mode, the verse is seeded by the current date, so everyone reading the same translation gets the same verse on the same day.

The tray menu can be displayed in any of 29 languages, independent from which Bible translation you're reading.

## Adding a New Translation

Place a Bible JSON file in the `bibles` folder (in `%LOCALAPPDATA%\Bible Widget` if you used the installer; make it if it isn't there). The widget finds it at the next start.

To add one to Bible Widget itself, it must be free to share: public domain (check its history, not only the site you got it from) or under CC BY-SA 4.0. Its entry in `bibles/index.json` needs a `license`, `year` and `source`, and it must be listed in LICENSE; the build and the tests refuse a Bible without them. The file should follow one of these formats:

**Standard format (most Bibles):**
```json
{
  "Genesis": {
    "1": {
      "1": "In the beginning...",
      "2": "And the earth..."
    }
  }
}
```

**Array format (like the Arabic Bible):**
```json
[
  {
    "name": "Genesis",
    "chapters": [
      ["In the beginning...", "And the earth..."],
      [...]
    ]
  }
]
```

A Bible of your own is taken to number its verses like the King James Version. For one added to Bible Widget itself, run `python tools/make_verse_map.py <abbreviation>`, which works out where it differs.

If you add a new file, also add its info to `bibles/index.json` for proper display names (updates keep your entries):
```json
{
  "language": "English",
  "versions": [
    { "name": "My Translation", "abbreviation": "my_trans",
      "license": "Public Domain", "year": "1901", "source": "https://..." }
  ]
}
```

## Adding a New Menu Language

Add a new entry to `LANGUAGES` in `menu_strings.py` with the 2-letter language code and all translated menu strings, and a column for it in `_LANGUAGE_NAMES`, taking the language names from Unicode CLDR (https://cldr.unicode.org) rather than translating them. Machine translations are welcome only as a start: say so in the pull request, so a native speaker can review them. Add the language's English name to `MENU_LANGUAGE_ENGLISH` (menu text names Bible books in that language through it), and if Qt ships a translation for it (a `qtbase_<code>.qm` file), its locale to `_QT_LOCALES`, so OK, Cancel and the other standard buttons use Qt's wording. For a language written right to left, also add its code to `RTL_MENU_LANGUAGES` in `widget_window.py`.

## Privacy

Bible Widget has no accounts, no ads and no tracking. Your settings, favorites, notes, reading plans, verses to learn and history stay on your PC and are never sent anywhere. It goes online only for this:

- **Checking for updates**: it asks GitHub for the newest version shortly after it starts, then once a day. Turn it off in Settings → Updates. An update is downloaded only when you choose it.
- **Listening to a person read**: if you chose that, a chapter is downloaded from openbible.com or archive.org when you first listen to it.
- **Links you click**, such as Send Feedback, open in your browser.

Nothing about you or what you read is added to these requests. As with any visit to a website, the site sees your internet address, and for a recording which chapter it is.

Everything the app keeps can be deleted: the uninstaller asks whether to delete your files too, and the portable copy keeps them in its own folder. The second copies are in `%APPDATA%\Bible Widget`.

## Code signing policy

The releases are not signed yet. We are applying to the SignPath Foundation, which signs open source software for free. Once it accepts the project, this is how releases are signed: free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- **Who does what**: [Crisp Tech](https://github.com/crisptech) writes and reviews the code, and approves each release before it is signed. Changes offered by others are reviewed before they are merged.
- **What is signed**: only the program and the installer that [GitHub builds](.github/workflows/release.yml) from the public code in this repository.
- **Privacy**: see [Privacy](#privacy) above.

## License

[Bible Widget](https://github.com/crisptech/bible-widget) by [Crisp Tech](https://github.com/crisptech) is in the public domain, under the [Unlicense](https://unlicense.org/): use it, change it and share it as you like.

That covers the app itself. The Bible texts keep their own status: 32 are public domain and 4 (the Hindi and Tamil Indian Revised Version, the Swahili Unlocked Literal Bible and the Wycliffe transcription) are under CC BY-SA 4.0. [LICENSE](LICENSE) lists each one with its source, along with the license of the related verses (OpenBible.info, Creative Commons Attribution) and the licenses of the language names (Unicode CLDR) and of the software in the download (Python, Qt, PySide6).
