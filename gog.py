"""Find installed GOG games. Only reads files."""
import hashlib, json, os, re
from pathlib import Path

HEROIC = [".config/heroic", ".var/app/com.heroicgameslauncher.hgl/config/heroic"]
PLACES = ["GOG Games", "Games"]
DEPTH = 5


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig", errors="replace"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def describe(folder):
    """A game entry if this folder holds a GOG game, else None."""
    infos = [read_json(f) for f in sorted(folder.glob("goggame-*.info"))]
    infos = [i for i in infos if str(i.get("gameId", "")).isdigit() and i.get("name")]
    if infos:
        # DLC adds its own file; the base game is the one that is its own root.
        base = next((i for i in infos if i.get("gameId") == i.get("rootGameId")), infos[0])
        main = next((t.get("path", "") for t in base.get("playTasks", [])
                     if isinstance(t, dict) and t.get("isPrimary")), "")
        return {"appid": f"gog-{base['gameId']}", "name": str(base["name"]), "main": main.replace("\\", "/")}
    if (folder / "gameinfo").is_file() and (folder / "start.sh").is_file():
        try:
            name = (folder / "gameinfo").read_text(errors="replace").splitlines()[0].strip()
        except (OSError, IndexError):
            return None
        if name:
            return {"appid": "gog-" + hashlib.sha1(name.encode()).hexdigest()[:12], "name": name, "main": "start.sh"}
    return None


def search(folder, depth=0):
    try:
        found = describe(folder)
        if found:
            yield folder, found
            return
        if depth < DEPTH:
            for child in sorted(folder.iterdir()):
                skip = child.name.startswith(".") or child.name.lower() in ("windows", "users", "dosdevices")
                if not skip and child.is_dir() and not child.is_symlink():
                    yield from search(child, depth + 1)
    except OSError:
        return


def heroic(home):
    """{install folder: wine prefix} for GOG games Heroic installed."""
    found = {}
    for rel in HEROIC:
        root = home / rel
        for entry in read_json(root / "gog_store/installed.json").get("installed", []):
            if not isinstance(entry, dict) or not entry.get("install_path"):
                continue
            app = str(entry.get("appName", ""))
            settings = read_json(root / "GamesConfig" / f"{app}.json").get(app, {}) if app.isdigit() else {}
            prefix = settings.get("winePrefix", "") if isinstance(settings, dict) else ""
            if prefix and (Path(prefix) / "pfx").is_dir():
                prefix = str(Path(prefix) / "pfx")
            found[Path(entry["install_path"])] = prefix
    return found


def scan(home, extra=()):
    games, prefixes = {}, heroic(home)
    places = list(prefixes) + [home / p for p in PLACES] + [Path(p) for p in extra]
    for place in places:
        if not place.is_dir():
            continue
        for folder, found in search(place):
            prefix = prefixes.get(folder, "")
            if not prefix and "drive_c" in folder.parts:
                prefix = str(Path(*folder.parts[:folder.parts.index("drive_c")]))
            games.setdefault(found["appid"], {**found, "dir": str(folder), "root": "", "prefix": prefix, "store": "GOG"})
    return list(games.values())
