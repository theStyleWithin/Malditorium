"""malditorium core: find Steam games, run them without Steam, back up, record. Never edits game files."""
import email, hashlib, html, json, lzma, os, re, shlex, shutil, subprocess, sys, tempfile, time, urllib.parse
from datetime import datetime
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path
import gog

HOME = Path.home()
DATA = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "malditorium"
STATE = DATA / "state.json"
LEDGER = DATA / "purchases.json.xz"
STEAM_ROOTS = [".local/share/Steam", ".steam/steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam"]
TOOLS = re.compile(r"^(Proton|Steam Linux Runtime|Steamworks Common)", re.I)
HELPERS = re.compile(r"(unins|redist|vcred|dxsetup|crash|prereq|dotnet|setup)", re.I)
KNOWN_EXE = {"1623730": "Pal/Binaries/Win64/Palworld-Win64-Shipping.exe"}


def parse_vdf(text):
    tokens = re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text)
    root, stack, key = {}, [], None
    node = root
    for string, brace in tokens:
        if brace == "{":
            child = {}
            node[key or ""] = child
            stack.append(node)
            node, key = child, None
        elif brace == "}":
            node = stack.pop() if stack else root
        else:
            string = string.replace("\\\\", "\\").replace('\\"', '"')
            if key is None:
                key = string
            else:
                node[key], key = string, None
    return root


def read_vdf(path):
    try:
        return parse_vdf(Path(path).read_text(errors="replace"))
    except OSError:
        return {}


def libraries():
    found = {}
    for rel in STEAM_ROOTS:
        root = HOME / rel
        if not (root / "steamapps").is_dir():
            continue
        found[(root / "steamapps").resolve()] = root
        folders = read_vdf(root / "steamapps/libraryfolders.vdf").get("libraryfolders", {})
        for entry in folders.values():
            if isinstance(entry, dict) and "path" in entry:
                apps = Path(entry["path"]) / "steamapps"
                if apps.is_dir():
                    found.setdefault(apps.resolve(), root)
    return found


def extra_folders():
    """Folders the user added for GOG games kept somewhere unusual."""
    try:
        return [f for f in json.loads((DATA / "folders.json").read_text()) if isinstance(f, str)]
    except (OSError, ValueError, TypeError):
        return []


def add_folder(folder):
    if not any(gog.search(Path(folder))):
        raise RuntimeError("No GOG game was found in that folder.")
    private()
    (DATA / "folders.json").write_text(json.dumps(sorted({*extra_folders(), str(folder)})))


def scan():
    games = {}
    for apps, root in libraries().items():
        for manifest in sorted(apps.glob("appmanifest_*.acf")):
            info = read_vdf(manifest).get("AppState", {})
            appid, name, folder = info.get("appid", ""), info.get("name"), info.get("installdir")
            if not (appid.isdigit() and name and folder) or TOOLS.match(name):
                continue
            path = apps / "common" / folder
            if path.is_dir():
                games[appid] = {"appid": appid, "name": name, "dir": str(path), "root": str(root),
                                "prefix": str(apps / "compatdata" / appid / "pfx"), "store": "Steam"}
    for game in gog.scan(HOME, extra_folders()):
        games[game["appid"]] = game
    return sorted(games.values(), key=lambda g: g["name"].lower())


def cover(game, record=None):
    custom = (record or {}).get("cover")
    if custom and Path(custom).is_file():
        return custom
    if not game.get("root"):
        return None
    cache = Path(game["root"]) / "appcache/librarycache"
    for pattern in (f"{game['appid']}_library_600x900.jpg", f"{game['appid']}/**/library_600x900.jpg",
                    f"{game['appid']}/**/library_capsule.jpg"):
        for hit in cache.glob(pattern):
            return str(hit)
    return None


def pictures():
    try:
        config = (HOME / ".config/user-dirs.dirs").read_text()
        found = re.search(r'^XDG_PICTURES_DIR="(.*)"', config, re.M)
        if found:
            return Path(found[1].replace("$HOME", str(HOME)))
    except OSError:
        pass
    return HOME / "Pictures"


def cover_download_dir():
    """Where a fetched cover (e.g. from SteamGridDB) is saved - a normal, visible folder, not
    hidden away in the app's own data, since a custom cover is always just a remembered path."""
    folder = pictures() / "Malditorium covers"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def set_custom_cover(record, path):
    """Just remembers where the picture already lives on disk. Never copies it into the app's own
    data, so it keeps working after a reboot as long as the file stays where it was."""
    path = Path(path)
    if not path.is_file():
        raise RuntimeError("That file doesn't exist.")
    record["cover"] = str(path)


def clear_custom_cover(record):
    record.pop("cover", None)


def steamgriddb_key():
    """The user's own free SteamGridDB API key, kept with the app's other local settings. Empty
    string if none has been entered yet."""
    return load().get("_settings", {}).get("steamgriddb_key", "")


def set_steamgriddb_key(key):
    state = load()
    state.setdefault("_settings", {})["steamgriddb_key"] = key
    save(state)


def executables(game, folder=None):
    base = Path(folder or game["dir"])
    hits = []
    for path in base.rglob("*"):
        if not path.is_file() or HELPERS.search(path.name):
            continue
        if path.suffix.lower() == ".exe" or path.suffix in (".x86_64", ".sh"):
            hits.append(path.relative_to(base).as_posix())
        elif not path.suffix and os.access(path, os.X_OK):
            with path.open("rb") as handle:
                if handle.read(4) == b"\x7fELF":
                    hits.append(path.relative_to(base).as_posix())
    known = game.get("main") or KNOWN_EXE.get(game["appid"])
    return sorted(hits, key=lambda h: (h != known, not h.endswith("-Shipping.exe"), h.count("/"), h.lower()))


def private():
    """Only this user account may read the app's folder."""
    DATA.mkdir(parents=True, exist_ok=True)
    DATA.chmod(0o700)


def real_executable(path):
    """A file that looks like it was actually installed, not an empty placeholder."""
    try:
        return path.is_file() and path.stat().st_size > 1024 and not path.is_symlink()
    except OSError:
        return False


def verify_from_library(games):
    """Sets verified=true once a real installed Steam game is found on this PC. No Steam sign-in."""
    for game in games:
        if game.get("store") != "Steam":
            continue
        base = Path(game["dir"])
        if any(real_executable(base / rel) for rel in executables(game)):
            mark_verified()
            return True
    return False


def verified():
    try:
        return (DATA / "verified").read_text().strip() == "verified user=true"
    except OSError:
        return False


def mark_verified():
    """Set after the sign-in window has read the Licenses page. Holds no account or session data."""
    private()
    (DATA / "verified").write_text("verified user=true\n")


def load():
    old = DATA.with_name("shelf")  # the app's first name
    if old.is_dir() and not DATA.exists():
        old.rename(DATA)
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save(state):
    private()
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE)


def steam_running():
    for comm in Path("/proc").glob("[0-9]*/comm"):
        try:
            if comm.read_text().strip() == "steam":
                return True
        except OSError:
            pass
    return False


def clean_env():
    """Undo what the AppImage bundle adds, so Wine sees the normal system."""
    env = dict(os.environ)
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    env.pop("LD_LIBRARY_PATH", None)
    if original:
        env["LD_LIBRARY_PATH"] = original
    for name in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QTWEBENGINEPROCESS_PATH", "QTWEBENGINE_RESOURCES_PATH", "QTWEBENGINE_LOCALES_PATH"):
        env.pop(name, None)
    return env


def prefix_for(game):
    """A private copy of the Proton prefix, so saves carry over and Steam's stays untouched."""
    mine = DATA / "prefixes" / game["appid"]
    theirs = Path(game["prefix"] or "/nonexistent")
    if not mine.exists():
        if theirs.is_dir():
            part = mine.with_name(mine.name + ".part")
            shutil.rmtree(part, ignore_errors=True)
            shutil.copytree(theirs, part, symlinks=True)
            part.rename(mine)
        else:
            mine.mkdir(parents=True)
    return mine


def bundled_umu():
    """The copy of umu-run shipped inside this AppImage, if this is a built app and it's there."""
    if not getattr(sys, "frozen", False):
        return None
    path = Path(sys.executable).resolve().parent.parent / "umu" / "umu-run"
    return path if path.is_file() else None


def default_runner():
    """The app-wide default Proton, like Steam's own default compatibility tool. "auto" if unset."""
    return load().get("_settings", {}).get("default_runner", "auto")


def set_default_runner(name):
    state = load()
    state.setdefault("_settings", {})["default_runner"] = name
    save(state)


def adopt_proton(name):
    """Copies an already-installed Proton build into this app's own folder, so a Steam ban (or GOG
    Galaxy being removed) can't take it away. Safe to call again; does nothing once it's already ours."""
    found = protons()
    if name not in found:
        raise RuntimeError(f"{name} is not an installed Proton build.")
    source = Path(found[name])
    target = DATA / "protons" / name
    if target.exists() or source.parent == DATA / "protons":
        return target
    private()
    (DATA / "protons").mkdir(exist_ok=True)
    part = target.with_name(target.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    shutil.copytree(source, part, symlinks=True)
    part.rename(target)
    return target


def protons():
    """{name: folder} of the Proton versions installed on this computer."""
    # ProtonUp-Qt installs into these too
    places = [Path("/usr/share/steam/compatibilitytools.d"), HOME / ".config/heroic/tools/proton",
              HOME / ".local/share/lutris/runners/proton"]
    for apps, root in libraries().items():
        places += [apps / "common", root / "compatibilitytools.d"]
    places.append(DATA / "protons")  # downloaded by this app; these win over same-named ones
    found = {}
    for place in places:
        for script in place.glob("*/proton"):
            if not script.parent.name.endswith(".part"):
                found[script.parent.name] = str(script.parent)
    natural = lambda item: [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", item[0])]
    return dict(sorted(found.items(), key=natural, reverse=True))


def command(game, record):
    folder = Path(record.get("play_from") or game["dir"])
    exe = folder / record["exe"]
    if not exe.is_file():
        raise RuntimeError(f"Missing file: {exe}")
    env = clean_env()
    try:
        extra = shlex.split(record.get("args", ""))
    except ValueError:
        raise RuntimeError("The launch options have an unmatched quote.") from None
    if exe.suffix.lower() != ".exe":
        return [str(exe), *extra], env, exe.parent
    env["WINEPREFIX"] = str(prefix_for(game))
    runner = record.get("runner", "auto")
    installed = protons()
    # Automatic: the app-wide default (set like Steam's own default compatibility tool), else
    # the newest Proton this app downloaded or adopted, which a ban or an uninstalled client
    # cannot take away.
    own = [n for n, p in installed.items() if Path(p).parent == DATA / "protons"]
    preferred = default_runner()
    if runner == "auto" and preferred != "auto" and preferred in installed:
        runner = preferred
    elif runner == "auto" and own:
        runner = own[0]
    if runner not in ("auto", "wine") and runner not in installed:
        raise RuntimeError(f"{runner} is no longer installed. Pick another under Runs with.")
    umu = str(bundled_umu() or "") or shutil.which("umu-run") or shutil.which("umu-run", path=str(HOME / ".local/bin"))
    if runner != "wine" and umu:
        if game.get("store") == "GOG":
            env["GAMEID"], env["STORE"] = "umu-default", "gog"
        else:
            env["GAMEID"] = f"umu-{game['appid']}"
        if runner != "auto":
            env["PROTONPATH"] = installed[runner]
        return [umu, str(exe), *extra], env, exe.parent
    if runner != "wine" and installed:
        # No umu: run Proton's own script, with our prefix where it expects one.
        data = DATA / "compat" / game["appid"]
        data.mkdir(parents=True, exist_ok=True)
        if not (data / "pfx").exists():
            (data / "pfx").symlink_to(env.pop("WINEPREFIX"))
        env.pop("WINEPREFIX", None)
        roots = list(libraries().values())
        env.update(STEAM_COMPAT_DATA_PATH=str(data), STEAM_COMPAT_APP_ID="0",
                   STEAM_COMPAT_CLIENT_INSTALL_PATH=str(roots[0] if roots else HOME / ".local/share/Steam"))
        chosen = installed[runner] if runner != "auto" else next(iter(installed.values()))
        return [str(Path(chosen) / "proton"), "run", str(exe), *extra], env, exe.parent
    if shutil.which("wine"):
        return ["wine", str(exe), *extra], env, exe.parent
    raise RuntimeError("This is a Windows game. Install Proton (through Steam), umu-launcher or wine first.")


def launch(game, record):
    args, env, cwd = command(game, record)
    logs = DATA / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    with open(logs / f"{game['appid']}.log", "wb") as log:
        return subprocess.Popen(args, env=env, cwd=cwd, stdout=log, stderr=log, start_new_session=True)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def tree_size(path):
    return sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file() and not f.is_symlink())


def backup(game, destination, progress=lambda text: None):
    source = Path(game["dir"])
    workshop = Path(game["root"]) / "steamapps/workshop/content" / game["appid"] if game.get("root") else None
    has_workshop = bool(workshop and workshop.is_dir())
    target = Path(destination) / f"{source.name} [{game['appid']}]"
    if target.exists():
        raise RuntimeError(f"Already exists: {target}")
    if target.resolve().is_relative_to(source.resolve()):
        raise RuntimeError("Pick a backup folder outside the game folder.")
    needed = tree_size(source) + (tree_size(workshop) if has_workshop else 0)
    if shutil.disk_usage(destination).free < needed:
        raise RuntimeError("Not enough free space there.")
    part = target.with_name(target.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    progress("Copying")
    shutil.copytree(source, part / "game", symlinks=True)
    if has_workshop:
        # Its Steam Workshop mods, kept alongside the game itself - not lost just because the
        # game's own folder was backed up. Whether the game actually loads them without Steam
        # running depends on the game; some ask Steam directly, same as DLC can.
        progress("Copying Workshop mods")
        shutil.copytree(workshop, part / "workshop_mods", symlinks=True)
    lines = []
    for file in sorted((part / "game").rglob("*")):
        if file.is_file() and not file.is_symlink():
            rel = file.relative_to(part / "game")
            progress(f"Verifying {rel}")
            digest = sha256(file)
            if digest != sha256(source / rel):
                raise RuntimeError(f"Copy does not match the original: {rel}")
            lines.append(f"{digest}  game/{rel.as_posix()}\n")
    if has_workshop:
        for file in sorted((part / "workshop_mods").rglob("*")):
            if file.is_file() and not file.is_symlink():
                rel = file.relative_to(part / "workshop_mods")
                progress(f"Verifying {rel}")
                digest = sha256(file)
                if digest != sha256(workshop / rel):
                    raise RuntimeError(f"Copy does not match the original: {rel}")
                lines.append(f"{digest}  workshop_mods/{rel.as_posix()}\n")
    (part / "SHA256SUMS").write_text("".join(lines))
    part.rename(target)
    return str(target)


def record_dir(game):
    path = DATA / "records" / game["appid"]
    path.mkdir(parents=True, exist_ok=True)
    return path


def attach(game, file):
    """Copies a EULA, terms page or similar document into this game's own record, compressed
    so it doesn't take up much space. The same document is never stored twice."""
    if is_proof(Path(file)):
        raise RuntimeError("That is a receipt or Licenses page, which holds account details. Use Get purchase date instead.")
    digest = sha256(file)
    for old in record_dir(game).iterdir():
        if old.suffix == ".xz" and sha256(decompressed(old)) == digest:
            return old
    target = record_dir(game) / (Path(file).name + ".xz")
    if target.exists():
        target = target.with_name(f"{int(time.time())}-{target.name}")
    with open(file, "rb") as source, lzma.open(target, "wb", preset=6) as dest:
        shutil.copyfileobj(source, dest)
    return target


def decompressed(path):
    """The original bytes of a document attach() stored, as a temporary file you can open or hash."""
    out = Path(tempfile.mkdtemp()) / Path(path).stem
    with lzma.open(path, "rb") as source, open(out, "wb") as dest:
        shutil.copyfileobj(source, dest)
    return out


def eula_search_url(name):
    """A search engine link for this game's own EULA. Opened in your own browser; this app
    never fetches it itself, so looking one up contacts no store's server from here."""
    return "https://duckduckgo.com/html/?q=" + urllib.parse.quote(f"{name} end user license agreement EULA")


EULA_NAME = re.compile(r"(?i)\b(eula|licen[sc]e|agreement)\b")
EULA_EXT = {".txt", ".rtf", ".htm", ".html", ".pdf", ".doc", ".docx"}


def find_local_eula(game):
    """A EULA or license file already bundled with this game's own install, if there is one.
    Many Windows games ship their own, right in the game folder or one folder deeper (often a
    Redist/_CommonRedist/Legal folder). Only looks two folders deep, so even a huge game checks
    fast. Entirely local; no request anywhere."""
    base = Path(game.get("play_from") or game["dir"])
    if not base.is_dir():
        return None
    candidates = []
    for folder in [base] + [d for d in base.iterdir() if d.is_dir()]:
        try:
            entries = folder.iterdir()
        except OSError:
            continue
        for entry in entries:
            if entry.is_file() and entry.suffix.lower() in EULA_EXT and EULA_NAME.search(entry.stem):
                candidates.append(entry)
    if not candidates:
        return None
    candidates.sort(key=lambda p: (len(p.parts), p.stat().st_size))
    return candidates[0]


def batch_attach_eulas(games, state):
    """Attaches each game's own local EULA/license file, for every game it can find one for.
    A game it can't find one for is simply skipped, not treated as an error."""
    attached, skipped = [], []
    for game in games:
        found = find_local_eula(game)
        if not found:
            skipped.append(game["name"])
            continue
        attach(game, found)
        write_record(game, state.setdefault(game["appid"], {}))
        attached.append(game["name"])
    return attached, skipped


def plain(markup):
    markup = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    return " ".join(html.unescape(re.sub(r"(?s)<[^>]+>", " ", markup)).split())


def words(text):
    return " " + " ".join(re.findall(r"\w+", text.lower().replace("\u2122", "").replace("\u00ae", ""))) + " "


def licence_date(page, name):
    """Date for this exact game in a saved store.steampowered.com/account/licenses page."""
    hits = []
    for row in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", page):
        cells = [plain(c) for c in re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", row)]
        if len(cells) < 2 or words(re.sub(r"^Remove ", "", cells[1])) != words(name):
            continue
        for form in ("%d %b, %Y", "%b %d, %Y"):
            try:
                hits.append(datetime.strptime(cells[0], form))
            except ValueError:
                pass
    return min(hits).strftime("%Y-%m-%d") if hits else None


def receipt_date(data, name):
    """Date and time a saved Steam receipt email was sent, if it is from Steam and names the game."""
    message = email.message_from_bytes(data, policy=policy.default)
    sender = str(message.get("From", ""))
    if not re.search(r"@(?:[\w-]+\.)*steampowered\.com>?\s*$", sender, re.I):
        raise RuntimeError("That email is not from a steampowered.com address.")
    body = " ".join(plain(part.get_content()) for part in message.walk()
                    if part.get_content_type() in ("text/plain", "text/html"))
    if words(name) not in words(body):
        raise RuntimeError(f"That email does not mention {name}.")
    if not message.get("Date"):
        raise RuntimeError("That email has no date.")
    return parsedate_to_datetime(str(message["Date"])).strftime("%Y-%m-%d %H:%M %z")


STEAM_LIBRARIES = {"steam_api.dll", "steam_api64.dll", "libsteam_api.so"}
NEEDS = {"high": "High: the program has Steam's DRM wrapper",
         "some": "Unsure: uses Steam's library, so test it",
         "low": "Low: no Steam files found"}


def wrapped(exe):
    """True if a Windows program has the .bind section that Steam's DRM wrapper adds. Only reads the header."""
    try:
        with open(exe, "rb") as handle:
            start = handle.read(64)
            if start[:2] != b"MZ":
                return False
            handle.seek(int.from_bytes(start[60:64], "little"))
            head = handle.read(24)
            if head[:4] != b"PE\0\0":
                return False
            count = int.from_bytes(head[6:8], "little")
            handle.seek(int.from_bytes(head[20:22], "little"), 1)
            table = handle.read(40 * min(count, 96))
    except OSError:
        return False
    return any(table[i:i + 8].rstrip(b"\0") == b".bind" for i in range(0, len(table), 40))


def note_dlc(record, name, works, note=""):
    """Records what you found testing one piece of DLC by hand: whether it actually works with
    Steam closed, or needs it. This is never checked automatically - a game's own Steamworks DLC
    check (if it has one) asks the Steam client, not this app, and doesn't care what files are on
    disk, so the only honest way to know is to try it yourself. Re-noting the same name (matched
    case-insensitively, since you're typing it from memory each time) updates that entry instead
    of adding a duplicate."""
    name = name.strip()
    if not name:
        raise RuntimeError("Name the DLC first.")
    entries = record.setdefault("dlc", [])
    for existing in entries:
        if existing["name"].lower() == name.lower():
            existing.update(works=bool(works), note=note.strip(), when=time.strftime("%Y-%m-%d"))
            return existing
    entry = {"name": name, "works": bool(works), "note": note.strip(), "when": time.strftime("%Y-%m-%d")}
    entries.append(entry)
    return entry


def remove_dlc_note(record, name):
    entries = record.get("dlc", [])
    record["dlc"] = [e for e in entries if e["name"].lower() != name.strip().lower()]


def find_dlc_folder(game, dlc_name):
    """If a DLC you've noted has its own separate install folder - found the same way this app
    finds any Steam game, by reading that app's own appmanifest, matched against the name you
    typed - the path to it. None if no match is found, or if the match's folder is the same as
    (or nested inside/around) the base game's own folder: that means its
    content is merged into the base game's own files on disk, and this app won't guess at telling
    them apart. Steam games only; never touches a GOG install (GOG doesn't have separate DLC
    depots this app can check the same way)."""
    if game.get("store") != "Steam" or not game.get("root"):
        return None
    apps = Path(game["root"]) / "steamapps"
    base_dir = Path(game["dir"]).resolve()
    dlc_name = dlc_name.strip().lower()
    for manifest in sorted(apps.glob("appmanifest_*.acf")):
        info = read_vdf(manifest).get("AppState", {})
        appid, name, folder = info.get("appid", ""), info.get("name"), info.get("installdir")
        if not (appid.isdigit() and name and folder) or appid == game["appid"]:
            continue
        name = name.lower()
        if not (dlc_name in name or name in dlc_name):
            continue
        candidate = apps / "common" / folder
        if not candidate.is_dir():
            continue
        candidate = candidate.resolve()
        if candidate == base_dir or base_dir in candidate.parents or candidate in base_dir.parents:
            continue  # merged with (or nested in/around) the base game's own files - not separable
        return candidate
    return None


def quarantine_dlc(game, entry):
    """Moves a separable DLC's own folder aside - reversible, never a permanent delete. Only ever
    called on a folder find_dlc_folder has already confirmed is wholly separate from the base
    game's own files. If you ever reinstall through Steam again, Steam will likely want to
    re-download this DLC - that's expected, same as uninstalling it through Steam's own DLC list
    would do."""
    folder = find_dlc_folder(game, entry["name"])
    if not folder:
        raise RuntimeError("Couldn't find a safely separate folder for that DLC.")
    dest = DATA / "dlc_quarantine" / game["appid"] / folder.name
    if dest.exists():
        raise RuntimeError("Already set aside.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(folder), str(dest))
    entry["quarantined_at"] = str(dest)
    entry["quarantined_from"] = str(folder)
    return dest


def restore_dlc(entry):
    at, origin = entry.get("quarantined_at"), entry.get("quarantined_from")
    if not at or not Path(at).exists():
        raise RuntimeError("Nothing set aside to restore.")
    Path(origin).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(at, origin)
    entry.pop("quarantined_at", None)
    entry.pop("quarantined_from", None)


def installed_workshop_mods(game):
    """Steam Workshop items currently downloaded for this game, each already in its own numbered
    folder - no name-matching needed to tell them apart, since Workshop keeps every item cleanly
    separate from the game's own files and from each other. Named by title where a local cache of
    it exists, else by its numeric Workshop ID. Steam games only."""
    if game.get("store") != "Steam" or not game.get("root"):
        return []
    content = Path(game["root"]) / "steamapps/workshop/content" / game["appid"]
    if not content.is_dir():
        return []
    titles = {}
    acf = Path(game["root"]) / "steamapps/workshop" / f"appworkshop_{game['appid']}.acf"
    info = read_vdf(acf).get("AppWorkshop", {})
    for section in info.values():
        if isinstance(section, dict):
            for item_id, details in section.items():
                if isinstance(details, dict) and details.get("title"):
                    titles[item_id] = details["title"]
    return sorted(({"id": f.name, "path": str(f), "title": titles.get(f.name)}
                  for f in content.iterdir() if f.is_dir()), key=lambda m: m["id"])


def note_mod(record, name, works, note=""):
    """Records what you found testing one mod by hand: whether it actually works with Steam
    closed, or needs it. Same reasoning as DLC - some mods (Workshop subscription checks,
    stats, anti-cheat-adjacent verification) also ask the Steam client directly, which this app
    can't and won't answer on its behalf, so the only honest way to know is to try it yourself.
    Re-noting the same name (matched case-insensitively) updates that entry instead of adding a
    duplicate."""
    name = name.strip()
    if not name:
        raise RuntimeError("Name the mod first.")
    entries = record.setdefault("mods", [])
    for existing in entries:
        if existing["name"].lower() == name.lower():
            existing.update(works=bool(works), note=note.strip(), when=time.strftime("%Y-%m-%d"))
            return existing
    entry = {"name": name, "works": bool(works), "note": note.strip(), "when": time.strftime("%Y-%m-%d")}
    entries.append(entry)
    return entry


def remove_mod_note(record, name):
    entries = record.get("mods", [])
    record["mods"] = [e for e in entries if e["name"].lower() != name.strip().lower()]


def find_mod_folder(game, mod_name):
    """If a noted mod can be found as a wholly separate folder - a Steam Workshop item (matched by
    title or numeric ID), or an immediate subfolder of the game's own install directory whose name
    matches - the path to it. None otherwise: a mod whose files are loose, mixed directly into the
    game's own folders (common for a manual, non-Workshop install with no mod manager keeping it
    separate) can't be safely told apart from the game's own files, so this won't guess. If you
    need it gone, remove it through the mod's own installer, Vortex/MO2, or however you set it up -
    it's easy enough to get back later anyway (Nexus Mods, Workshop, wherever it came from)."""
    mod_name = mod_name.strip().lower()
    for mod in installed_workshop_mods(game):
        if mod_name == mod["id"].lower() or (mod["title"] and mod_name in mod["title"].lower()):
            return Path(mod["path"])
    base_dir = Path(game.get("dir", ""))
    if not base_dir.is_dir():
        return None
    for child in sorted(base_dir.iterdir()):
        if child.is_dir() and mod_name in child.name.lower():
            return child.resolve()
    return None


def quarantine_mod(game, entry):
    """Moves a separable mod's own folder aside - reversible, never a permanent delete. Only ever
    called on a folder find_mod_folder has already confirmed is wholly separate from the game's
    own files."""
    folder = find_mod_folder(game, entry["name"])
    if not folder:
        raise RuntimeError("Couldn't find a safely separate folder for that mod.")
    dest = DATA / "mod_quarantine" / game["appid"] / folder.name
    if dest.exists():
        raise RuntimeError("Already set aside.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(folder), str(dest))
    entry["quarantined_at"] = str(dest)
    entry["quarantined_from"] = str(folder)
    return dest


def restore_mod(entry):
    at, origin = entry.get("quarantined_at"), entry.get("quarantined_from")
    if not at or not Path(at).exists():
        raise RuntimeError("Nothing set aside to restore.")
    Path(origin).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(at, origin)
    entry.pop("quarantined_at", None)
    entry.pop("quarantined_from", None)


def set_save_folder(game, record, folder):
    """Makes a save folder you point at (there's no reliable way to find one automatically - it
    varies by engine, Proton prefix layout and store) redirect straight into Malditorium's own
    keeping: its current contents are copied in first, as an automatic backup, then the folder
    itself is replaced with a symlink to that copy. From then on, the game reads and writes its
    saves there directly - no sync code, no background process, just the filesystem doing the
    work, independent of Steam Cloud, a Proton prefix being rebuilt, or Steam being present at all.
    Reversible any time with restore_save_folder. Refuses outright rather than guess wrong: if the
    folder doesn't exist, is already a symlink (already redirected, possibly elsewhere), is the
    game's own install folder (never touched, by design), or there isn't enough free space to copy
    it safely first."""
    folder = Path(folder)
    if not folder.is_dir():
        raise RuntimeError("That folder doesn't exist.")
    if folder.is_symlink():
        raise RuntimeError("That folder is already a symlink - restore it first if it's already redirected.")
    game_dir = Path(game["dir"]).resolve()
    resolved = folder.resolve()
    if resolved == game_dir or game_dir in resolved.parents or resolved in game_dir.parents:
        raise RuntimeError("That's the game's own install folder - pick its actual save folder instead.")
    dest = DATA / "saves" / game["appid"]
    if dest.exists():
        raise RuntimeError("A save is already redirected for this game - restore it first.")
    if shutil.disk_usage(DATA).free < tree_size(folder):
        raise RuntimeError("Not enough free space to copy that folder safely first.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(folder, dest, symlinks=True)
    shutil.rmtree(folder)
    folder.symlink_to(dest, target_is_directory=True)
    record["save_folder"] = str(folder)
    return dest


def restore_save_folder(record):
    """Puts a redirected save folder back exactly as it was: real files again, no symlink, at the
    same path the game originally used."""
    path = record.get("save_folder")
    if not path or not Path(path).is_symlink():
        raise RuntimeError("No redirected save folder on record for this game.")
    folder = Path(path)
    source = folder.resolve()
    folder.unlink()
    if source.is_dir():
        shutil.copytree(source, folder, symlinks=True)
        shutil.rmtree(source)
    else:
        folder.mkdir(parents=True, exist_ok=True)
    record.pop("save_folder", None)


def log_launch(record, estimate, elapsed):
    """Keeps a short local history of how quickly a game exited after Play, next to the Steam-need
    estimate at the time. For reviewing and improving that estimate later. Nothing here is
    uploaded anywhere; it's the same local record.json every other per-game fact already lives in."""
    entry = {"when": time.strftime("%Y-%m-%d %H:%M"), "elapsed": round(elapsed), "estimate": estimate}
    history = record.setdefault("launches", [])
    history.append(entry)
    del history[:-20]
    return entry


def steam_need(folder, exe=None):
    """An estimate of how much a game leans on Steam. Testing with Steam closed is the real answer."""
    base = Path(folder)
    if exe and wrapped(base / exe):
        return "high"
    for _, _, files in os.walk(base):
        if any(name.lower() in STEAM_LIBRARIES for name in files):
            return "some"
    return "low"


def load_ledger():
    """The only thing kept from receipts: game name, purchase date and where the date came from."""
    try:
        return json.loads(lzma.decompress(LEDGER.read_bytes()))
    except FileNotFoundError:
        return {}


def save_ledger(ledger):
    private()
    text = json.dumps(ledger, separators=(",", ":"), sort_keys=True).encode()
    tmp = LEDGER.with_name(LEDGER.name + ".tmp")
    tmp.write_bytes(lzma.compress(text, preset=9 | lzma.PRESET_EXTREME))
    tmp.replace(LEDGER)


def is_proof(file):
    """A saved Steam licenses page, or an email from Steam."""
    kind = file.suffix.lower()
    if kind not in (".eml", ".html", ".htm") or not file.is_file() or file.stat().st_size > 20_000_000:
        return False
    if kind != ".eml":
        return b"license_date_col" in file.read_bytes()
    sender = str(email.message_from_bytes(file.read_bytes(), policy=policy.default).get("From", ""))
    return bool(re.search(r"@(?:[\w-]+\.)*steampowered\.com>?\s*$", sender, re.I))


def add_page(ledger, markup):
    for row in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", markup):
        cells = [plain(c) for c in re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", row)]
        if len(cells) < 2:
            continue
        name = re.sub(r"^Remove ", "", cells[1])
        date = licence_date(f"<tr>{row}</tr>", name)
        old = ledger.get(words(name))
        # A receipt has the time, so a later licenses page does not replace it.
        if date and not (old and (old[2] == "receipt" or old[1] <= date)):
            ledger[words(name)] = [name, date, "licenses"]


def add_email(ledger, data, names):
    for name in names:
        try:
            when = receipt_date(data, name)
        except (RuntimeError, ValueError, LookupError):
            continue
        old = ledger.get(words(name))
        # Another email that only mentions the game must not move its purchase date.
        if old and abs((datetime.fromisoformat(when[:10]) - datetime.fromisoformat(old[1][:10])).days) > 1:
            continue
        ledger[words(name)] = [name, when, "receipt"]


def proof_files(folder):
    found = []
    for file in sorted(Path(folder).iterdir()) if Path(folder).is_dir() else []:
        try:
            if is_proof(file):
                found.append(file)
        except (OSError, ValueError, LookupError):
            continue
    return found


def read_proofs(files, games):
    """Take names and dates from receipt files into the ledger. The files themselves are not copied."""
    ledger = load_ledger()
    games = [g for g in games if g.get("store") != "GOG"]
    found = []
    for file in files:
        try:
            if is_proof(file):
                found.append(file)
        except (OSError, ValueError, LookupError):
            continue
    # Licenses pages first: they give the names to look for in emails.
    for file in sorted(found, key=lambda f: f.suffix.lower() == ".eml"):
        if file.suffix.lower() == ".eml":
            names = {words(g["name"]): g["name"] for g in games}
            names.update({key: entry[0] for key, entry in ledger.items()})
            add_email(ledger, file.read_bytes(), names.values())
        else:
            add_page(ledger, file.read_text(errors="replace"))
    save_ledger(ledger)
    return len(found)


def purchases():
    """Every purchase known, installed or not."""
    return sorted(((date, name) for name, date, _ in load_ledger().values()), reverse=True)


def purchase_only_id(name):
    """A stable key for a purchased-but-not-installed game, so proof of purchase (a EULA, a
    receipt) can still be attached to it. The same name always gets the same key, so reopening
    the app, or this game staying uninstalled for years, doesn't lose anything already attached."""
    return "purchase-" + hashlib.sha1(words(name).encode()).hexdigest()[:16]


def virtual_game(name):
    """A placeholder for a purchased game that isn't installed: enough to record ownership
    against (attach a EULA, note the purchase date), nothing that implies it can be launched."""
    return {"appid": purchase_only_id(name), "name": name, "store": "Unknown", "dir": "", "root": "", "prefix": ""}


def purchase_date(name):
    """The date already on record for this purchase, by name - the same ledger "All purchases"
    reads from. For a game that isn't installed, there's no record to scan a fresh receipt
    against, but the date is usually already known; this is how its own Ownership record
    picks that date up without the user re-entering it."""
    key = words(name)
    for stored_name, date, _ in load_ledger().values():
        if words(stored_name) == key:
            return date
    return None


def discard_old_copies():
    """Earlier builds kept whole pages and emails. Take what is needed from them, then delete those copies."""
    old = [f for pattern in ("receipts/*", "records/*/*") for f in DATA.glob(pattern)]
    proofs = []
    for file in old:
        try:
            if is_proof(file):
                proofs.append(file)
        except (OSError, ValueError, LookupError):
            continue
    if proofs:
        read_proofs(proofs, scan())
        for file in proofs:
            file.unlink()


def downloads():
    try:
        config = (HOME / ".config/user-dirs.dirs").read_text()
        found = re.search(r'^XDG_DOWNLOAD_DIR="(.*)"', config, re.M)
        if found:
            return Path(found[1].replace("$HOME", str(HOME)))
    except OSError:
        pass
    return HOME / "Downloads"


def scan_receipts(games, state, folder=None):
    """Read any receipts in a folder, then date every matching game from the ledger."""
    games = list(games)
    discard_old_copies()
    count = 0
    if folder and Path(folder).is_dir():
        count = read_proofs(sorted(Path(folder).iterdir()), games)
    ledger, matched = load_ledger(), set()
    sources = {"licenses": "Steam licenses page (date only)", "receipt": "Steam receipt email (time it was sent)"}
    for game in games:
        if game.get("store") == "GOG":
            continue
        entry = ledger.get(words(game["name"]))
        if entry:
            record = state.setdefault(game["appid"], {})
            record.update(bought=entry[1], bought_source=sources[entry[2]])
            write_record(game, record)
            matched.add(game["appid"])
    return count, matched


def display_name(game):
    """The Steam profile name of the latest user. Never the login name."""
    users = read_vdf(Path(game.get("root", "")) / "config/loginusers.vdf").get("users", {})
    ranked = sorted((u for u in users.values() if isinstance(u, dict)),
                    key=lambda u: (u.get("MostRecent", u.get("mostrecent")) == "1", u.get("Timestamp", "")), reverse=True)
    return " ".join(ranked[0].get("PersonaName", "").split()) if ranked else ""


def write_record(game, record):
    installed = bool(game.get("dir"))
    gog_game = game.get("store") == "GOG"
    store = "GOG" if gog_game else ("Steam" if installed else (game.get("store") or "Unknown"))
    terms = "GOG User Agreement" if gog_game else "Steam Subscriber Agreement" if installed else "the store's own terms"
    folder = record_dir(game)
    files = sorted(f.name.removesuffix(".xz") for f in folder.iterdir() if f.name != "RECORD.md")
    tested = record.get("tested")
    who = display_name(game)
    owned = f"bought=true ({who})" if who else "bought=true"
    if not record.get("bought"):
        owned = "No purchase date recorded"
    result = f"{'Yes' if record.get('works') else 'No'}, tested {tested}" if tested else "Not tested yet"
    game_id = "Not installed; tracked by name only" if not installed else game["appid"].removeprefix("gog-")
    text = f"""# Ownership record (my own record, not a license)

- **Game:** {game['name']}
- **Purchase:** {owned}
- **Signed-in check:** {'verified user=true' if verified() else 'not done'}
- **{store} game ID:** {game_id}
- **Bought from:** {store}, on {record.get('bought') or '(date not entered)'}
- **Date taken from:** {record.get('bought_source') or 'Typed by me'}
- **Licensed under:** the {terms} and the game's EULA
- **Runs without {store}'s launcher:** {result if installed else 'Not installed, so not tested'}
- **Backup:** {record.get('backup') or 'None'}

## Attached copies
(stored compressed, in this folder, as a matching .xz file)
{chr(10).join('- ' + f for f in files) or '- None yet. Add the EULA and the store terms.'}

## Launch history
(local only; for reviewing and improving the Steam-need estimate, never uploaded anywhere)
{chr(10).join(f"- {e['when']} — exited after {e['elapsed']}s (estimated need: {e['estimate']})" for e in record.get("launches", [])) or '- None yet.'}

## DLC, tested one by one
(found by hand, playing each one with Steam closed - never an automatic Steamworks ownership check, which this app never makes)
{chr(10).join(f"- {e['name']}: {'Works without ' + store if e['works'] else 'Needs ' + store} (tested {e['when']})" + (f" — {e['note']}" if e.get('note') else "") for e in record.get("dlc", [])) or '- None noted yet.'}

## Mods, tested one by one
(same idea as DLC above - some mods also ask Steam directly, which this app can't and won't answer on their behalf)
{chr(10).join(f"- {e['name']}: {'Works without ' + store if e['works'] else 'Needs ' + store} (tested {e['when']})" + (f" — {e['note']}" if e.get('note') else "") for e in record.get("mods", [])) or '- None noted yet.'}

## Save folder
{f"Redirected: {record['save_folder']} now reads and writes straight into this app's own keeping" if record.get("save_folder") else "Not redirected - the game saves wherever it normally does."}
"""
    (folder / "RECORD.md").write_text(text)
    return folder / "RECORD.md"


def shortcut(game):
    apps = HOME / ".local/share/applications"
    apps.mkdir(parents=True, exist_ok=True)
    program = os.environ.get("APPIMAGE")
    if not program:
        raise RuntimeError("Shortcuts need the AppImage version of malditorium.")
    name = re.sub(r"[\r\n]", " ", game["name"])
    quoted = program.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    icon = cover(game) or "applications-games"
    path = apps / f"malditorium-{game['appid']}.desktop"
    path.write_text(f'[Desktop Entry]\nType=Application\nName={name}\nExec="{quoted}" --play {game["appid"]}\n'
                    f"Icon={icon}\nCategories=Game;\nTerminal=false\n")
    return path
