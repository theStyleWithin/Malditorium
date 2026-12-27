"""Local, offline gamer accounts. Display only: nothing here changes how a game runs or who bought it."""
import hashlib, hmac, json, os, time, uuid
from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QImageReader, QPainter, QPixmap, QTextCursor
from PySide6.QtWidgets import (QApplication, QAbstractItemView, QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget)
import bio
import core

LIMIT = 2_000_000_000  # effectively no limit on length
STATUS_LIMIT = 300


def store_path():
    return core.DATA / "accounts.json"


def picture_path(account):
    return core.DATA / f"avatar-{account['id']}.png"


def load():
    try:
        store = json.loads(store_path().read_text(encoding="utf-8"))
        if store.pop("censor", False):  # the earlier build blurred everyone at once
            for account in store["accounts"]:
                account["blur"] = True
        return store
    except FileNotFoundError:
        pass
    store = {"accounts": [], "current": "", "games": {}}
    old = core.DATA / "profile.json"  # the single account of the earlier build
    if old.exists():
        account = json.loads(old.read_text(encoding="utf-8"))
        account["id"] = uuid.uuid4().hex
        store.update(accounts=[account], current=account["id"])
        if (core.DATA / "profile.png").exists():
            (core.DATA / "profile.png").replace(picture_path(account))
        save(store)
        old.unlink()
    return store


def save(store):
    core.private()
    tmp = store_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(store), encoding="utf-8")
    tmp.replace(store_path())


def find(store, account_id):
    return next((a for a in store["accounts"] if a["id"] == account_id), None)


def owner(store, appid):
    """The account a game is shown under. Games nobody has moved show under the first one."""
    wanted = store["games"].get(appid)
    return wanted if find(store, wanted) else (store["accounts"][0]["id"] if store["accounts"] else "")


def move(store, appids, account_id):
    for appid in appids:
        store["games"][appid] = account_id
    save(store)


def remove(store, account):
    store["accounts"] = [a for a in store["accounts"] if a["id"] != account["id"]]
    store["games"] = {k: v for k, v in store["games"].items() if v != account["id"]}
    if store["current"] == account["id"]:
        store["current"] = store["accounts"][0]["id"] if store["accounts"] else ""
    picture_path(account).unlink(missing_ok=True)
    bio.forget(account["id"])
    save(store)


def scramble(password, salt):
    return hashlib.scrypt(password.encode("utf-8", "surrogatepass"), salt=salt, n=2**14, r=8, p=1).hex()


def set_password(account, password):
    if password:
        salt = os.urandom(16)
        account["password"] = [salt.hex(), scramble(password, salt)]
    else:
        account.pop("password", None)


def check_password(account, password):
    if "password" not in account:
        return True
    salt, wanted = account["password"]
    return hmac.compare_digest(scramble(password, bytes.fromhex(salt)), wanted)


def unlock(parent, account, censored):
    if "password" not in account:
        return True
    who = "this account" if censored else account["name"][:40]
    password, ok = QInputDialog.getText(parent, "Locked", f"Password for {who}", QLineEdit.Password)
    if ok and not check_password(account, password):
        QMessageBox.warning(parent, "Malditorium", "Wrong password.")
        return False
    return ok


def read_picture(file):
    """Shrink to a small square. Re-saving it also drops camera and location data."""
    reader = QImageReader(file)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise RuntimeError("That file could not be read as a picture.")
    side = min(image.width(), image.height())
    square = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    return square.scaled(256, 256, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def blurred(pixmap, block):
    """Throw the detail away, so nothing readable is left in a screenshot."""
    small = pixmap.scaled(max(1, pixmap.width() // block), max(1, pixmap.height() // block),
                          Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small.scaled(pixmap.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def picture(account, size, censored=False):
    pixmap = QPixmap(str(picture_path(account))) if account else QPixmap()
    if pixmap.isNull():
        pixmap = QPixmap(256, 256)
        pixmap.fill(QColor("#3b4252"))
    pixmap = pixmap.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return blurred(pixmap, max(2, size // 4)) if censored else pixmap


def chip(account, colour, width=212):
    """Picture and name as one image, for buttons and lists."""
    censored = account.get("blur", False)
    font = QFont()
    font.setPixelSize(14)
    text = QFontMetrics(font).elidedText(account["name"], Qt.ElideRight, width - 42)
    words = QPixmap(width - 36, 28)
    words.fill(Qt.transparent)
    painter = QPainter(words)
    painter.setFont(font)
    painter.setPen(colour)
    painter.drawText(words.rect(), Qt.AlignVCenter | Qt.AlignLeft, text)
    painter.end()
    whole = QPixmap(width, 28)
    whole.fill(Qt.transparent)
    painter = QPainter(whole)
    painter.drawPixmap(0, 0, picture(account, 28, censored))
    painter.drawPixmap(36, 0, blurred(words, 9) if censored else words)
    painter.end()
    return whole


def choose_account(parent, store, title):
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    box, names = QVBoxLayout(dialog), QListWidget()
    names.setIconSize(QSize(212, 28))
    for account in store["accounts"]:
        item = QListWidgetItem(QIcon(chip(account, dialog.palette().text().color())), "")
        item.setData(Qt.UserRole, account["id"])
        names.addItem(item)
    names.itemDoubleClicked.connect(lambda *_: dialog.accept())
    done = QPushButton("Choose")
    done.clicked.connect(dialog.accept)
    box.addWidget(names)
    box.addWidget(done)
    if dialog.exec() and names.currentItem():
        return find(store, names.currentItem().data(Qt.UserRole))
    return None


class Editor(QDialog):
    def __init__(self, parent, account=None):
        super().__init__(parent)
        self.account, self.image, self.drop = dict(account or {}), None, False
        censored = self.account.get("blur", False)
        self.setWindowTitle("Edit profile" if account else "Create local account")
        self.setMinimumWidth(420)
        self.name, self.password = QLineEdit(), QLineEdit()
        self.name.setMaxLength(LIMIT)
        self.name.setText(self.account.get("name", ""))
        if censored:
            self.name.setEchoMode(QLineEdit.Password)
        self.password.setMaxLength(LIMIT)
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Leave empty to keep the current one" if "password" in self.account else "Optional")
        self.preview = QLabel()
        self.preview.setPixmap(picture(account, 96, censored))
        self.censored = censored
        pick = QPushButton("Choose picture…")
        pick.clicked.connect(self.pick)
        row = QHBoxLayout()
        row.addWidget(self.preview)
        row.addWidget(pick)
        row.addStretch()
        form = QFormLayout(self)
        form.addRow("Picture", row)
        form.addRow("Username", self.name)
        form.addRow("Password", self.password)
        if "password" in self.account:
            clear = QPushButton("Remove password")
            clear.clicked.connect(lambda: (setattr(self, "drop", True), clear.setText("Password will be removed")))
            form.addRow("", clear)
        done = QPushButton("Save")
        done.setDefault(True)
        done.clicked.connect(self.finish)
        form.addRow(done)

    def pick(self):
        file, _ = QFileDialog.getOpenFileName(self, "Profile picture", "", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if not file:
            return
        try:
            self.image = read_picture(file)
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        preview = QPixmap.fromImage(self.image).scaled(96, 96)
        self.preview.setPixmap(blurred(preview, 24) if self.censored else preview)

    def finish(self):
        if not self.name.text():
            QMessageBox.information(self, "Malditorium", "Type a username. Anything you like.")
            return
        store = load()
        self.account.update(name=self.name.text())
        self.account.setdefault("id", uuid.uuid4().hex)
        self.account.setdefault("since", time.strftime("%Y-%m-%d"))
        if self.drop:
            set_password(self.account, "")
        if self.password.text():
            set_password(self.account, self.password.text())
        others = [a["id"] for a in store["accounts"]]
        if self.account["id"] in others:
            store["accounts"][others.index(self.account["id"])] = self.account
        else:
            store["accounts"].append(self.account)
        store["current"] = self.account["id"]
        save(store)
        if self.image:
            self.image.save(str(picture_path(self.account)), "PNG")
        self.accept()


class ProfilePage(QWidget):
    """The Gamer profile tab. games: {appid: name}. works: appids that ran without Steam."""
    changed = Signal()  # the account or how it looks changed
    closed = Signal()   # there is no account to show

    def __init__(self, games=None, works=frozenset(), account_id=""):
        super().__init__()
        self.games, self.works, self.account_id = games or {}, set(works), account_id
        self.face, self.name, self.since, self.bio, self.stats = QLabel(), QLabel(), QLabel(), bio.BioPanel(self.save_bio), QLabel()
        self.name.setTextFormat(Qt.PlainText)
        head = QVBoxLayout()
        head.addWidget(self.name)
        head.addWidget(self.since)
        self.status = QPlainTextEdit()
        self.status.setPlaceholderText("How are you feeling today? What's on your mind?")
        self.status.setFixedSize(330, 58)
        self.status.setTabChangesFocus(True)
        self.status.textChanged.connect(self.save_status)
        self.count = QLabel()
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda *_: self.status.setPlainText(""))
        beside = QVBoxLayout()
        beside.addWidget(clear)
        beside.addWidget(self.count)
        beside.addStretch()
        line = QHBoxLayout()
        line.addWidget(self.status)
        line.addLayout(beside)
        line.addStretch()
        head.addLayout(line)
        head.addStretch()
        top = QHBoxLayout()
        top.addWidget(self.face)
        top.addLayout(head, 1)
        self.censor = QCheckBox("Blur this account's username and picture")
        self.censor.toggled.connect(self.set_censor)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addWidget(self.censor)
        box.addWidget(self.stats)
        self.list.setToolTip("For display only. ✓ means it ran without Steam.")
        self.stack = QStackedWidget()
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.bio)
        self.games_tab, self.bio_tab = QPushButton("My games"), QPushButton("Bio")
        for index, button in enumerate((self.games_tab, self.bio_tab)):
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setMinimumWidth(92)
            button.clicked.connect(lambda _=False, i=index: self.show_section(i))
        self.games_tab.setChecked(True)
        tabs = QHBoxLayout()
        tabs.addWidget(self.games_tab)
        tabs.addStretch(46)
        tabs.addWidget(self.bio_tab)
        tabs.addStretch(54)
        box.addLayout(tabs)
        box.addWidget(self.stack, 1)
        # The main window puts these in its right-hand panel.
        self.manage = QWidget()
        column = QVBoxLayout(self.manage)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(QLabel("Account management"))
        for text, action in (("Move to account…", self.move_games), ("New account", self.create),
                             ("Edit profile", self.edit), ("Delete account", self.delete)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, run=action: run())
            column.addWidget(button)
            if action == self.move_games:
                self.move_button = button
        if account_id:
            self.refresh()

    def open(self, games, works, account_id):
        self.games, self.works, self.account_id = games, set(works), account_id
        self.refresh()

    def refresh(self):
        store = load()
        account = find(store, self.account_id)
        hide = account.get("blur", False)
        # Each account keeps its own setting; show it without saving it again.
        self.censor.blockSignals(True)
        self.censor.setChecked(hide)
        self.censor.blockSignals(False)
        self.face.setPixmap(picture(account, 128, hide))
        font = QFont(self.font())
        font.setPixelSize(22)
        font.setBold(True)
        short = QFontMetrics(font).elidedText(account["name"], Qt.ElideRight, 280)
        if hide:
            words = QPixmap(280, 34)
            words.fill(Qt.transparent)
            painter = QPainter(words)
            painter.setFont(font)
            painter.setPen(self.palette().text().color())
            painter.drawText(words.rect(), Qt.AlignVCenter | Qt.AlignLeft, short)
            painter.end()
            self.name.setPixmap(blurred(words, 14))
        else:
            self.name.setFont(font)
            self.name.setText(short)
        self.since.setText(f"Local account, since {account.get('since', '')}")
        if self.status.toPlainText() != account.get("status", ""):
            self.status.blockSignals(True)
            self.status.setPlainText(account.get("status", ""))
            self.status.blockSignals(False)
        self.count.setText(f"{len(self.status.toPlainText())}/{STATUS_LIMIT}")
        self.bio.open(self.account_id, account.get("bio", ""), account.get("bio_images", []))
        mine = sorted((a for a in self.games if owner(store, a) == self.account_id), key=lambda a: self.games[a].lower())
        self.list.clear()
        for appid in mine:
            item = QListWidgetItem(self.games[appid] + ("  ✓" if appid in self.works else ""))
            item.setData(Qt.UserRole, appid)
            self.list.addItem(item)
        self.stats.setText(f"{len(mine)} games  •  {len(self.works & set(mine))} run without Steam")

    def save_status(self):
        text = self.status.toPlainText()
        if len(text) > STATUS_LIMIT:
            text = text[:STATUS_LIMIT]
            self.status.blockSignals(True)
            self.status.setPlainText(text)
            self.status.moveCursor(QTextCursor.End)
            self.status.blockSignals(False)
        self.count.setText(f"{len(text)}/{STATUS_LIMIT}")
        store = load()
        account = find(store, self.account_id)
        if account:
            account["status"] = text
            save(store)

    def show_section(self, index):
        self.stack.setCurrentIndex(index)
        self.move_button.setEnabled(index == 0)  # moving works on the games list

    def save_bio(self, account_id, text, pictures):
        store = load()
        account = find(store, account_id)
        if account:
            account.update(bio=text, bio_images=pictures)
            save(store)

    def set_censor(self, on):
        store = load()
        find(store, self.account_id)["blur"] = on
        save(store)
        self.refresh()
        self.changed.emit()

    def move_games(self):
        appids = [i.data(Qt.UserRole) for i in self.list.selectedItems()]
        if not appids:
            QMessageBox.information(self, "Malditorium", "Select one or more games first.")
            return
        store = load()
        if len(store["accounts"]) < 2:
            QMessageBox.information(self, "Malditorium", "Make a second account first.")
            return
        target = choose_account(self, store, "Move to account")
        if target:
            move(store, appids, target["id"])
            self.refresh()

    def show_account(self, account_id):
        store = load()
        store["current"] = self.account_id = account_id
        save(store)
        self.refresh()
        self.changed.emit()

    def create(self):
        if Editor(self).exec():
            self.show_account(load()["current"])

    def edit(self):
        if Editor(self, find(load(), self.account_id)).exec():
            self.refresh()
            self.changed.emit()

    def delete(self):
        store = load()
        answer = QMessageBox.question(self, "Malditorium",
            "Delete this local account? Your games and purchase records stay.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        remove(store, find(store, self.account_id))
        following = find(store, store["current"])
        if following and unlock(self, following, following.get("blur", False)):
            self.show_account(following["id"])
        else:
            self.changed.emit()
            self.closed.emit()


def style_button(button):
    store = load()
    account = find(store, store["current"])
    button.setText("" if account else "Create account")
    button.setIconSize(QSize(150, 28))
    button.setIcon(QIcon(chip(account, QApplication.palette().buttonText().color(), 150)) if account else QIcon())


def enter(parent):
    """The big button: the id of the account to show, after any password; None to stay put."""
    store = load()
    account = find(store, store["current"])
    if not account:
        return load()["current"] if Editor(parent).exec() else None
    return account["id"] if unlock(parent, account, account.get("blur", False)) else None


def switch(parent):
    """The small button: pick another account. Returns its id, or None."""
    store = load()
    account = choose_account(parent, store, "Switch account")
    if not account or not unlock(parent, account, account.get("blur", False)):
        return None
    store["current"] = account["id"]
    save(store)
    return account["id"]
