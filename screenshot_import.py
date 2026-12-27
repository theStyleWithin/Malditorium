"""Read purchase dates out of a screenshot you take yourself, for Steam or GOG. Neither store is
ever opened or signed into by this code. You look at your own account page, in your own browser,
take a screenshot with your system's own tool, and hand that picture to the app. It is read once,
with local OCR (tesseract), and nothing is sent anywhere."""
import hashlib, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from PySide6.QtGui import QImage
import core


def bundled_tesseract():
    """The copy of tesseract shipped inside this AppImage, if this is a built app and it's there."""
    if not getattr(sys, "frozen", False):
        return None
    folder = Path(sys.executable).resolve().parent.parent / "tesseract"
    binary = folder / "bin" / "tesseract"
    return folder if binary.is_file() else None


def tesseract_run(args):
    """Runs tesseract, preferring the bundled copy. Only this one subprocess sees its private
    libraries and language data; the running app's own Qt libraries are never touched."""
    folder = bundled_tesseract()
    if folder:
        env = dict(os.environ, TESSDATA_PREFIX=str(folder / "tessdata"),
                   LD_LIBRARY_PATH=str(folder / "lib"))
        binary = str(folder / "bin" / "tesseract")
    else:
        env, binary = os.environ, "tesseract"
    return subprocess.run([binary, *args], capture_output=True, text=True, timeout=120, env=env)

# Only on each store's own account pages, in English. A guard against a random, unrelated picture.
STORE_MARKERS = {
    "Steam": ("license", "licenses", "licensed to", "product name", "steampowered", "steam library",
              "account details", "my games", "download history", "cd key", "purchase history"),
    "GOG": ("gog.com", "gog galaxy", "order history", "my orders", "order id", "order date",
            "total paid", "redeem a code", "gog connect", "in library"),
}
DLC_WORD = re.compile(r"\bdlc\b", re.I)

DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,? (\d{4})\b", re.I), "%d %b %Y"),
    (re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,? (\d{1,2}),? (\d{4})\b", re.I), "%b %d %Y"),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "%Y-%m-%d"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "%m/%d/%Y"),
]


def available():
    return bundled_tesseract() is not None or shutil.which("tesseract") is not None


def read_text(image):
    """OCR an image into lines of text. Uses the copy bundled in this AppImage if there is one,
    otherwise the tesseract program installed on this computer."""
    if not available():
        raise RuntimeError("This needs the tesseract program. On CachyOS: sudo pacman -S tesseract tesseract-data-eng")
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "shot.png"
        if not image.save(str(path), "PNG"):
            raise RuntimeError("That file could not be read as a picture.")
        result = tesseract_run([str(path), "stdout", "--psm", "6"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "tesseract could not read that picture.")
    return result.stdout.splitlines()


def matches(lines, store):
    whole = core.words(" ".join(lines))
    return sum(1 for marker in STORE_MARKERS[store] if core.words(marker).strip() in whole)


def looks_like_steam(lines):
    """Kept for anything that still imports it directly; True for at least two Steam-only markers."""
    return matches(lines, "Steam") >= 2


def detect_store(lines):
    """'Steam', 'GOG', or None if the picture doesn't clearly show one of their account pages."""
    counts = {store: matches(lines, store) for store in STORE_MARKERS}
    best = max(counts, key=counts.get)
    return best if counts[best] >= 2 else None


def is_dlc_line(line):
    return bool(DLC_WORD.search(line))


def save_picture(image):
    """Keep the screenshot itself, compressed, so what was read can be checked again later."""
    core.private()
    folder = core.DATA / "screenshots"
    folder.mkdir(exist_ok=True)
    small = image if image.width() <= 1600 else image.scaledToWidth(1600, 1)
    name = f"{hashlib.sha256(image.bits().tobytes()).hexdigest()[:16]}.jpg"
    small.save(str(folder / name), "JPG", 80)
    return folder / name


def find_dates(line):
    import datetime
    months = {m.lower(): i + 1 for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
    hits = []
    for pattern, form in DATE_PATTERNS:
        for match in pattern.finditer(line):
            a, b, c = match.groups()
            try:
                if form == "%d %b %Y":
                    date = datetime.date(int(c), months[b.lower()[:3]], int(a))
                elif form == "%b %d %Y":
                    date = datetime.date(int(c), months[a.lower()[:3]], int(b))
                elif form == "%Y-%m-%d":
                    date = datetime.date(int(a), int(b), int(c))
                else:
                    date = datetime.date(int(c), int(a), int(b))
            except (ValueError, KeyError):
                continue
            if datetime.date(2003, 1, 1) <= date <= datetime.date.today():
                hits.append(date.isoformat())
    return hits


def overlap(a, b):
    wa, wb = set(core.words(a).split()), set(core.words(b).split())
    return len(wa & wb) / max(1, min(len(wa), len(wb))) if wa and wb else 0


def match_game(text, games, store=None):
    best, score = None, 0.5
    for game in games:
        if store and game.get("store") != store:
            continue
        mark = overlap(text, game["name"])
        if mark > score:
            best, score = game, mark
    return best


def find_matches(lines, games, store=None):
    """[{line, date, game_name_or_None, appid_or_None, dlc}], nearest line within 2 of each date wins the name.
    store, when given, only lets a date be matched to an installed game bought from that same store."""
    found = []
    for index, line in enumerate(lines):
        for date in find_dates(line):
            name_line = next((lines[i] for i in (index, index - 1, index + 1, index - 2, index + 2)
                              if 0 <= i < len(lines) and lines[i].strip() and not find_dates(lines[i])), "")
            game = match_game(name_line, games, store)
            found.append({"line": line.strip(), "date": date, "text": name_line.strip(),
                          "name": game["name"] if game else "", "appid": game["appid"] if game else None,
                          "dlc": is_dlc_line(name_line) or is_dlc_line(line)})
    return found
