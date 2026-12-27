"""Move purchases, verified status, local accounts and each game's own record (played time, test
result, favourite, attached EULAs/receipts) to another device in one file. No Steam sign-in data
exists to move. Optionally encrypted with a password only you know - this app never stores it, so
a lost password means a lost backup, same as any other encrypted archive."""
import base64, hashlib, json, lzma, os, re, tempfile
from pathlib import Path
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage
import bio, core, profile_window

KIND = "malditorium-export"
LIMIT = 500_000_000
DATE = re.compile(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2} [+-]\d{4})?")
APPID = re.compile(r"\d+|gog-[0-9a-f]+|purchase-[0-9a-f]+")
DOC_NAME = re.compile(r"[^/\\]{1,200}\.xz")
RECORD_FIELDS = {"tested", "works", "runner", "exe", "args", "bought", "bought_source",
                 "seconds", "last_played", "favourite", "launches", "dlc", "mods"}
MAGIC = b"MALDENC1"
SALT_LEN = 16
NONCE_LEN = 12
SCRYPT_N = 2 ** 17


def is_encrypted(file):
    """Whether this export needs a password before it can be read at all."""
    with open(file, "rb") as f:
        return f.read(len(MAGIC)) == MAGIC


def _key(passphrase, salt):
    return Scrypt(salt=salt, length=32, n=SCRYPT_N, r=8, p=1).derive(passphrase.encode())


def _encrypt(blob, passphrase):
    salt, nonce = os.urandom(SALT_LEN), os.urandom(NONCE_LEN)
    ciphertext = AESGCM(_key(passphrase, salt)).encrypt(nonce, blob, None)
    return MAGIC + salt + nonce + ciphertext


def _decrypt(blob, passphrase):
    salt = blob[len(MAGIC):len(MAGIC) + SALT_LEN]
    nonce = blob[len(MAGIC) + SALT_LEN:len(MAGIC) + SALT_LEN + NONCE_LEN]
    ciphertext = blob[len(MAGIC) + SALT_LEN + NONCE_LEN:]
    return AESGCM(_key(passphrase, salt)).decrypt(nonce, ciphertext, None)


def export(file, state, passphrase=None):
    accounts = profile_window.load()
    pictures = {a["id"]: base64.b64encode(profile_window.picture_path(a).read_bytes()).decode()
                for a in accounts["accounts"] if profile_window.picture_path(a).exists()}
    drawings = {a["id"]: {n: base64.b64encode((bio.folder(a["id"]) / n).read_bytes()).decode()
                          for n in a.get("bio_images", []) if (bio.folder(a["id"]) / n).is_file()}
                for a in accounts["accounts"]}
    records = {}
    for appid, record in state.items():
        if appid == "_settings" or not APPID.fullmatch(appid):
            continue
        # "backup" is a path on this device; it means nothing, or worse, the wrong thing, on another.
        clean = {k: v for k, v in record.items() if k in RECORD_FIELDS}
        # A quarantined DLC/mod's paths are this device's own too - the finding itself travels, not where its files currently sit.
        for key in ("dlc", "mods"):
            if key in clean:
                clean[key] = [{k: v for k, v in entry.items() if k not in ("quarantined_at", "quarantined_from")}
                              for entry in clean[key]]
        folder = core.DATA / "records" / appid
        documents = {f.name: base64.b64encode(f.read_bytes()).decode()
                    for f in folder.glob("*.xz")} if folder.is_dir() else {}
        if clean or documents:
            records[appid] = {"record": clean, "documents": documents}
    data = {"bio_pictures": drawings, "kind": KIND, "version": 2, "verified": core.verified(),
            "purchases": core.load_ledger(), "records": records, "accounts": accounts, "pictures": pictures}
    path = Path(file)
    tmp = path.with_name(path.name + ".tmp")
    tmp.touch(mode=0o600)
    text = json.dumps(data).encode()
    if len(text) > LIMIT:
        tmp.unlink()
        raise RuntimeError("That's too much to export in one file (likely the bio pictures or attached documents).")
    blob = lzma.compress(text, preset=6)
    if passphrase:
        blob = _encrypt(blob, passphrase)
    tmp.write_bytes(blob)
    tmp.replace(path)


def read(file, passphrase=None):
    """Check the whole file before anything is changed. It is only ever treated as data."""
    wrong = RuntimeError("That is not a Malditorium export, or it is damaged.")
    wrong_password = RuntimeError("Wrong password, or the file is damaged.")
    try:
        raw = Path(file).read_bytes()
        if raw[:len(MAGIC)] == MAGIC:
            if not passphrase:
                raise wrong_password
            try:
                raw = _decrypt(raw, passphrase)
            except InvalidTag:
                raise wrong_password from None
        text = lzma.LZMADecompressor().decompress(raw, max_length=LIMIT + 1)
        if len(text) > LIMIT:
            raise wrong
        data = json.loads(text)
        if data["kind"] != KIND or data["version"] not in (1, 2):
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
        typed = {k: v for k, v in data.get("typed_dates", {}).items() if APPID.fullmatch(k) and isinstance(v, str)}
        records = {}
        for appid, info in data.get("records", {}).items():
            if not APPID.fullmatch(appid) or not isinstance(info, dict):
                raise wrong
            record = {k: v for k, v in info.get("record", {}).items() if k in RECORD_FIELDS}
            documents = {}
            for name, encoded in info.get("documents", {}).items():
                if not DOC_NAME.fullmatch(name):
                    raise wrong
                documents[name] = base64.b64decode(encoded)
            records[appid] = {"record": record, "documents": documents}
        return {"verified": data["verified"] is True, "purchases": purchases, "accounts": accounts,
                "current": data["accounts"]["current"], "games": games, "pictures": pictures,
                "drawings": drawings, "typed": typed, "records": records}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, lzma.LZMAError):
        raise wrong from None


def bring_in(file, state, passphrase=None):
    """Merge: adds what this device lacks and never removes or replaces an account that is here."""
    data = read(file, passphrase)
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
    for appid, info in data.get("records", {}).items():
        record = state.setdefault(appid, {})
        for key, value in info["record"].items():
            record.setdefault(key, value)
        for name, blob in info["documents"].items():
            tmp_xz = Path(tempfile.mkdtemp()) / name
            tmp_xz.write_bytes(blob)
            try:
                core.attach({"appid": appid}, core.decompressed(tmp_xz))
            except Exception:
                pass  # a damaged document is skipped, not a reason to fail the whole import
    return added, len(new)
