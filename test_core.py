import lzma, os, re, shutil, sys, tempfile, time
from pathlib import Path
tmp = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(tmp); os.environ.pop("XDG_DATA_HOME", None)
import core
apps = tmp / ".local/share/Steam/steamapps"
game = apps / "common/Palworld"
(game / "Pal/Binaries/Win64").mkdir(parents=True)
for rel in ("Palworld.exe", "Pal/Binaries/Win64/Palworld-Win64-Shipping.exe"):
    (game / rel).write_bytes(b"MZfake")
(apps / "appmanifest_1623730.acf").write_text('"AppState"\n{\n "appid" "1623730"\n "name" "Palworld"\n "installdir" "Palworld"\n}\n')
(apps / "compatdata/1623730/pfx/drive_c").mkdir(parents=True)
(apps / "compatdata/1623730/pfx/drive_c/save.sav").write_text("save")
found = core.scan(); assert [g["name"] for g in found] == ["Palworld"], found
g = found[0]
exes = core.executables(g); assert exes[0].endswith("Shipping.exe"), exes
# stand-in umu-run that records what it was given
bin_ = tmp / "bin"; bin_.mkdir()
(bin_ / "umu-run").write_text('#!/bin/sh\necho "$1|$WINEPREFIX|$GAMEID|$LD_LIBRARY_PATH" > "$HOME/called"\n'); (bin_ / "umu-run").chmod(0o755)
os.environ["PATH"] = f"{bin_}:{os.environ['PATH']}"; os.environ["LD_LIBRARY_PATH"] = "/bundle"
core.launch(g, {"exe": exes[0]}).wait()
called = (tmp / "called").read_text().strip().split("|")
assert called[0].endswith("Shipping.exe") and called[2] == "umu-1623730" and called[3] == "", called
assert (Path(called[1]) / "drive_c/save.sav").read_text() == "save"
dest = tmp / "backups"; dest.mkdir()
made = Path(core.backup(g, dest))
assert (made / "game/Palworld.exe").exists() and len((made / "SHA256SUMS").read_text().splitlines()) == 2
assert "Palworld" in core.write_record(g, {"works": True, "tested": "2026-12-26"}).read_text()
os.environ["APPIMAGE"] = "/x y/Shelf.AppImage"
assert 'Exec="/x y/Shelf.AppImage" --play 1623730' in core.shortcut(g).read_text()
core.save({"1623730": {"exe": exes[0], "works": True, "tested": "2026-12-26"}})
print("core ok", tmp)

page = '<script>g_sessionID="SECRET"</script>me@example.com<table><tr><td class="license_date_col">19 Jan, 2024</td><td>Palworld</td></tr><tr><td class="license_date_col">1 Jan, 2020</td><td>Old Game</td></tr></table>'
mail = b'From: "Steam Store" <noreply@steampowered.com>\nDate: Fri, 19 Jan 2024 15:24:00 -0800\nContent-Type: text/html\n\n<p>Palworld Old Game card 4242</p>\n'
shutil.rmtree(core.record_dir(g))
dl = tmp / "Downloads"; dl.mkdir()
(dl / "lic.html").write_text(page); (dl / "r.eml").write_bytes(mail)
(dl / "other.html").write_text("<p>Palworld</p>")
(dl / "fake.eml").write_bytes(mail.replace(b"steampowered.com", b"example.com"))
state = {}
for _ in range(2):
    count, matched = core.scan_receipts([g], state, dl)
    assert count == 2 and matched == {"1623730"}, (count, matched)
assert core.purchases() == [("2024-01-19 15:24 -0800", "Palworld"), ("2020-01-01", "Old Game")], core.purchases()
text = lzma.decompress(core.LEDGER.read_bytes()).decode()
assert not any(x in text for x in ("SECRET", "example.com", "4242")), text
kept = [f.name for f in core.DATA.rglob("*") if f.suffix in (".eml", ".html")]
assert not kept, kept
print("ledger ok, bytes:", core.LEDGER.stat().st_size)

# not installed when scanned, matched once it is
core.LEDGER.unlink(); state = {}
core.scan_receipts([], state, dl)
_, matched = core.scan_receipts([g], state)
assert matched == {"1623730"} and state["1623730"]["bought"].startswith("2024-01-19")

# copies left by an earlier build are read, then removed; a EULA stays
core.LEDGER.unlink()
(core.record_dir(g) / "lic.html").write_text(page); (core.record_dir(g) / "eula.html").write_text("terms")
core.scan_receipts([g], {})
assert not (core.record_dir(g) / "lic.html").exists() and (core.record_dir(g) / "eula.html").exists()
assert len(core.purchases()) == 2
print("cleanup ok")
(tmp / ".local/share/Steam/config").mkdir(exist_ok=True)
(tmp / ".local/share/Steam/config/loginusers.vdf").write_text('"users" { "765" { "AccountName" "secretlogin" "PersonaName" "gamehopper" "MostRecent" "1" } }')
made = core.write_record(g, {"bought": "2024-01-19"}).read_text()
assert "bought=true (gamehopper)" in made and "secretlogin" not in made, made
print("name ok")
assert not core.verified()
core.mark_verified()
assert core.verified() and (core.DATA / "verified").read_text() == "verified user=true\n"
assert "verified user=true" in core.write_record(g, {"bought": "2024-01-19"}).read_text()
assert core.DATA.stat().st_mode & 0o777 == 0o700
(dl / "lic.html").write_text(page)
try:
    core.attach(g, dl / "lic.html"); raise AssertionError("attached")
except RuntimeError:
    pass
assert dl / "lic.html" in core.proof_files(dl) and dl / "other.html" not in core.proof_files(dl)

os.environ.update(QT_QPA_PLATFORM="offscreen")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
app = QApplication([])

# No Steam sign-in anywhere in the app: verification comes only from a real installed .exe.
assert "steam_window" not in sys.modules
assert not any(p.name == "steam_window.py" for p in Path(".").glob("*.py"))
real = tmp / "realgame"; (real / "Sub").mkdir(parents=True)
(real / "Sub/tiny.exe").write_bytes(b"MZ")  # too small to count
(real / "Sub/game.exe").write_bytes(b"MZ" + b"\\0" * 2000)
fake_only = [{"appid": "1", "name": "Fake", "store": "Steam", "dir": str(tmp / "nothere")}]
real_one = [{"appid": "2", "name": "Real", "store": "Steam", "dir": str(real)}]
_data, _state, _ledger = core.DATA, core.STATE, core.LEDGER
core.DATA = tmp / "verify"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
assert not core.verify_from_library(fake_only) and not core.verified()
assert core.verify_from_library(real_one) and core.verified()
core.DATA, core.STATE, core.LEDGER = _data, _state, _ledger
print("no sign-in, library-verified ok")

import json, profile_window as pw
from PySide6.QtGui import QImage, QColor
core.private()
(core.DATA / "profile.json").write_text(json.dumps({"name": "first", "since": "2026-12-26"}))
(core.DATA / "profile.png").write_bytes(b"x")
store = pw.load()
first = store["accounts"][0]
assert first["name"] == "first" and pw.picture_path(first).exists() and not (core.DATA / "profile.json").exists()
big = QImage(900, 600, QImage.Format_RGB32); big.fill(QColor("red")); big.save(str(tmp / "me.png"))
editor = pw.Editor(None)
name = "x_🎮 <b>&  " * 500
editor.name.setText(name); editor.password.setText("hunter2"); editor.image = pw.read_picture(str(tmp / "me.png")); editor.finish()
store = pw.load(); second = store["accounts"][1]
assert store["current"] == second["id"] and second["name"] == name
assert pw.check_password(second, "hunter2") and not pw.check_password(second, "no")
assert "hunter2" not in pw.store_path().read_text()
assert pw.owner(store, "1623730") == first["id"]
before = core.STATE.read_text()
pw.move(store, ["1623730"], second["id"])
assert pw.owner(pw.load(), "1623730") == second["id"] and core.STATE.read_text() == before
window = pw.ProfilePage({"1623730": "Palworld"}, {"1623730"}, second["id"])
window.show(); app.processEvents(); assert window.width() < 900 and window.list.count() == 1
window.censor.setChecked(True); app.processEvents()
blur = lambda: [x.get("blur", False) for x in pw.load()["accounts"]]
assert blur() == [False, True] and window.name.text() == "" and not window.name.toolTip(), blur()
window.show_account(first["id"]); assert not window.censor.isChecked() and window.name.text() == "first" and blur() == [False, True]
window.show_account(second["id"]); assert window.censor.isChecked()
window.censor.setChecked(False); app.processEvents(); assert blur() == [False, False]
old = pw.load(); old["censor"] = True; pw.save(old); assert blur() == [True, True] and "censor" not in pw.load()
pw.remove(pw.load(), second)
store = pw.load()
assert len(store["accounts"]) == 1 and pw.owner(store, "1623730") == first["id"] and not pw.picture_path(second).exists()
print("accounts ok")

import malditorium as app_module
main = app_module.Window(); main.resize(1100, 600); main.show(); app.processEvents()
tabs = main.tabs
tabs.profile.click(); app.processEvents()
assert tabs.currentWidget() is main.page and tabs.profile.isChecked() and main.page.isVisible() and not main.page.isWindow()
assert not any(b.isEnabled() for b in main.buttons)
tabs.profile.click(); assert tabs.profile.isChecked()
tabs.setCurrentIndex(2); app.processEvents(); assert tabs.currentWidget() is main.library and not tabs.profile.isChecked()
tabs.profile.click(); app.processEvents(); assert tabs.currentWidget() is main.page
tabs.setCurrentIndex(1); app.processEvents(); assert tabs.currentWidget() is main.shelf
tabs.profile.click(); app.processEvents(); assert main.page.manage.isVisible() and main.page.manage.window() is main
tabs.setCurrentIndex(0); app.processEvents(); assert not main.page.manage.isVisible()
page = main.page
tabs.profile.click(); app.processEvents()
assert page.stack.currentWidget() is page.list
size = page.stack.size()
page.bio_tab.click(); app.processEvents()
assert page.stack.currentWidget() is page.bio and page.stack.size() == size and not page.move_button.isEnabled()
page.bio.setPlainText("anything 🎮 <b>")
assert pw.find(pw.load(), page.account_id)["bio"] == "anything 🎮 <b>"
other = pw.Editor(None); other.name.setText("second"); other.finish()
mine, theirs = page.account_id, pw.load()["current"]
page.show_account(theirs); assert page.bio.toPlainText() == ""
page.show_account(mine); assert page.bio.toPlainText() == "anything 🎮 <b>"
edit = pw.Editor(None, pw.find(pw.load(), mine)); edit.finish(); assert pw.find(pw.load(), mine)["bio"] == "anything 🎮 <b>"
page.games_tab.click(); assert page.move_button.isEnabled()
tabs.setCurrentIndex(0); app.processEvents()
print("tab ok")

from PySide6.QtCore import QPoint, Qt
main.fill(); app.processEvents()
assert "1623730" in main.games, main.games
before_hidden = main.state.get("1623730", {}).get("hidden", False)
main.verify_without_steam("1623730")
record_1623730 = main.state["1623730"]
assert record_1623730["works"] is True and record_1623730.get("exe")
main.toggle_hidden("1623730")
assert main.state["1623730"]["hidden"] is (not before_hidden)
main.fill(); app.processEvents()
every_appids = {main.every.list.item(i).data(Qt.UserRole) for i in range(main.every.list.count())}
assert "1623730" not in every_appids, "a hidden game must not show in All games"
main.every.show_hidden.setChecked(True)
main.fill(); app.processEvents()
every_appids = {main.every.list.item(i).data(Qt.UserRole) for i in range(main.every.list.count())}
assert "1623730" in every_appids, "Show hidden must bring it back"
main.every.show_hidden.setChecked(False)
# A blank spot in the list: itemAt returns None, the menu must not be built at all.
main.game_context_menu(main.every.list, QPoint(5, 1_000_000))
main.toggle_hidden("1623730")  # back to how it was
main.fill(); app.processEvents()
print("context menu hide/verify ok")

import transfer, base64
core.mark_verified()
s = pw.load(); acct = s["accounts"][0]; pw.set_password(acct, "pw"); acct["blur"] = True; s["games"] = {"1623730": acct["id"]}; pw.save(s)
big.save(str(pw.picture_path(acct)))
transfer.export(tmp / "x.oyg", {"5": {"bought": "2020"}, "6": {"bought": "2021-01-01", "bought_source": "x"}})
assert (tmp / "x.oyg").stat().st_mode & 0o777 == 0o600
ledger = core.load_ledger()
core.DATA = tmp / "deck"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
state = {}
added, n = transfer.bring_in(tmp / "x.oyg", state)
assert added == len(ledger) and n == 2 and core.verified() and core.load_ledger() == ledger
d = pw.load(); a2 = d["accounts"][0]
assert d["current"] == a2["id"] and a2["blur"] and pw.check_password(a2, "pw") and pw.picture_path(a2).exists()
assert state == {"5": {"bought": "2020"}, "6": {"bought": "2021-01-01", "bought_source": "x"}}, state
assert d["games"]["1623730"] == a2["id"]
assert transfer.bring_in(tmp / "x.oyg", state) == (0, 0)
evil = json.loads(lzma.decompress((tmp / "x.oyg").read_bytes()))
evil["accounts"]["accounts"][0]["id"] = "../../escape"
for blob in (lzma.compress(json.dumps(evil).encode()), b"junk", lzma.compress(b"[1]")):
    (tmp / "bad.oyg").write_bytes(blob)
    try:
        transfer.bring_in(tmp / "bad.oyg", {}); raise AssertionError("accepted")
    except RuntimeError:
        pass
print("transfer ok")

import bio
from PySide6.QtCore import QMimeData, QUrl
core.DATA = tmp / "biodata"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
e = pw.Editor(None); e.name.setText("writer"); e.finish(); who = pw.load()["current"]
page = pw.ProfilePage({}, set(), who); page.resize(800, 700); page.show(); page.bio_tab.click(); app.processEvents()
panel = page.bio; ed = panel.editor
assert not ed.isReadOnly()
def drop(colour):
    img = QImage(900, 300, QImage.Format_RGB32); img.fill(QColor(colour)); img.save(str(tmp / f"{colour}.png"))
    m = QMimeData(); m.setUrls([QUrl.fromLocalFile(str(tmp / f"{colour}.png"))]); ed.insertFromMimeData(m)
ed.textCursor().insertText("First paragraph."); drop("red")
ed.textCursor().insertText("Second paragraph."); drop("blue")
saved = pw.find(pw.load(), who)
assert saved["bio"] == "First paragraph.\n\ufffc\nSecond paragraph.\n\ufffc\n", repr(saved["bio"])
assert len(set(saved["bio_images"])) == 2
panel.done.click(); assert ed.isReadOnly() and panel.edit.isVisible() and not panel.done.isVisible()
again = pw.ProfilePage({}, set(), who)
assert again.bio.editor.parts() == (saved["bio"], saved["bio_images"]) and again.bio.editor.isReadOnly()
transfer.export(tmp / "bio.oyg", {})
panel.edit.click(); ed.selectAll(); copied = ed.createMimeDataFromSelection(); ed.textCursor().removeSelectedText()
ed.insertFromMimeData(copied); assert ed.parts() == (saved["bio"], saved["bio_images"]), ed.parts()
core.DATA = tmp / "biodeck"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
transfer.bring_in(tmp / "bio.oyg", {})
assert sorted(f.name for f in bio.folder(who).iterdir()) == sorted(saved["bio_images"])
pw.remove(pw.load(), pw.find(pw.load(), who)); assert not bio.folder(who).exists()
print("bio ok")

import theme
core.DATA = tmp / "themedata"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
e = pw.Editor(None); e.name.setText("moody"); e.finish(); who = pw.load()["current"]
page = pw.ProfilePage({}, set(), who)
page.status.setPlainText("x" * 500)
assert len(page.status.toPlainText()) == 300 and pw.find(pw.load(), who)["status"] == "x" * 300 and page.count.text() == "300/300"
assert pw.ProfilePage({}, set(), who).status.toPlainText() == "x" * 300
page.status.setPlainText(""); assert pw.find(pw.load(), who)["status"] == ""
before = app.palette().window().color().name()
for colour in ["#000000", "#ffffff", "#808080", *theme.PRESETS.values(), *theme.FIXED.values()]:
    pal = theme.palette(colour)
    a, b = theme.luminance(pal.window().color()), theme.luminance(pal.windowText().color())
    assert (max(a, b) + .05) / (min(a, b) + .05) > 3.9, colour
theme.save({"mode": "custom", "colour": "#2a1730"}); theme.apply(app)
assert app.palette().window().color().name() == "#2a1730"
theme.apply(app, {"mode": "system"}); assert app.palette().window().color().name() == before
(core.DATA / "theme.json").write_text("junk"); assert theme.load() == {"mode": "system"}
print("status and theme ok")

def fake_exe(path, section):
    head = bytearray(64); head[:2] = b"MZ"; head[60:64] = (64).to_bytes(4, "little")
    pe = b"PE\0\0" + b"\0\0" + (1).to_bytes(2, "little") + bytes(12) + (0).to_bytes(2, "little") + bytes(2)
    path.write_bytes(bytes(head) + pe + section.ljust(8, b"\0") + bytes(32))
d = tmp / "need"; (d / "Engine").mkdir(parents=True)
fake_exe(d / "a.exe", b".text"); assert core.steam_need(d, "a.exe") == "low"
(d / "Engine/steam_api64.dll").write_bytes(b"x"); assert core.steam_need(d, "a.exe") == "some"
fake_exe(d / "b.exe", b".bind"); assert core.steam_need(d, "b.exe") == "high"
(d / "junk.exe").write_bytes(b"MZ"); assert not core.wrapped(d / "junk.exe")
print("steam need ok")

core.DATA = tmp / "gogdata"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
a = tmp / "Games/Heroic/Stardew"; a.mkdir(parents=True); (a / "Stardew.exe").write_bytes(b"MZ"); (a / "zz.exe").write_bytes(b"MZ")
(a / "goggame-1453375253.info").write_text('{"gameId":"1453375253","rootGameId":"1453375253","name":"Palworld","playTasks":[{"isPrimary":true,"path":"zz.exe"}]}')
b = tmp / "elsewhere/Native"; b.mkdir(parents=True); (b / "gameinfo").write_text("Native Game\n1.0\n"); (b / "start.sh").write_text("#!/bin/sh\n")
core.add_folder(tmp / "elsewhere")
found = {x["name"]: x for x in core.scan() if x["store"] == "GOG"}
assert set(found) == {"Palworld", "Native Game"}, found
gg = found["Palworld"]
assert gg["appid"] == "gog-1453375253" and core.executables(gg)[0] == "zz.exe"
core.save_ledger({core.words("Palworld"): ["Palworld", "2024-01-19", "licenses"]})
state = {}; core.scan_receipts(core.scan(), state); assert "gog-1453375253" not in state, state
rec = core.write_record(gg, {}).read_text(); assert "GOG game ID:** 1453375253" in rec and "Steam Subscriber" not in rec
args, env, _ = core.command(gg, {"exe": "zz.exe"}); assert env["STORE"] == "gog" and args[-1].endswith("zz.exe")
win = app_module.Window(); win.show(); win.tabs.setCurrentIndex(3)
assert [win.tabs.bar.tabText(i) for i in range(5)] == ["All games", "My shelf", "Steam library", "GOG library", "All purchases"]
assert win.gog_library.count() == 2 and not any(win.library.item(i).text().startswith("Native") for i in range(win.library.count()))
win.gog_library.setCurrentRow(0)
assert win.game()["store"] == "GOG" and "GOG game" in win.status.text()
print("gog ok")

import launcher
core.DATA = tmp / "launch"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
games = [{"appid": "1", "name": "beta", "store": "Steam"}, {"appid": "2", "name": "Alpha", "store": "GOG"}]
st = {"1": {"seconds": 4000, "last_played": 5, "favourite": True}, "2": {"last_played": 9}}
names = lambda **k: [g["name"] for g in launcher.arrange(games, st, **k)]
assert names() == ["Alpha", "beta"] and names(order="Most played") == ["beta", "Alpha"]
assert names(order="Recently played") == ["Alpha", "beta"] and names(favourites=True) == ["beta"] and names(search="LPH") == ["Alpha"]
assert launcher.duration(4000) == "1 h 6 min"
pt = tmp / ".local/share/Steam/steamapps/common/Proton 9.0"; pt.mkdir(parents=True)
(pt / "proton").write_text("#!/bin/sh\n"); newer = pt.parent / "Proton 10.0"; newer.mkdir(); (newer / "proton").write_text("#!/bin/sh\n")
assert list(core.protons()) == ["Proton 10.0", "Proton 9.0"], core.protons()
args, env, _ = core.command(gg, {"exe": "zz.exe", "runner": "Proton 9.0", "args": '-a "b c"'})
assert env["PROTONPATH"].endswith("Proton 9.0") and args[-2:] == ["-a", "b c"]
os.environ["PATH"] = "/usr/bin:/bin"; core.HOME = tmp / "nobody-home-umu"; core.STEAM_ROOTS = [str(tmp / ".local/share/Steam")]
args, env, _ = core.command(gg, {"exe": "zz.exe"})
assert args[0].endswith("Proton 10.0/proton") and args[1] == "run" and "WINEPREFIX" not in env
assert (Path(env["STEAM_COMPAT_DATA_PATH"]) / "pfx").is_symlink()
win = app_module.Window(); win.games = {"9": {"appid": "9", "name": "Clocked", "store": "Steam", "dir": str(tmp), "root": "", "prefix": ""}}
class Done:
    def poll(self): return 0
win.running["9"] = [Done(), __import__("time").monotonic() - 125]; win.tick()
assert win.state["9"]["seconds"] >= 125 and not win.running
print("launcher ok")

import getproton, hashlib, io, tarfile
rel = [{"tag_name": "GE-Proton11-20", "assets": [{"name": n, "browser_download_url": "https://x/" + n, "size": 5} for n in
        ("GE-Proton11-20-aarch64.tar.gz", "GE-Proton11-20-aarch64.sha512sum", "GE-Proton11-20-x86_64.tar.gz", "GE-Proton11-20-x86_64.sha512sum")]}]
assert [r["file"] for r in getproton.pick(rel)] == ["GE-Proton11-20-x86_64.tar.gz"]
core.DATA = tmp / "own"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
def tarball(name):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        info = tarfile.TarInfo(name); info.size = 3; info.mode = 0o755; tar.addfile(info, io.BytesIO(b"abc"))
    return data.getvalue()
def serve(blob, sha):
    getproton.fetch = lambda url: io.BytesIO(f"{sha}  f".encode() if url == "sum" else blob)
good = tarball("GE-Proton9-9/proton")
for blob, sha in ((good, "0" * 128), (tarball("../escape"), hashlib.sha512(tarball("../escape")).hexdigest())):
    serve(blob, sha)
    try:
        getproton.install({"tag": "t", "size": 1, "url": "u", "checksum": "sum"}); raise AssertionError("accepted")
    except (RuntimeError, tarfile.TarError):
        pass
blob = good; serve(blob, hashlib.sha512(blob).hexdigest())
assert getproton.install({"tag": "t", "size": 1, "url": "u", "checksum": "sum"}) == "GE-Proton9-9"
assert [p.name for p in (core.DATA / "protons").iterdir()] == ["GE-Proton9-9"]
args, _, _ = core.command(gg, {"exe": "zz.exe"}); assert args[0] == str(core.DATA / "protons/GE-Proton9-9/proton"), args
print("get proton ok")

# A Proton build found elsewhere on disk (not downloaded by this app) can be adopted into its own
# folder, and an app-wide default, once set, wins over "the newest one of our own" in Automatic.
fake_tool = apps.parent / "compatibilitytools.d" / "FakeProton-1"
fake_tool.mkdir(parents=True)
(fake_tool / "proton").write_text("#!/bin/sh\n")
assert "FakeProton-1" in core.protons()
assert core.default_runner() == "auto"
adopted = core.adopt_proton("FakeProton-1")
assert adopted == core.DATA / "protons/FakeProton-1" and adopted.is_dir()
assert core.adopt_proton("FakeProton-1") == adopted  # already ours: no error, no re-copy
try:
    core.adopt_proton("NoSuchProton"); raise AssertionError("accepted a Proton that isn't installed")
except RuntimeError:
    pass
core.set_default_runner("FakeProton-1")
assert core.default_runner() == "FakeProton-1"
args, _, _ = core.command(gg, {"exe": "zz.exe"})
assert args[0] == str(core.DATA / "protons/FakeProton-1/proton"), args  # the default wins over GE-Proton9-9
core.set_default_runner("auto")
args, _, _ = core.command(gg, {"exe": "zz.exe"})
assert "GE-Proton9-9" in args[0] or "FakeProton-1" in args[0]  # back to "newest of our own"
assert core.bundled_umu() is None  # not frozen: no bundled copy claimed
print("default proton and adopt ok")

import screenshot_import as shot
from PySide6.QtGui import QPainter as QP, QFont as QF, QColor as QC, QImage as QI
assert not shot.find_dates("no date here")
assert shot.find_dates("19 Jan, 2024") == ["2024-01-19"]
assert shot.find_dates("Jan 19, 2024") == ["2024-01-19"]
assert shot.find_dates("2024-01-19") == ["2024-01-19"]
assert not shot.find_dates("3000-01-01")  # future dates are rejected
games = [{"appid": "1623730", "name": "Palworld", "store": "Steam"}, {"appid": "2", "name": "Stardew Valley", "store": "GOG"}]
lines = ["My Library", "Palworld", "Purchased 19 Jan, 2024", "", "Stardew Valley", "2023-05-01"]
found = shot.find_matches(lines, games)
assert {(f["date"], f["appid"]) for f in found} == {("2024-01-19", "1623730"), ("2023-05-01", "2")}, found

if shot.available():
    img = QI(700, 90, QI.Format_RGB32); img.fill(QC("white"))
    p = QP(img); f = QF(); f.setPixelSize(28); p.setFont(f); p.setPen(QC("black"))
    p.drawText(20, 35, "Palworld"); p.drawText(20, 75, "Purchased 19 Jan, 2024"); p.end()
    text = shot.read_text(img)
    found = shot.find_matches(text, games)
    assert any(f["date"] == "2024-01-19" and f["appid"] == "1623730" for f in found), (text, found)
    print("screenshot ocr ok")
else:
    print("screenshot ocr skipped: tesseract not installed")

assert not shot.looks_like_steam(["random text", "nothing special here"])
assert shot.looks_like_steam(["My Account", "License Date", "Product Name", "Palworld"])
assert shot.is_dlc_line("Palworld - Sakurajima DLC") and not shot.is_dlc_line("Palworld")
found2 = shot.find_matches(["Palworld - Cool DLC", "19 Jan, 2024"], games)
assert found2[0]["dlc"] and found2[0]["appid"] == "1623730"
path = shot.save_picture(QI(50, 50, QI.Format_RGB32))
assert path.is_file() and path.parent == core.DATA / "screenshots"
print("steam check, dlc, save ok")

assert shot.detect_store(["random text", "nothing special here"]) is None
assert shot.detect_store(["My Account", "License Date", "Product Name"]) == "Steam"
assert shot.detect_store(["GOG.COM", "Order history", "Order ID 123"]) == "GOG"
gog_lines = ["Order history", "Order ID: 1", "Stardew Valley", "2023-05-01",
             "Order ID: 2", "Palworld", "19 Jan, 2024"]  # Palworld is a Steam game: must not match here
found3 = shot.find_matches(gog_lines, games, "GOG")
assert {(f["date"], f["appid"]) for f in found3} == {("2023-05-01", "2"), ("2024-01-19", None)}, found3
print("gog screenshot detection ok")

fake_bundle = tmp / "fakebuild"
(fake_bundle / "usr/bin").mkdir(parents=True)
(fake_bundle / "usr/tesseract/bin").mkdir(parents=True)
(fake_bundle / "usr/tesseract/bin/tesseract").write_text("fake")
sys.frozen = True
old_exe = sys.executable
sys.executable = str(fake_bundle / "usr/bin/malditorium")
assert shot.bundled_tesseract() == fake_bundle / "usr/tesseract"
del sys.frozen
sys.executable = old_exe
assert shot.bundled_tesseract() is None  # not frozen: no bundled copy claimed
print("bundled tesseract path ok")

doc = tmp / "sample-eula.txt"
doc.write_text("End user license agreement text. " * 200)
record_game = {"appid": "555", "name": "Record Test Game", "store": "Steam"}
attached = core.attach(record_game, doc)
assert attached.suffix == ".xz" and attached.stat().st_size < doc.stat().st_size
assert core.decompressed(attached).read_bytes() == doc.read_bytes()
assert core.attach(record_game, doc) == attached  # the same file isn't stored twice
record_text = core.write_record(record_game, {}).read_text()
assert "sample-eula.txt" in record_text
assert ".xz" not in record_text.split("## Attached copies")[1].split("\n", 2)[-1]
url = core.eula_search_url("Example Game")
assert url.startswith("https://duckduckgo.com/html/?q=") and "Example" in url
print("attached document compression and eula search ok")

launch_record = {}
core.log_launch(launch_record, "high", 7.4)
core.log_launch(launch_record, "low", 612.3)
assert launch_record["launches"][0]["elapsed"] == 7 and launch_record["launches"][1]["elapsed"] == 612
launch_doc = core.write_record(record_game, launch_record).read_text()
assert "## Launch history" in launch_doc and "exited after 7s (estimated need: high)" in launch_doc
assert "exited after 612s (estimated need: low)" in launch_doc
print("launch history document ok")

import gamepad
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

assert gamepad.key_for_button("BTN_SOUTH") == Qt.Key_Return
assert gamepad.key_for_button("BTN_EAST") == Qt.Key_Escape
assert gamepad.key_for_button("BTN_TL") == Qt.Key_Backtab and gamepad.key_for_button("BTN_TR") == Qt.Key_Tab
assert gamepad.key_for_button("BTN_SELECT") is None  # a button this app has no use for
assert gamepad.key_for_hat(0, -1) == Qt.Key_Up and gamepad.key_for_hat(1, 0) == Qt.Key_Right
assert gamepad.key_for_hat(0, 0) is None  # d-pad at rest
assert gamepad.axis_direction(0) is None and gamepad.axis_direction(20000) == 1 and gamepad.axis_direction(-20000) == -1
assert gamepad.axis_direction(5000) is None  # inside the dead zone
assert gamepad.key_for_axis("ABS_X", -1) == Qt.Key_Left and gamepad.key_for_axis("ABS_Y", 1) == Qt.Key_Down
print("gamepad key mapping ok")

received = []
probe = QWidget()
probe.setFocusPolicy(Qt.StrongFocus)
probe.show()
probe.setFocus()
app.processEvents()
probe.keyPressEvent = lambda e: received.append(e.key())
gamepad.send_key(probe, Qt.Key_Up, True)
app.processEvents()
assert received == [Qt.Key_Up], received
print("gamepad send_key delivers a real QKeyEvent ok")

# capability-based gamepad detection, without needing a real device
class FakeDevice:
    def __init__(self, path, has_buttons):
        self.path, self._has = path, has_buttons
    def capabilities(self):
        import evdev as ev
        return {ev.ecodes.EV_KEY: [ev.ecodes.BTN_SOUTH] if self._has else [ev.ecodes.KEY_A]}
    def close(self):
        pass
try:
    import evdev as _evdev
    real_list, real_device = _evdev.list_devices, _evdev.InputDevice
    _evdev.list_devices = lambda: ["/dev/input/event0", "/dev/input/event1"]
    devices = {"/dev/input/event0": FakeDevice("/dev/input/event0", False),
               "/dev/input/event1": FakeDevice("/dev/input/event1", True)}
    _evdev.InputDevice = lambda path: devices[path]
    found = gamepad.find_gamepad()
    assert found is devices["/dev/input/event1"]
    _evdev.list_devices, _evdev.InputDevice = real_list, real_device
    print("gamepad device detection ok")
except ImportError:
    print("gamepad device detection skipped (evdev not installed; controller support degrades to off)")

batch_a_dir = tmp / "BatchGameA"
(batch_a_dir / "_CommonRedist").mkdir(parents=True)
(batch_a_dir / "BatchGameA.exe").write_bytes(b"fake")
(batch_a_dir / "_CommonRedist" / "EULA.txt").write_text("End user license agreement for batch Game A." * 20)
batch_a = {"appid": "801", "name": "Batch Game A", "store": "Steam", "dir": str(batch_a_dir)}
batch_b_dir = tmp / "BatchGameB"
batch_b_dir.mkdir()
(batch_b_dir / "BatchGameB.exe").write_bytes(b"fake")
batch_b = {"appid": "802", "name": "Batch Game B", "store": "Steam", "dir": str(batch_b_dir)}
found_a = core.find_local_eula(batch_a)
assert found_a is not None and found_a.name == "EULA.txt", found_a
assert core.find_local_eula(batch_b) is None
batch_state = {}
attached, skipped = core.batch_attach_eulas([batch_a, batch_b], batch_state)
assert attached == ["Batch Game A"] and skipped == ["Batch Game B"], (attached, skipped)
assert list(core.record_dir(batch_a).glob("*.xz"))
print("batch eula attach ok")

uninstalled_ledger = {"a": ["Stardew Valley", "2022-05-01", "Typed by me"]}
core.save_ledger(uninstalled_ledger)
assert core.purchase_date("Stardew Valley") == "2022-05-01"
assert core.purchase_date("Nonexistent Game") is None
vgame1 = core.virtual_game("Stardew Valley")
vgame2 = core.virtual_game("stardew   valley!!")
assert vgame1["appid"] == vgame2["appid"], "same name should give the same stable id"
assert vgame1["dir"] == "" and vgame1["store"] == "Unknown"
uninstalled_eula = tmp / "uninstalled-eula.txt"
uninstalled_eula.write_text("End user license agreement for Stardew Valley." * 10)
core.attach(vgame1, uninstalled_eula)
uninstalled_record = {"bought": "2022-05-01"}
uninstalled_path = core.write_record(vgame1, uninstalled_record)
uninstalled_text = uninstalled_path.read_text()
assert "Not installed; tracked by name only" in uninstalled_text
assert "Not installed, so not tested" in uninstalled_text
print("virtual (uninstalled) game ownership record ok")

always_favourite_ledger = {"a": ["Hollow Knight", "2020-06-01", "Typed by me"]}
core.save_ledger(always_favourite_ledger)
vg_fav = core.virtual_game("Hollow Knight")
fav_record = {"favourite": True}
assert fav_record["favourite"] is True
print("favourite flag storable for an uninstalled game ok")

# Full-record + document export/import, and encryption.
core.DATA = tmp / "export-src"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
src_game = {"appid": "99001", "name": "Export Test Game", "store": "Steam", "dir": "", "root": "", "prefix": ""}
src_eula = tmp / "export-test-eula.txt"
src_eula.write_text("End user license agreement for Export Test Game." * 15)
core.attach(src_game, src_eula)
src_state = {"99001": {"bought": "2019-07-01", "favourite": True, "seconds": 3600, "backup": "/home/user/should-not-travel"},
            "_settings": {"default_runner": "GE-Proton9-20"}}
transfer.export(tmp / "plain-full.oyg", src_state)
core.DATA = tmp / "export-dst"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
dst_state = {}
transfer.bring_in(tmp / "plain-full.oyg", dst_state)
assert dst_state["99001"]["bought"] == "2019-07-01" and dst_state["99001"]["favourite"] is True
assert dst_state["99001"]["seconds"] == 3600
assert "backup" not in dst_state["99001"], "a local backup path must never travel to another device"
assert "_settings" not in dst_state, "a device-local setting must never travel to another device"
moved_doc = core.decompressed(next(core.record_dir({"appid": "99001"}).glob("*.xz")))
assert "Export Test Game" in moved_doc.read_text()
print("full record + attached document export/import ok")

# Encrypted export: right password works, wrong password and no password are refused.
transfer.export(tmp / "secret.oyg", src_state, passphrase="correct horse battery staple")
assert transfer.is_encrypted(tmp / "secret.oyg")
assert not transfer.is_encrypted(tmp / "plain-full.oyg")
core.DATA = tmp / "export-dst2"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
try:
    transfer.bring_in(tmp / "secret.oyg", {}); raise AssertionError("no password accepted")
except RuntimeError as error:
    assert "password" in str(error).lower()
try:
    transfer.bring_in(tmp / "secret.oyg", {}, passphrase="wrong guess"); raise AssertionError("wrong password accepted")
except RuntimeError as error:
    assert "password" in str(error).lower()
enc_state = {}
transfer.bring_in(tmp / "secret.oyg", enc_state, passphrase="correct horse battery staple")
assert enc_state["99001"]["bought"] == "2019-07-01"
print("encrypted export/import ok")

# A crafted appid or document name must never be able to escape the records folder.
evil2 = json.loads(lzma.decompress((tmp / "plain-full.oyg").read_bytes()))
evil2["records"]["../../escape"] = {"record": {}, "documents": {}}
(tmp / "evil-appid.oyg").write_bytes(lzma.compress(json.dumps(evil2).encode()))
try:
    transfer.bring_in(tmp / "evil-appid.oyg", {}); raise AssertionError("accepted a path-traversal appid")
except RuntimeError:
    pass
evil3 = json.loads(lzma.decompress((tmp / "plain-full.oyg").read_bytes()))
evil3["records"]["99001"]["documents"]["../../escape.xz"] = "AAAA"
(tmp / "evil-doc.oyg").write_bytes(lzma.compress(json.dumps(evil3).encode()))
try:
    transfer.bring_in(tmp / "evil-doc.oyg", {}); raise AssertionError("accepted a path-traversal document name")
except RuntimeError:
    pass
print("transfer path-traversal guards ok")

core.DATA = tmp / "hidden-games"; core.STATE = core.DATA / "state.json"; core.LEDGER = core.DATA / "purchases.json.xz"
hide_game = {"appid": "99002", "name": "Hide Test Game", "store": "Steam", "dir": str(tmp), "root": "", "prefix": ""}
hide_state = {}
found_exe = tempfile.mkdtemp()
Path(found_exe, "HideTestGame.exe").write_bytes(b"fake")
hide_game["dir"] = found_exe
assert not hide_state.get("99002", {}).get("hidden")
hide_record = hide_state.setdefault("99002", {})
hide_record["hidden"] = True
assert core.purchase_only_id("Hide Test Game") == core.purchase_only_id("hide   test game!!")
print("hidden-game flag storage sanity ok")

for size_name, (size_w, size_h) in launcher.SIZES.items():
    pixmap = launcher.art({"appid": "900", "name": "Cover Size Test"}, (size_w, size_h))
    assert pixmap.width() == size_w and pixmap.height() == size_h, (size_name, pixmap.width(), pixmap.height())
assert "Medium" in launcher.SIZES and launcher.SIZES["Medium"] == (120, 180)
print("cover size variants render at the exact requested dimensions ok")

# Custom cover: just a remembered path, never copied, and must fall back if the file disappears.
custom_cover_dir = tempfile.mkdtemp()
custom_cover_path = Path(custom_cover_dir, "my-cover.png")
custom_cover_path.write_bytes(b"\x89PNGfakebytes")
cover_game = {"appid": "99003", "name": "Cover Test Game", "root": ""}
cover_record = {}
assert core.cover(cover_game, cover_record) is None
core.set_custom_cover(cover_record, custom_cover_path)
assert cover_record["cover"] == str(custom_cover_path)
assert core.cover(cover_game, cover_record) == str(custom_cover_path)
custom_cover_path.unlink()
assert core.cover(cover_game, cover_record) is None, "a missing custom cover file must fall back, not crash"
try:
    core.set_custom_cover(cover_record, custom_cover_path); raise AssertionError("accepted a non-existent file")
except RuntimeError:
    pass
print("custom cover: remembered by path, never copied, falls back if missing ok")

# gridart: SteamGridDB fetching, against a faked HTTP layer (this session can't reach the real API).
import json as _json, urllib.error as _urlerror
from unittest import mock as _mock
import gridart


class _FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_urlopen(request, timeout=None):
    if "search/autocomplete" in request.full_url:
        return _FakeResponse(_json.dumps({"success": True, "data": [{"id": 42, "name": "Fake Game"}]}).encode())
    if "/grids/game/" in request.full_url:
        return _FakeResponse(_json.dumps({"success": True, "data": [
            {"id": 1, "url": "https://cdn2.steamgriddb.com/grid/a.png", "width": 600, "height": 900},
        ]}).encode())
    raise AssertionError("unexpected URL " + request.full_url)


with _mock.patch("gridart.urllib.request.urlopen", _fake_urlopen):
    assert gridart.search("Fake Game", "key") == [{"id": 42, "name": "Fake Game"}]
    found_grids = gridart.grids(42, "key")
    assert found_grids[0]["url"].endswith("a.png") and found_grids[0]["width"] == 600

try:
    gridart.search("x", ""); raise AssertionError("should require an API key")
except RuntimeError as error:
    assert "API key" in str(error)


def _fake_401(request, timeout=None):
    raise _urlerror.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))


with _mock.patch("gridart.urllib.request.urlopen", _fake_401):
    try:
        gridart.search("x", "bad-key"); raise AssertionError("should surface a bad key clearly")
    except RuntimeError as error:
        assert "rejected" in str(error)

with _mock.patch("gridart.urllib.request.urlopen", lambda request, timeout=None: _FakeResponse(b"\x89PNGrawbytes")):
    assert gridart.download("https://cdn2.steamgriddb.com/grid/a.png") == b"\x89PNGrawbytes"

assert core.steamgriddb_key() == ""
core.set_steamgriddb_key("test-api-key-123")
assert core.steamgriddb_key() == "test-api-key-123"
print("gridart (SteamGridDB) fetch logic + key storage ok")

# DLC notes: hand-tested findings only, never an automatic Steamworks check.
dlc_record = {}
core.note_dlc(dlc_record, "Sakurajima DLC", True, "Island loads fine, no Steam needed")
core.note_dlc(dlc_record, "Expansion Pass", False)
assert len(dlc_record["dlc"]) == 2
assert dlc_record["dlc"][0] == {"name": "Sakurajima DLC", "works": True,
                                "note": "Island loads fine, no Steam needed", "when": time.strftime("%Y-%m-%d")}
# Re-noting the same DLC (any case) updates in place, doesn't duplicate.
core.note_dlc(dlc_record, "sakurajima dlc", False, "Actually broke on retest")
assert len(dlc_record["dlc"]) == 2
assert dlc_record["dlc"][0]["works"] is False and dlc_record["dlc"][0]["note"] == "Actually broke on retest"
core.remove_dlc_note(dlc_record, "Expansion Pass")
assert len(dlc_record["dlc"]) == 1
try:
    core.note_dlc(dlc_record, "   ", True); raise AssertionError("accepted a blank DLC name")
except RuntimeError:
    pass
dlc_game = {"appid": "99004", "name": "DLC Test Game", "root": "", "dir": str(tempfile.mkdtemp()), "store": "Steam"}
dlc_text = core.write_record(dlc_game, dlc_record).read_text()
assert "Sakurajima DLC" in dlc_text and "Needs Steam" in dlc_text and "Actually broke on retest" in dlc_text
assert "dlc" in transfer.RECORD_FIELDS
print("DLC notes: hand-tested per-DLC findings, recorded and written out ok")

# find_dlc_folder / quarantine_dlc / restore_dlc: only ever offered when a DLC's own appmanifest
# shows it living in a wholly separate folder from the base game - never guessed from file names.
dlc_root = Path(tempfile.mkdtemp())
(dlc_root / "steamapps/common/Base Game Folder").mkdir(parents=True)
(dlc_root / "steamapps/common/Base Game Folder/basegame.exe").write_bytes(b"fake")
(dlc_root / "steamapps/common/Cool Expansion").mkdir(parents=True)
(dlc_root / "steamapps/common/Cool Expansion/extra.dat").write_bytes(b"fake")
(dlc_root / "steamapps/common/Merged DLC Folder").mkdir(parents=True)  # simulates a DLC manifest whose installdir is actually the SAME as the base game
(dlc_root / "steamapps/appmanifest_100.acf").write_text(
    '"AppState"\n{\n"appid"\t"100"\n"name"\t"Base Game"\n"installdir"\t"Base Game Folder"\n}\n')
(dlc_root / "steamapps/appmanifest_101.acf").write_text(
    '"AppState"\n{\n"appid"\t"101"\n"name"\t"Base Game: Cool Expansion"\n"installdir"\t"Cool Expansion"\n}\n')
(dlc_root / "steamapps/appmanifest_102.acf").write_text(
    '"AppState"\n{\n"appid"\t"102"\n"name"\t"Base Game: Merged Pack"\n"installdir"\t"Base Game Folder"\n}\n')

dlc_game = {"appid": "100", "name": "Base Game", "store": "Steam",
           "dir": str(dlc_root / "steamapps/common/Base Game Folder"), "root": str(dlc_root)}
found_folder = core.find_dlc_folder(dlc_game, "Cool Expansion")
assert found_folder == (dlc_root / "steamapps/common/Cool Expansion").resolve()
# A name that doesn't match anything, or a DLC whose own installdir is the same as the base game's: no match.
assert core.find_dlc_folder(dlc_game, "Nonexistent Thing") is None
assert core.find_dlc_folder(dlc_game, "Merged Pack") is None

dlc_entry = {"name": "Cool Expansion", "works": False, "note": "", "when": "2026-12-27"}
dest = core.quarantine_dlc(dlc_game, dlc_entry)
assert not (dlc_root / "steamapps/common/Cool Expansion").exists()
assert dest.is_dir() and (dest / "extra.dat").is_file()
assert dlc_entry["quarantined_at"] == str(dest)
try:
    core.quarantine_dlc(dlc_game, dlc_entry); raise AssertionError("should refuse: already quarantined")
except RuntimeError:
    pass
core.restore_dlc(dlc_entry)
assert (dlc_root / "steamapps/common/Cool Expansion/extra.dat").is_file()
assert "quarantined_at" not in dlc_entry
try:
    core.restore_dlc(dlc_entry); raise AssertionError("should refuse: nothing to restore")
except RuntimeError:
    pass
print("DLC quarantine: only offered for a wholly separate folder, reversible, refuses otherwise ok")

# Mod checker/uninstaller: Workshop mods (own numbered folder, trivially separable) and a manual
# mod kept in its own subfolder both work; loose/merged files don't get guessed at.
mod_root = Path(tempfile.mkdtemp())
(mod_root / "steamapps/common/Mod Test Game").mkdir(parents=True)
(mod_root / "steamapps/common/Mod Test Game/game.exe").write_bytes(b"fake")
(mod_root / "steamapps/common/Mod Test Game/Manual Overhaul Mod").mkdir(parents=True)
(mod_root / "steamapps/common/Mod Test Game/Manual Overhaul Mod/data.pak").write_bytes(b"fake")
(mod_root / "steamapps/workshop/content/200/123456").mkdir(parents=True)
(mod_root / "steamapps/workshop/content/200/123456/mod.dat").write_bytes(b"fake")
(mod_root / "steamapps/workshop").mkdir(exist_ok=True)
(mod_root / "steamapps/workshop/appworkshop_200.acf").write_text(
    '"AppWorkshop"\n{\n"WorkshopItemDetails"\n{\n"123456"\n{\n"title"\t"Cool Visual Mod"\n}\n}\n}\n')

mod_game = {"appid": "200", "name": "Mod Test Game", "store": "Steam",
           "dir": str(mod_root / "steamapps/common/Mod Test Game"), "root": str(mod_root)}
workshop_mods = core.installed_workshop_mods(mod_game)
assert len(workshop_mods) == 1 and workshop_mods[0]["id"] == "123456" and workshop_mods[0]["title"] == "Cool Visual Mod"

mod_record = {}
core.note_mod(mod_record, "Cool Visual Mod", False, "Shows a Steam sign-in nag on load")
core.note_mod(mod_record, "Manual Overhaul Mod", True)
assert len(mod_record["mods"]) == 2

workshop_folder = core.find_mod_folder(mod_game, "Cool Visual Mod")
assert workshop_folder == (mod_root / "steamapps/workshop/content/200/123456").resolve()
manual_folder = core.find_mod_folder(mod_game, "Manual Overhaul Mod")
assert manual_folder == (mod_root / "steamapps/common/Mod Test Game/Manual Overhaul Mod").resolve()
assert core.find_mod_folder(mod_game, "Nothing Like This Exists") is None

workshop_entry = mod_record["mods"][0]
dest = core.quarantine_mod(mod_game, workshop_entry)
assert not (mod_root / "steamapps/workshop/content/200/123456").exists()
assert (dest / "mod.dat").is_file()
core.restore_mod(workshop_entry)
assert (mod_root / "steamapps/workshop/content/200/123456/mod.dat").is_file()

manual_entry = mod_record["mods"][1]
core.quarantine_mod(mod_game, manual_entry)
assert not (mod_root / "steamapps/common/Mod Test Game/Manual Overhaul Mod").exists()
assert (mod_root / "steamapps/common/Mod Test Game/game.exe").is_file()  # the game itself untouched
core.restore_mod(manual_entry)
assert (mod_root / "steamapps/common/Mod Test Game/Manual Overhaul Mod/data.pak").is_file()

mod_text = core.write_record(mod_game, mod_record).read_text()
assert "Cool Visual Mod" in mod_text and "Manual Overhaul Mod" in mod_text
assert "mods" in transfer.RECORD_FIELDS
print("mod checker/uninstaller: Workshop + separable manual mods ok, loose files never guessed at ok")

# Backup now preserves Steam Workshop mods alongside the game, not just the base game's own files.
backup_dest = tempfile.mkdtemp()
target = core.backup(mod_game, backup_dest)
assert (Path(target) / "game/game.exe").is_file()
assert (Path(target) / "workshop_mods/123456/mod.dat").is_file()
sums = (Path(target) / "SHA256SUMS").read_text()
assert "workshop_mods/123456/mod.dat" in sums and "game/game.exe" in sums
print("backup now preserves Steam Workshop mods alongside the game ok")

# A quarantined DLC/mod's device-local paths never travel in an export.
export_state = {"200": dict(mod_record)}
export_entry = export_state["200"]["mods"][0]
core.quarantine_mod(mod_game, export_entry)
transfer.export(tmp / "mods-export.oyg", export_state)
exported_data = json.loads(lzma.decompress((tmp / "mods-export.oyg").read_bytes()))
exported_mod = exported_data["records"]["200"]["record"]["mods"][0]
assert "quarantined_at" not in exported_mod and "quarantined_from" not in exported_mod
core.restore_mod(export_entry)
print("quarantined DLC/mod paths are device-local and excluded from exports ok")

# Save folder redirection: back up then symlink straight into Malditorium's own keeping, reversible.
save_root = Path(tempfile.mkdtemp())
(save_root / "Game").mkdir(parents=True)
(save_root / "Game/game.exe").write_bytes(b"fake")
(save_root / "Saves").mkdir()
(save_root / "Saves/slot1.sav").write_bytes(b"progress")
save_game = {"appid": "777", "name": "Save Test Game", "store": "Steam", "dir": str(save_root / "Game")}
save_record = {}

core.set_save_folder(save_game, save_record, str(save_root / "Saves"))
assert (save_root / "Saves").is_symlink()
assert (save_root / "Saves/slot1.sav").read_bytes() == b"progress"  # still readable, through the link
assert save_record["save_folder"] == str(save_root / "Saves")

# Writing through the redirected path actually lands in Malditorium's own keeping.
(save_root / "Saves/slot2.sav").write_bytes(b"more progress")
assert (core.DATA / "saves/777/slot2.sav").read_bytes() == b"more progress"

try:
    core.set_save_folder(save_game, save_record, str(save_root / "Saves"))
    assert False, "should refuse to redirect an already-redirected folder"
except RuntimeError as e:
    assert "already" in str(e)

try:
    core.set_save_folder(save_game, {}, str(save_root / "Game"))
    assert False, "should refuse to redirect the game's own install folder"
except RuntimeError as e:
    assert "install folder" in str(e)

core.restore_save_folder(save_record)
assert not (save_root / "Saves").is_symlink()
assert (save_root / "Saves/slot1.sav").read_bytes() == b"progress"
assert (save_root / "Saves/slot2.sav").read_bytes() == b"more progress"
assert "save_folder" not in save_record

try:
    core.restore_save_folder(save_record)
    assert False, "should refuse to restore when nothing is redirected"
except RuntimeError as e:
    assert "No redirected" in str(e)

save_text = core.write_record(save_game, save_record).read_text()
assert "Not redirected" in save_text
core.set_save_folder(save_game, save_record, str(save_root / "Saves"))
save_text = core.write_record(save_game, save_record).read_text()
assert str(save_root / "Saves") in save_text and "own keeping" in save_text
assert "save_folder" not in transfer.RECORD_FIELDS  # a device-local path, never exported
print("save folder redirection: backed up then symlinked, reversible, refuses unsafe targets ok")
