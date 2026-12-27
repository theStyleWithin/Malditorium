"""Download GE-Proton from its public GitHub releases, the same source ProtonUp-Qt uses. No Steam needed."""
import hashlib, json, os, shutil, ssl, tarfile, tempfile, urllib.request
from pathlib import Path
import core

API = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases?per_page=8"
CERTIFICATES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")


def fetch(url):
    """Verified HTTPS only. Sends nothing about the user."""
    if not url.startswith("https://"):
        raise RuntimeError("Refusing a download that is not HTTPS.")
    context = ssl.create_default_context()
    for bundle in CERTIFICATES:  # the AppImage must use this computer's certificates
        if os.path.exists(bundle):
            context.load_verify_locations(bundle)
    request = urllib.request.Request(url, headers={"User-Agent": "Malditorium"})
    return urllib.request.urlopen(request, context=context, timeout=60)


def pick(releases):
    """The 64-bit PC download and its checksum for each release."""
    found = []
    for release in releases:
        assets = {a["name"]: a for a in release.get("assets", [])}
        for name, asset in assets.items():
            checksum = assets.get(name.removesuffix(".tar.gz") + ".sha512sum")
            if name.endswith(".tar.gz") and checksum and not any(x in name.lower() for x in ("aarch64", "arm64")):
                found.append({"tag": release["tag_name"], "file": name, "size": asset.get("size", 0),
                              "url": asset["browser_download_url"], "checksum": checksum["browser_download_url"]})
                break
    return found


def releases():
    with fetch(API) as reply:
        return pick(json.load(reply))


def install(release, progress=lambda text: None):
    home = core.DATA / "protons"
    core.private()
    home.mkdir(exist_ok=True)
    if shutil.disk_usage(home).free < max(release["size"] * 4, 1):
        raise RuntimeError("Not enough free space for Proton.")
    with fetch(release["checksum"]) as reply:
        wanted = reply.read(4096).decode().split()[0]
    with tempfile.TemporaryDirectory(dir=home, suffix=".part") as work:
        work = Path(work)
        archive, digest, done = work / "proton.tar.gz", hashlib.sha512(), 0
        with fetch(release["url"]) as reply, open(archive, "wb") as out:
            while block := reply.read(1 << 20):
                out.write(block)
                digest.update(block)
                done += len(block)
                progress(f"Downloading {release['tag']}: {done // 1_000_000} MB")
        if digest.hexdigest() != wanted:
            raise RuntimeError("The download does not match its published checksum, so it was thrown away.")
        progress(f"Unpacking {release['tag']}")
        with tarfile.open(archive) as tar:
            tar.extractall(work / "out", filter="data")  # refuses files that would land outside
        inside = [p for p in (work / "out").iterdir() if (p / "proton").is_file()]
        if len(inside) != 1:
            raise RuntimeError("That download is not a Proton build.")
        target = home / inside[0].name
        if target.exists():
            raise RuntimeError(f"You already have {target.name}.")
        inside[0].rename(target)
    return target.name
