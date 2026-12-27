# Contributing / building from source

This covers building Malditorium from source and running its tests, for reviewers or anyone who'd rather not trust a prebuilt AppImage.

## Source layout

All of it is plain Python, in the repo root:

- `malditorium.py` — the main window and all UI.
- `core.py` — finds Steam/GOG games, launches them without the client, backups, receipts, Proton handling.
- `profile_window.py` — local offline accounts (no internet, no password required).
- `bio.py` — the profile bio editor.
- `theme.py` — dark/light/custom appearance.
- `gog.py` — GOG game detection (Heroic, Lutris, Minigalaxy, manual folders).
- `launcher.py` — the "All games" list view (search, sort, favourites).
- `getproton.py` — downloads GE-Proton releases from GitHub, checksum-verified.
- `screenshot_import.py` — local OCR reading of Steam/GOG purchase screenshots.
- `transfer.py` — Export/Import, for moving your data to another device.
- `gamepad.py` — optional controller support (translates a gamepad into keyboard navigation).
- `gridart.py` — optional cover art fetching from SteamGridDB (stdlib `urllib` only, no new dependency).
- `test_core.py` — the test suite. One script, run top to bottom.

There is no build step for the source itself — these files run directly with Python 3.13 and PySide6.

## Requirements

- Python 3.11 or newer (3.13 is what this was built and tested against)
- PySide6, including the Addons group (`pip install PySide6`)
- `cryptography` (`pip install cryptography`), for password-protected exports
- For OCR (optional, used by "Import a screenshot…"): the `tesseract` program and its English language data
- For Proton (optional, used to run Windows games): `umu-launcher`, or Proton/wine already on your system — the app falls back automatically if neither is installed
- For controller support (optional): the `evdev` Python package (`pip install evdev`) and read access to `/dev/input`. Without it, controller input is simply off; nothing else is affected

## Running from source

```bash
python3 -m venv venv
source venv/bin/activate
pip install PySide6 cryptography
python3 malditorium.py
```

## Running the tests

```bash
python3 test_core.py
```

This is one script of plain asserts, no test framework required. It builds a fake Steam/GOG library in a temp directory, so it never touches your real one, and prints a short "ok" line for each area it covers (core scanning, receipts, accounts, Proton handling, screenshot OCR, and so on) before exiting with no output on failure other than the Python traceback.

## Building the AppImage yourself

The release in `dist/` was built like this, so you can reproduce it:

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name malditorium malditorium.py
```

That produces `dist/malditorium/malditorium` (an executable) plus a `_internal/` folder of bundled libraries. To turn that into an AppImage you also need:

- An `AppRun` entry point (a symlink to `usr/bin/malditorium` works)
- A `.desktop` file (`Name=`, `Exec=`, `Icon=`, `Categories=Game;`)
- An icon (`.svg` or `.png`)
- [`appimagetool`](https://github.com/AppImage/appimagetool) to package the `AppDir` into the final `.AppImage`

Bundling `tesseract` (for OCR) and `umu-run` (for Proton) inside the AppImage is optional — the app looks for its own copy first, under `usr/tesseract/` and `usr/umu/` next to the main binary, and falls back to whatever is already installed on the system if it doesn't find one. You can skip bundling either and the app still works; those two features just need the system package instead.

## Verifying the prebuilt AppImage matches this source

```bash
sha256sum dist/Malditorium-x86_64.AppImage
```

Compare that against the checksum given with each release. If you'd rather not trust the binary at all, building it yourself from the steps above with the source files in this repo gets you the same thing.

## A standing rule for pull requests: no batch receipt handling

Batch automation is fine for EULAs/license files (they're the same document for every owner, not tied to any account). It is **never** fine for receipts, purchase dates or anything else that proves one specific account bought one specific game. See RISKS.md's "Batch automation: EULAs yes, receipts no" for why. A PR that bulk-processes, bulk-matches or bulk-imports receipt/purchase data across games will be rejected regardless of how convenient it is, because that's a short step back toward the account-scraping behavior the Steam sign-in was removed for. Proof of purchase stays manual and per-game, on purpose.

## Reporting a game's Steam-free compatibility

No code needed - this is a markdown table, not a feature. Fully quit Steam, test a game through Malditorium, and open an issue saying what you found; the maintainer updates [`docs/games-that-work.md`](docs/games-that-work.md) or [`docs/games-that-need-steam.md`](docs/games-that-need-steam.md) from reports like that. Each file says exactly what to include in your report. This is the one place in this project where "I don't own the game but tested someone's report" doesn't apply - only report a game you actually launched and played yourself.

## Reporting issues

Open a GitHub issue. Include what you ran, what you expected, and what actually happened. If it's a crash, the traceback is usually enough.
