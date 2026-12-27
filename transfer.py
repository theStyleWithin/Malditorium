"""Move purchases, verified status and local accounts to another device in one file. No Steam sign-in data exists to move."""
import base64, hashlib, json, lzma, re
from pathlib import Path
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage
import bio, core, profile_window

KIND = "malditorium-export"
OLD_KINDS = ("ownyourgamestool-export",)  # this app's name before Malditorium
LIMIT = 500_000_000
DATE = re.compile(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2} [+-]\d{4})?")


def export(file, state):
    accounts = profile_window.load()
    pictures = {a["id"]: base64.b64encode(profile_window.picture_path(a).read_bytes()).decode()
                for a in accounts["accounts"] if profile_window.picture_path(a).exists()}
    typed = {appid: r["bought"] for appid, r in state.items() if r.get("bought") and not r.get("bought_source")}
    drawings = {a["id"]: {n: base64.b64encode((bio.folder(a["id"]) / n).read_bytes()).decode()
                          for n in a.get("bio_images", []) if (bio.folder(a["id"]) / n).is_file()}
                for a in accounts["accounts"]}
    data = {"bio_pictures": drawings, "kind": KIND, "version": 1, "verified": core.verified(), "purchases": core.load_ledger(),
            "typed_dates": typed, "accounts": accounts, "pictures": pictures}
    path = Path(file)
    tmp = path.with_name(path.name + ".tmp")
    tmp.touch(mode=0o600)
    text = json.dumps(data).encode()
    if len(text) > LIMIT:
        tmp.unlink()
        raise RuntimeError("The bio pictures are too large to export in one file.")
    tmp.write_bytes(lzma.compress(text, preset=6))
    tmp.replace(path)


def read(file):
    """Check the whole file before anything is changed. It is only ever treated as data."""
    wrong = RuntimeError("That is not a Malditorium (or ownyourgamestool) export, or it is damaged.")
    try:
        raw = Path(file).read_bytes()
        text = lzma.LZMADecompressor().decompress(raw, max_length=LIMIT + 1)
        if len(text) > LIMIT:
            raise wrong
        data = json.loads(text)
        if data["kind"] not in (KIND, *OLD_KINDS) or data["version"] != 1:
            raise wrong
        purchases = {}
        for name, date, source in data["purchases"].values():
            if not (isinstance(name, str) and DATE.fullmatch(date) and source in ("licenses", "receipt")):
                raise wrong
            purchases[core.words(name)] = [name, date, source]
        accounts = []
        for old in data["accounts"]["accounts"]:
            account = {k: old[k] for k in ("id", "name", "bio", "since", "status") if isinstance(old.get(k), str)}
            account["status"] = account.get("status", "")[:profile_window.STATUS_LIMIT]
            # The id becomes part of a file name, so it must be exactly what the app makes.
            if not re.fullmatch(r"[0-9a-f]{32}", account.get("id", "")) or not account.get("name"):
                raise wrong
            account["blur"] = old.get("blur") is True
            names = old.get("bio_images", [])
            if not all(isinstance(n, str) and bio.NAME.fullmatch(n) for n in names):
                raise wrong
            account["bio_images"] = names
            if "password" in old:
                salt, digest = old["password"]
                bytes.fromhex(salt), bytes.fromhex(digest)
                account["password"] = [salt, digest]
            accounts.append(account)
        pictures = {}
        for account_id, encoded in data["pictures"].items():
            image = QImage.fromData(base64.b64decode(encoded), "PNG")
            if image.isNull():
                raise wrong
            pictures[account_id] = image
        drawings = {}
        for account_id, files in data.get("bio_pictures", {}).items():
            for name, encoded in files.items():
                blob = base64.b64decode(encoded)
                # A picture's name is its checksum, which also rules out odd file names.
                if not bio.NAME.fullmatch(name) or name.split(".")[0] != hashlib.sha256(blob).hexdigest():
                    raise wrong
                drawings.setdefault(account_id, {})[name] = blob
        games = {str(k): str(v) for k, v in data["accounts"]["games"].items()}
        typed = {k: v for k, v in data["typed_dates"].items() if re.fullmatch(r"\d+|gog-[0-9a-f]+", k) and isinstance(v, str)}
        return {"verified": data["verified"] is True, "purchases": purchases, "accounts": accounts,
                "current": data["accounts"]["current"], "games": games, "pictures": pictures, "drawings": drawings, "typed": typed}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, lzma.LZMAError):
        raise wrong from None


def bring_in(file, state):
    """Merge: adds what this device lacks and never removes or replaces an account that is here."""
    data = read(file)
    ledger = core.load_ledger()
    added = 0
    for key, entry in data["purchases"].items():
        old = ledger.get(key)
        if not old or (old[2] == "licenses" and entry[2] == "receipt"):
            added += not old
            ledger[key] = entry
    core.save_ledger(ledger)
    if data["verified"]:
        core.mark_verified()
    store = profile_window.load()
    have = {a["id"] for a in store["accounts"]}
    new = [a for a in data["accounts"] if a["id"] not in have]
    for account in new:
        store["accounts"].append(account)
        if account["id"] in data["pictures"]:
            core.private()
            data["pictures"][account["id"]].save(str(profile_window.picture_path(account)), "PNG")
        for name, blob in data["drawings"].get(account["id"], {}).items():
            core.private()
            bio.folder(account["id"]).mkdir(parents=True, exist_ok=True)
            (bio.folder(account["id"]) / name).write_bytes(blob)
    for appid, owner in data["games"].items():
        store["games"].setdefault(appid, owner)
    if not profile_window.find(store, store["current"]):
        store["current"] = data["current"] if profile_window.find(store, data["current"]) else ""
    profile_window.save(store)
    for appid, date in data["typed"].items():
        state.setdefault(appid, {}).setdefault("bought", date)
    return added, len(new)
