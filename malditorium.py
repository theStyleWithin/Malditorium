import os, re, sys, time
from pathlib import Path
from PySide6.QtCore import QEvent, Qt, QPoint, QSize, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QPixmap, QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDateEdit, QDialog, QFileDialog,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton,
    QScrollArea, QStackedWidget, QTabBar, QVBoxLayout, QWidget)
import core
import gamepad
import getproton
import gridart
import screenshot_import
import launcher
import profile_window
import theme
import transfer


class Backup(QThread):
    progress = Signal(str)
    done = Signal(str, str)

    def __init__(self, game, destination):
        super().__init__()
        self.game, self.destination = game, destination

    def run(self):
        try:
            self.done.emit(core.backup(self.game, self.destination, self.progress.emit), "")
        except Exception as error:
            self.done.emit("", str(error))


class Pages(QWidget):
    """Tabs, with the profile buttons in the same row. The last page has no tab of its own."""
    currentChanged = Signal(int)

    def __init__(self):
        super().__init__()
        self.bar, self.stack = QTabBar(), QStackedWidget()
        self.bar.setExpanding(False)
        self.profile, self.switch = QPushButton(), QPushButton("Switch")
        self.profile.setCheckable(True)
        row = QHBoxLayout()
        row.addWidget(self.bar)
        row.addStretch(3)
        row.addWidget(self.profile)
        row.addWidget(self.switch)
        row.addStretch(7)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addLayout(row)
        box.addWidget(self.stack)
        self.bar.currentChanged.connect(self.show_index)

    def addTab(self, page, title=None):
        self.stack.addWidget(page)
        index = self.bar.addTab(title or "")
        if not title:
            self.bar.setTabVisible(index, False)

    def show_index(self, index):
        self.stack.setCurrentIndex(index)
        self.profile.setChecked(not self.bar.isTabVisible(index))
        self.currentChanged.emit(index)

    def setCurrentIndex(self, index):
        self.bar.setCurrentIndex(index)

    def setCurrentWidget(self, page):
        self.bar.setCurrentIndex(self.stack.indexOf(page))

    def currentWidget(self):
        return self.stack.currentWidget()


class Job(QThread):
    """Run network or download work off the screen's thread."""
    progress = Signal(str)
    done = Signal(object, str)

    def __init__(self, work):
        super().__init__()
        self.work = work

    def run(self):
        try:
            self.done.emit(self.work(self.progress.emit), "")
        except Exception as error:
            self.done.emit(None, str(error))


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Malditorium")
        self.resize(980, 640)
        self.state, self.worker, self.needs = core.load(), None, {}
        self.games = {g["appid"]: g for g in core.scan()}

        self.tabs = Pages()
        self.shelf, self.library = QListWidget(), QListWidget()
        self.running = {}
        self.launch_started = {}
        self.every = launcher.AllGames(lambda: self.fill())
        self.tabs.addTab(self.every, "All games")
        self.shelf.setViewMode(QListWidget.IconMode)
        self.shelf.setResizeMode(QListWidget.Adjust)
        self.shelf.setIconSize(QSize(120, 180))
        self.shelf.setWordWrap(True)
        self.shelf.setSpacing(10)
        self.tabs.addTab(self.shelf, "My shelf")
        self.tabs.addTab(self.library, "Steam library")
        self.gog_library = QListWidget()
        self.gog_page = QWidget()
        inside = QVBoxLayout(self.gog_page)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.gog_library)
        add = QPushButton("Add GOG folder…")
        add.clicked.connect(lambda *_: self.add_folder())
        inside.addWidget(add, 0, Qt.AlignRight)
        self.tabs.addTab(self.gog_page, "GOG library")
        self.bought_list = QListWidget()
        self.tabs.addTab(self.bought_list, "All purchases")
        self.page = profile_window.ProfilePage()
        self.tabs.addTab(self.page)
        self.page.changed.connect(lambda: self.style_account())
        self.page.closed.connect(lambda: self.tabs.setCurrentIndex(0))
        self.tabs.profile.clicked.connect(lambda *_: self.open_account(profile_window.enter))
        self.tabs.switch.clicked.connect(lambda *_: self.open_account(profile_window.switch))
        for widget in (self.every.list, self.shelf, self.library, self.gog_library, self.bought_list):
            widget.currentItemChanged.connect(lambda *_: self.show_game())
        for widget in (self.every.list, self.shelf, self.library, self.gog_library):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(lambda pos, w=widget: self.game_context_menu(w, pos))
        self.tabs.currentChanged.connect(lambda *_: self.show_game())

        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(3000)

        side = QWidget()
        side.setFixedWidth(360)
        box = QVBoxLayout(side)
        self.title = QLabel()
        self.title.setWordWrap(True)
        heading = self.title.font()
        heading.setPixelSize(18)
        heading.setBold(True)
        self.title.setFont(heading)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.exe = QComboBox()
        self.exe.activated.connect(lambda *_: self.pick_exe())
        self.bought = QLineEdit()
        self.bought.setPlaceholderText("Date bought, e.g. 2024-01-19")
        self.bought.editingFinished.connect(self.set_bought)
        self.cover_preview = QLabel()
        self.cover_preview.setFixedSize(90, 135)
        self.cover_preview.setScaledContents(True)
        cover_row = QHBoxLayout()
        cover_row.addWidget(self.cover_preview)
        change_cover = QPushButton("Change cover…")
        change_cover.clicked.connect(lambda *_: self.guard(lambda: self.change_cover_menu(change_cover)))
        self.change_cover_button = change_cover
        cover_col = QVBoxLayout()
        cover_col.addWidget(change_cover)
        cover_col.addStretch()
        cover_row.addLayout(cover_col)
        cover_row.addStretch()
        box.addLayout(cover_row)
        box.addWidget(self.title)
        box.addWidget(self.status)
        box.addWidget(QLabel("Program to launch"))
        box.addWidget(self.exe)
        self.monitor = QLabel()
        self.monitor.setWordWrap(True)
        box.addWidget(self.monitor)
        self.buttons = []
        self.always_buttons = [self.change_cover_button]
        sections = QHBoxLayout()
        launch_col = QVBoxLayout()
        launch_col.addWidget(QLabel("Launch test"))
        test_row = QHBoxLayout()
        test_row.addWidget(self.square_button("✅", "It ran without Steam", lambda: self.mark(True)))
        test_row.addWidget(self.square_button("👎", "It did not", lambda: self.mark(False)))
        launch_col.addLayout(test_row)
        sections.addLayout(launch_col)
        insurance_col = QVBoxLayout()
        insurance_col.addWidget(QLabel("Game insurance"))
        tools_row = QHBoxLayout()
        tools_row.addWidget(self.square_button("🖥", "Make desktop shortcut", self.shortcut))
        tools_row.addWidget(self.square_button("💾", "Back up game…", self.back_up))
        insurance_col.addLayout(tools_row)
        sections.addLayout(insurance_col)
        fun_col = QVBoxLayout()
        fun_col.addWidget(QLabel("Fun"))
        fun_row = QHBoxLayout()
        fun_row.addWidget(self.square_button("▶", "Play", self.play))
        fun_row.addWidget(self.square_button("★", "Favourite", self.favourite, always=True))
        fun_col.addLayout(fun_row)
        sections.addLayout(fun_col)
        sections.addStretch()
        box.addLayout(sections)
        self.launching = QWidget()
        extra = QVBoxLayout(self.launching)
        extra.setContentsMargins(0, 0, 0, 0)
        self.played = QLabel()
        self.runner = QComboBox()
        self.runner.activated.connect(lambda *_: self.set_option("runner", self.runner.currentData()))
        self.options = QLineEdit()
        self.options.setPlaceholderText("Launch options, e.g. -windowed")
        self.options.editingFinished.connect(lambda: self.set_option("args", self.options.text()))
        extra.addWidget(self.played)
        extra.addWidget(QLabel("Runs with"))
        extra.addWidget(self.runner)
        self.add_button(extra, "Get Proton (GE)…", self.get_proton)
        extra.addWidget(self.options)
        self.add_button(extra, "DLC notes…", self.open_dlc_notes)
        self.add_button(extra, "Mod notes…", self.open_mod_notes)
        save_folder = QPushButton("Save folder…")
        save_folder.clicked.connect(lambda *_: self.guard(lambda: self.save_folder_menu(save_folder)))
        extra.addWidget(save_folder)
        self.buttons.append(save_folder)
        box.addWidget(self.launching)
        box.addSpacing(12)
        box.addWidget(QLabel("Ownership record"))
        box.addWidget(self.bought)
        self.add_button(box, "Get purchase date…", self.proof, always=True)
        self.add_button(box, "Import a screenshot…", self.import_screenshot, always=True)
        self.add_button(box, "Attach EULA or terms…", self.attach, always=True)
        self.add_button(box, "Look up EULA online…", self.lookup_eula, always=True)
        self.add_button(box, "Open record", self.open_record, always=True)
        box.addStretch(3)
        box.addWidget(self.page.manage)
        box.addStretch(1)
        self.page.manage.hide()
        self.tabs.currentChanged.connect(
            lambda *_: self.page.manage.setVisible(self.tabs.currentWidget() is self.page))
        self.tabs.currentChanged.connect(
            lambda *_: self.launching.setVisible(self.tabs.currentWidget() is not self.page))

        left = QVBoxLayout()
        scan = QPushButton("Scan receipts")
        scan.setToolTip("Scan my Steam receipts (all games)")
        scan.clicked.connect(lambda *_: self.scan_receipts())
        scan.setFixedWidth(130)
        self.verified = QLabel()
        refresh = QPushButton("Update purchases")
        refresh.setToolTip("Re-check your installed Steam library for a verified game")
        refresh.clicked.connect(lambda *_: self.refresh_from_steam())
        refresh.setFixedWidth(130)
        corner = QVBoxLayout()
        corner.addWidget(scan, 0, Qt.AlignLeft)
        corner.addWidget(self.verified)
        corner.addWidget(refresh, 0, Qt.AlignLeft)
        header = QHBoxLayout()
        header.addLayout(corner)
        moving = QVBoxLayout()
        for text, tip, action in (("Export…", "Save purchases and accounts to one file", self.export_data),
                                  ("Import…", "Load a file exported on another device", self.import_data)):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setFixedWidth(90)
            button.clicked.connect(lambda _=False, run=action: run())
            moving.addWidget(button)
        appearance = QPushButton("Appearance")
        appearance.setFixedWidth(90)
        appearance.setMenu(theme.menu(self, QApplication.instance(), self.redraw))
        moving.addWidget(appearance)
        protons_button = QPushButton("Proton versions…")
        protons_button.setFixedWidth(120)
        protons_button.clicked.connect(lambda *_: self.manage_protons())
        moving.addWidget(protons_button)
        eulas_button = QPushButton("Attach EULAs…")
        eulas_button.setToolTip("Attach every game's own bundled EULA/license file, where it can find one")
        eulas_button.setFixedWidth(120)
        eulas_button.clicked.connect(lambda *_: self.batch_attach_eulas())
        moving.addWidget(eulas_button)
        moving.addStretch()
        corner.addStretch()
        header.addLayout(moving)
        header.addStretch()
        left.addLayout(header)
        left.addWidget(self.tabs, 1)

        side_scroll = QScrollArea()
        side_scroll.setWidget(side)
        side_scroll.setWidgetResizable(True)
        side_scroll.setFixedWidth(380)
        side_scroll.setFrameShape(QScrollArea.NoFrame)

        layout = QHBoxLayout(self)
        layout.addLayout(left)
        layout.addWidget(side_scroll)
        # Games installed since last time pick up their kept receipts here.
        core.scan_receipts(self.games.values(), self.state)
        core.save(self.state)
        self.fill()
        self.style_account()

        self.gamepad = gamepad.GamepadThread(self)
        self.gamepad.found.connect(lambda name: self.status.setText(f"Controller connected: {name}"))
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        """Lets Up/Down move focus between the detail panel's many stacked controls, same as a
        gamepad's shoulder buttons already do one at a time via Tab - needed because plain Qt
        widgets (buttons, line edits) don't treat arrow keys as focus navigation on their own, only
        a list/grid view does. Any handheld's controller benefits identically; nothing here is
        specific to one device. Left alone inside a games grid or an open dropdown, where arrows
        already mean something - moving between items, not between controls."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down) \
                and not isinstance(QApplication.focusWidget(), QAbstractItemView) and isinstance(obj, QWidget):
            top = obj.window()
            if top is self or isinstance(top, QDialog):
                top.focusNextChild() if event.key() == Qt.Key_Down else top.focusPreviousChild()
                return True
        return super().eventFilter(obj, event)

    def add_button(self, box, text, action, always=False):
        button = QPushButton(text)
        button.clicked.connect(lambda *_: self.guard(action))
        box.addWidget(button)
        (self.always_buttons if always else self.buttons).append(button)

    def square_button(self, symbol, tooltip, action, always=False):
        """A small square button, icon-only (its label is a tooltip), for the Launch test row and
        the tools next to it."""
        button = QPushButton(symbol)
        button.setFixedSize(44, 44)
        button.setToolTip(tooltip)
        font = button.font()
        font.setPixelSize(20)
        button.setFont(font)
        button.clicked.connect(lambda *_: self.guard(action))
        (self.always_buttons if always else self.buttons).append(button)
        return button

    def guard(self, action):
        if not self.game():
            return
        try:
            action()
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))

    def fill(self):
        keep = self.game()
        self.shelf.clear()
        self.library.clear()
        self.gog_library.clear()
        self.every.fill(self.games.values(), self.state, keep and keep["appid"])
        self.verified.setText("✓ verified user=true" if core.verified() else "Not verified yet: install any Steam game, then press Update purchases")
        self.bought_list.clear()
        by_name = {core.words(g["name"]): appid for appid, g in self.games.items()}
        for date, name in core.purchases():
            appid = by_name.get(core.words(name))
            here = "   (installed)" if appid else ""
            item = QListWidgetItem(f"{date}   {name}{here}")
            item.setData(Qt.UserRole, appid or core.purchase_only_id(name))
            if not appid:
                item.setData(Qt.UserRole + 1, name)  # not installed: game() needs the name too
            self.bought_list.addItem(item)
            if keep and item.data(Qt.UserRole) == keep["appid"]:
                self.bought_list.setCurrentItem(item)
        for appid, game in self.games.items():
            record = self.state.get(appid, {})
            if record.get("hidden"):
                continue  # kept fully in the ownership record (and All purchases); just off these lists
            mark = "" if not record.get("tested") else ("  ✓" if record.get("works") else "  ✗ needs Steam")
            if game["store"] == "GOG":
                mark = mark.replace("needs Steam", "did not run")
            elif not mark:
                mark = "   —   Steam need: " + core.NEEDS[self.need(game)].split(":")[0].lower()
            lists = [(self.gog_library if game["store"] == "GOG" else self.library, game["name"] + mark)]
            if record.get("works"):
                lists.append((self.shelf, game["name"]))
            for widget, text in lists:
                item = QListWidgetItem(text)
                item.setData(Qt.UserRole, appid)
                if widget is self.shelf:
                    pixmap = QPixmap(core.cover(game, record) or "")
                    if pixmap.isNull():
                        pixmap = QPixmap(120, 180)
                        pixmap.fill(QColor("#3b4252"))
                    item.setIcon(QIcon(pixmap))
                    item.setSizeHint(QSize(150, 230))
                widget.addItem(item)
                if keep and appid == keep["appid"]:
                    widget.setCurrentItem(item)
        self.show_game()

    def need(self, game):
        record = self.state.get(game["appid"], {})
        folder = record.get("play_from") or game["dir"]
        exe = record.get("exe") or next(iter(core.executables(game, record.get("play_from"))), None)
        if (folder, exe) not in self.needs:
            self.needs[folder, exe] = core.steam_need(folder, exe)
        return self.needs[folder, exe]

    def game(self):
        widget = self.tabs.currentWidget() if hasattr(self, "tabs") else None
        if widget is not None and widget is getattr(self, "every", None):
            widget = self.every.list
        if widget is not None and widget is getattr(self, "gog_page", None):
            widget = self.gog_library
        if widget is self.bought_list:
            item = widget.currentItem()
            if not item:
                return None
            appid = item.data(Qt.UserRole)
            name = item.data(Qt.UserRole + 1)
            return self.games.get(appid) if name is None else core.virtual_game(name)
        item = widget.currentItem() if widget in (self.every.list, self.shelf, self.library, self.gog_library) else None
        return self.games.get(item.data(Qt.UserRole)) if item else None

    def record(self):
        return self.state.setdefault(self.game()["appid"], {})

    def show_game(self):
        if not hasattr(self, "buttons"):
            return
        game = self.game()
        installed = bool(game and game.get("dir"))
        for button in self.buttons:
            button.setEnabled(bool(game) and installed)
        for button in self.always_buttons:
            button.setEnabled(bool(game))
        self.exe.clear()
        self.bought.clear()
        self.runner.clear()
        self.options.clear()
        self.played.clear()
        if not game:
            self.title.setText("Pick a game")
            self.status.setText("" if self.games else "No installed games found.")
            self.monitor.setText("")
            self.cover_preview.clear()
            return
        record = self.record()
        self.cover_preview.setPixmap(launcher.art(game, (90, 135), record))
        self.title.setText(game["name"])
        if not installed and not record.get("bought"):
            found = core.purchase_date(game["name"])
            if found:
                record["bought"] = found
                core.save(self.state)
        self.bought.setText(record.get("bought", ""))
        if not installed:
            self.played.setText("Not installed")
            self.status.setText("Not installed right now. You can still record that you own it: "
                                "attach its EULA/license, note the purchase date, or import a screenshot "
                                "of the receipt - none of that needs the game's files on disk.")
            self.update_monitor()
            return
        self.played.setText(f"Played {launcher.duration(record.get('seconds', 0))}  •  "
                            f"last played {launcher.when(record.get('last_played'))}")
        self.runner.addItem("Automatic", "auto")
        for name in core.protons():
            self.runner.addItem(name, name)
        self.runner.addItem("System wine", "wine")
        self.runner.setCurrentIndex(max(0, self.runner.findData(record.get("runner", "auto"))))
        self.options.setText(record.get("args", ""))
        self.exe.addItems(core.executables(game, record.get("play_from")))
        if record.get("exe"):
            self.exe.setCurrentText(record["exe"])
        gog_game = game["store"] == "GOG"
        if not record.get("tested"):
            text = ("GOG game. Press Play, then say what happened." if gog_game
                    else "Not tested. Quit Steam fully, press Play, then say what happened.")
        elif record.get("works"):
            text = f"Ran without Steam (tested {record['tested']})."
        else:
            text = f"{'Did not run' if gog_game else 'Needed Steam'} (tested {record['tested']})."
        if record.get("backup"):
            text += "\nBacked up. Play uses the backup copy."
        if not record.get("tested") and not gog_game:
            text += f"\n\nEstimated Steam need. {core.NEEDS[self.need(game)]}."
        self.status.setText(text)
        self.update_monitor()

    def update_monitor(self):
        """Live status for the selected game, right above Play: whether it's running now, and for
        how long. A quick exit after Play is also logged per-game, to help review and improve the
        Steam-need estimate above later."""
        game = self.game()
        appid = game["appid"] if game else None
        if appid and appid in self.running:
            elapsed = time.monotonic() - self.launch_started.get(appid, time.monotonic())
            self.monitor.setText(f"●  Running — {launcher.duration(round(elapsed))}")
        else:
            self.monitor.setText("")

    def pick_exe(self):
        record = self.record()
        if record.get("exe") != self.exe.currentText():
            record.update(exe=self.exe.currentText(), tested=None, works=False)
            core.save(self.state)
            self.fill()

    def play(self):
        if (self.game()["store"] == "Steam" and not self.record().get("works")) and core.steam_running():
            QMessageBox.information(self, "Malditorium", "Steam is still running. Quit it fully (Steam menu → Exit), then press Play.")
            return
        if not self.exe.currentText():
            raise RuntimeError("No program found in this game's folder.")
        record = self.record()
        record["exe"] = self.exe.currentText()
        appid = self.game()["appid"]
        if appid in self.running:
            raise RuntimeError("That game is already running.")
        record["args"] = self.options.text()
        process = core.launch(self.game(), record)
        self.running[appid] = [process, time.monotonic()]
        self.launch_started[appid] = time.monotonic()
        record["last_played"] = int(time.time())
        core.save(self.state)
        self.status.setText("Launching. The first start can take a few minutes. When you have seen the game run "
                            "(or Steam pop up), record the result below.")
        self.update_monitor()

    def count_time(self, appid, now):
        record = self.state.setdefault(appid, {})
        record["seconds"] = record.get("seconds", 0) + round(now - self.running[appid][1])
        self.running[appid][1] = now

    def tick(self):
        ended = [a for a, (process, _) in self.running.items() if process.poll() is not None]
        quick, quick_game, quick_record = None, None, None
        for appid in ended:
            elapsed = time.monotonic() - self.launch_started.pop(appid, time.monotonic())
            self.count_time(appid, time.monotonic())
            del self.running[appid]
            game = self.games.get(appid)
            if game:
                record = self.state.setdefault(appid, {})
                core.log_launch(record, self.need(game), elapsed)
                core.write_record(game, record)
                selected = self.game()
                if elapsed < 15 and selected and selected["appid"] == appid:
                    quick = launcher.duration(round(elapsed))
                    quick_game, quick_record = game, record
        if ended:
            core.save(self.state)
            self.fill()
        self.update_monitor()
        if quick:
            self.status.setText(self.status.text() + f"\n\nExited after {quick} — that's quick. Did it actually "
                                "run, or pop up Steam or an error? Record the result below.")
            self.offer_dlc_investigation(quick_game, quick_record)

    def offer_dlc_investigation(self, game, record):
        """After a suspiciously quick exit, if a DLC or mod you've already noted owning/using for
        this game turns out to have its own separate install folder, offers to set it aside and
        retest without it. Entirely optional (Cancel just skips it), reversible (DLC notes…/Mod
        notes… can restore it), and never a guess at what actually caused the exit - only that it
        was quick, and that you've already told this app about a specific piece of DLC or mod for
        this game."""
        candidates = [(kind, e) for kind in (DLC_KIND, MOD_KIND)
                     for e in record.get(kind["record_key"], [])
                     if not e.get("quarantined_at") and kind["find_folder"](game, e["name"])]
        if not candidates:
            return
        labels = [f"{kind['label']}: {e['name']}" for kind, e in candidates]
        label, ok = QInputDialog.getItem(self, "Malditorium",
            "This exited quickly - might mean it needs Steam. You've noted owning DLC or using a "
            "mod for this game that has its own separate install folder. Optional: set one aside "
            "and try again without it. Nothing is deleted - restore it anytime from DLC notes…/"
            "Mod notes…\n\nSet aside (or Cancel to skip):", labels, 0, False)
        if not ok:
            return
        kind, entry = candidates[labels.index(label)]
        try:
            kind["quarantine"](game, entry)
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        core.write_record(game, record)
        QMessageBox.information(self, "Malditorium", f'"{entry["name"]}" set aside. Press Play again to retest.')

    def set_option(self, key, value):
        if self.game():
            self.record()[key] = value
            core.save(self.state)

    def start_job(self, work, finished, message):
        if self.worker and self.worker.isRunning():
            raise RuntimeError("Wait for the current download or copy to finish.")
        self.status.setText(message)
        self.worker = Job(work)
        self.worker.progress.connect(self.status.setText)
        self.worker.done.connect(finished)
        self.worker.start()

    def manage_protons(self):
        ProtonManager(self).exec()
        self.fill()

    def open_dlc_notes(self):
        ItemNotes(self, self.game(), self.record(), self.state, DLC_KIND).exec()
        core.write_record(self.game(), self.record())
        self.show_game()

    def open_mod_notes(self):
        ItemNotes(self, self.game(), self.record(), self.state, MOD_KIND).exec()
        core.write_record(self.game(), self.record())
        self.show_game()

    def batch_attach_eulas(self):
        attached, skipped = core.batch_attach_eulas(self.games.values(), self.state)
        core.save(self.state)
        text = f"Attached {len(attached)} game's own EULA/license file." if len(attached) == 1 \
            else f"Attached {len(attached)} games' own EULA/license files."
        if skipped:
            text += f"\n\nCouldn't find one for {len(skipped)}: {', '.join(skipped)}"
        QMessageBox.information(self, "Malditorium", text)
        self.fill()

    def get_proton(self):
        self.start_job(lambda _: getproton.releases(), self.choose_proton, "Looking for GE-Proton releases…")

    def choose_proton(self, found, error):
        self.fill()
        if error or not found:
            QMessageBox.warning(self, "Malditorium", error or "No releases were found.")
            return
        labels = [f"{r['tag']}  ({r['size'] // 1_000_000} MB)" for r in found]
        label, ok = QInputDialog.getItem(self, "Get Proton", "GE-Proton from GitHub, newest first:", labels, 0, False)
        if ok:
            release = found[labels.index(label)]
            self.worker.wait()
            try:
                self.start_job(lambda progress: getproton.install(release, progress), self.got_proton, "Downloading…")
            except Exception as problem:
                QMessageBox.warning(self, "Malditorium", str(problem))

    def got_proton(self, name, error):
        if error:
            QMessageBox.warning(self, "Malditorium", error)
        else:
            QMessageBox.information(self, "Malditorium", f"{name} is installed. Automatic now uses it.")
        self.fill()

    def favourite(self):
        record = self.record()
        record["favourite"] = not record.get("favourite")
        core.save(self.state)
        self.fill()

    def mark(self, works):
        record = self.record()
        if not record.get("exe"):
            raise RuntimeError("Press Play first.")
        record.update(works=works, tested=time.strftime("%Y-%m-%d"))
        core.save(self.state)
        core.write_record(self.game(), record)
        self.fill()

    def game_context_menu(self, widget, pos):
        item = widget.itemAt(pos)
        if not item:
            return
        appid = item.data(Qt.UserRole)
        if appid not in self.games:
            return
        hidden = self.state.get(appid, {}).get("hidden")
        menu = QMenu(self)
        verify_action = menu.addAction("Verified without Steam")
        hide_action = menu.addAction("Add back to list" if hidden else "Remove from list")
        # Clear of the item entirely, so the menu plainly belongs to what was clicked, not a gap between two.
        chosen = menu.exec(widget.mapToGlobal(pos) + QPoint(90, 4))
        if chosen is verify_action:
            try:
                self.verify_without_steam(appid)
            except Exception as error:
                QMessageBox.warning(self, "Malditorium", str(error))
        elif chosen is hide_action:
            self.toggle_hidden(appid)

    def verify_without_steam(self, appid):
        """The same result as pressing Play, then "It ran without Steam" - from the list directly, for
        going through many games without opening each one's own panel first."""
        game = self.games[appid]
        record = self.state.setdefault(appid, {})
        if not record.get("exe"):
            default_exe = next(iter(core.executables(game, record.get("play_from"))), None)
            if not default_exe:
                raise RuntimeError("No program to launch was found for this game.")
            record["exe"] = default_exe
        record.update(works=True, tested=time.strftime("%Y-%m-%d"))
        core.save(self.state)
        core.write_record(game, record)
        self.fill()

    def toggle_hidden(self, appid):
        """Off the curated lists (All games, library tabs, My shelf), because it's just difficult to
        run without Steam. Never touches ownership: still fully in All purchases, still keeps its
        attached EULA/receipt and purchase date, and still launches fine if you go looking for it."""
        record = self.state.setdefault(appid, {})
        record["hidden"] = not record.get("hidden")
        core.save(self.state)
        self.fill()

    def shortcut(self):
        if not self.record().get("works"):
            raise RuntimeError("Test the game first; shortcuts are for games that ran without Steam.")
        core.shortcut(self.game())
        self.status.setText("Shortcut added to your app menu.")

    def back_up(self):
        if self.worker and self.worker.isRunning():
            raise RuntimeError("A backup is already running.")
        game, record = self.game(), self.record()
        destination = QFileDialog.getExistingDirectory(self, "Where should the backup go?")
        if not destination:
            return
        self.worker = Backup(game, destination)
        self.worker.progress.connect(self.status.setText)

        self.pending = (game, record)
        self.worker.done.connect(self.backed_up)
        self.worker.start()

    def backed_up(self, target, error):
        game, record = self.pending
        if error:
            QMessageBox.warning(self, "Malditorium", error)
        else:
            record.update(backup=target, play_from=str(Path(target) / "game"), tested=None, works=False)
            core.save(self.state)
            core.write_record(game, record)
            QMessageBox.information(self, "Malditorium", f"Backup verified:\n{target}\n\nTest it once with Steam closed.")
        self.fill()

    def set_bought(self):
        if self.game():
            text = self.bought.text().strip()
            if text == self.record().get("bought", ""):
                return
            self.record().update(bought=text, bought_source="")
            core.save(self.state)
            core.write_record(self.game(), self.record())

    def proof(self):
        if self.game()["store"] == "GOG":
            raise RuntimeError("This button reads Steam receipts only. Type the date, or use "
                              "Import a screenshot… with a picture of your GOG order history.")
        file, _ = QFileDialog.getOpenFileName(self, "Steam receipt email or saved Licenses page", "",
                                              "Saved email or page (*.eml *.html *.htm)")
        if not file:
            return
        game = self.game()
        if not core.read_proofs([Path(file)], list(self.games.values())):
            raise RuntimeError("That is not a Steam email or a saved Licenses page.")
        _, matched = core.scan_receipts(self.games.values(), self.state)
        core.save(self.state)
        self.offer_delete([Path(file)])
        if game["appid"] not in matched:
            raise RuntimeError(f"No purchase of {game['name']} was found in that file.")
        self.fill()

    def offer_delete(self, files):
        if not files:
            return
        names = "\n".join(f.name for f in files[:10]) + ("\n…" if len(files) > 10 else "")
        answer = QMessageBox.question(self, "Malditorium",
            "The dates are saved. These files can still expose your account or session details:\n\n"
            f"{names}\n\nPermanently delete them from this computer? Emails in your mailbox are not affected.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            for file in files:
                file.unlink(missing_ok=True)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder that holds GOG games")
        if not folder:
            return
        try:
            core.add_folder(folder)
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        self.games = {g["appid"]: g for g in core.scan()}
        self.fill()

    def ask_password(self, title, confirm=False):
        """A password for a backup, typed once or twice to confirm. None means the user cancelled."""
        password, ok = QInputDialog.getText(self, title, "Password:", echo=QLineEdit.Password)
        if not ok or not password:
            return None
        if confirm:
            again, ok = QInputDialog.getText(self, title, "Type it again to confirm:", echo=QLineEdit.Password)
            if not ok or again != password:
                QMessageBox.warning(self, "Malditorium", "That didn't match. Try Export again.")
                return None
        return password

    def export_data(self):
        file, _ = QFileDialog.getSaveFileName(self, "Export for another device",
            str(core.downloads() / "my-games.oyg"), "malditorium export (*.oyg)")
        if not file:
            return
        protect = QMessageBox.question(self, "Malditorium",
            "Protect this backup with a password? It holds your purchase list, local accounts, and each "
            "game's own record, including anything you've attached (EULAs, receipts). Recommended, "
            "especially if this file will sit in cloud storage or on a USB stick.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes
        passphrase = None
        if protect:
            passphrase = self.ask_password("Set a password for this backup", confirm=True)
            if passphrase is None:
                return
        try:
            transfer.export(file, self.state, passphrase)
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        note = ("It's encrypted - nobody can read it without that password, and this app never stores "
                "it, so a lost password means a lost backup." if passphrase else
                "It is not encrypted, so keep it to yourself and delete it after importing.")
        QMessageBox.information(self, "Malditorium", f"Saved:\n{file}\n\n"
            f"It holds your purchase list, local accounts, and each game's own record. {note}")

    def import_data(self):
        file, _ = QFileDialog.getOpenFileName(self, "Import from another device", str(core.downloads()),
            "malditorium export (*.oyg)")
        if not file:
            return
        passphrase = None
        if transfer.is_encrypted(file):
            passphrase = self.ask_password("This backup is password-protected")
            if passphrase is None:
                return
        try:
            added, accounts = transfer.bring_in(file, self.state, passphrase)
            core.scan_receipts(self.games.values(), self.state)
            core.save(self.state)
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        self.tabs.setCurrentIndex(0)
        self.fill()
        self.style_account()
        QMessageBox.information(self, "Malditorium", f"Imported {added} new purchases and {accounts} new accounts.")

    def redraw(self):
        self.style_account()
        # A styled box keeps its old colours until its style is set again.
        bio = self.page.bio
        bio.editor.setStyleSheet("")
        bio.editor.setPalette(QApplication.palette())
        bio.set_editing(not bio.editor.isReadOnly())
        if self.page.account_id and profile_window.find(profile_window.load(), self.page.account_id):
            self.page.refresh()

    def style_account(self):
        profile_window.style_button(self.tabs.profile)
        self.tabs.switch.setEnabled(bool(profile_window.load()["accounts"]))

    def open_account(self, ask):
        try:
            # Already on the tab: the big button has nothing to ask.
            stay = ask is profile_window.enter and self.tabs.currentWidget() is self.page
            account = self.page.account_id if stay else ask(self)
            if account:
                names = {a: g["name"] for a, g in self.games.items()}
                works = {a for a in names if self.state.get(a, {}).get("works")}
                self.page.open(names, works, account)
                self.tabs.setCurrentWidget(self.page)
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
        self.tabs.profile.setChecked(self.tabs.currentWidget() is self.page)
        self.style_account()

    def scan_receipts(self):
        try:
            core.verify_from_library(self.games.values())
            _, matched = core.scan_receipts(self.games.values(), self.state, core.downloads())
            core.save(self.state)
            self.fill()
            self.style_account()
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        QMessageBox.information(self, "Malditorium", f"{len(core.purchases())} purchases on record. "
            f"Dated {len(matched)} of {len(self.games)} installed games.")
        self.offer_delete(core.proof_files(core.downloads()))

    def refresh_from_steam(self):
        try:
            found = core.verify_from_library(self.games.values())
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        self.style_account()
        if found:
            QMessageBox.information(self, "Malditorium", "A real installed Steam game was found. verified user=true.")
        else:
            QMessageBox.information(self, "Malditorium",
                "No installed Steam game was found on this PC yet, so it stays unverified.")

    def import_screenshot(self):
        try:
            if not screenshot_import.available():
                raise RuntimeError("Needs the tesseract program. On CachyOS: sudo pacman -S tesseract tesseract-data-eng")
            file, _ = QFileDialog.getOpenFileName(self, "Screenshot of your Steam or GOG purchases", "",
                                                  "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)")
            if not file:
                return
            image = QImage(file)
            if image.isNull():
                raise RuntimeError("That file could not be read as a picture.")
            self.status.setText("Reading the picture with local OCR…")
            lines = screenshot_import.read_text(image)
            store = screenshot_import.detect_store(lines)
            if not store:
                proceed = QMessageBox.question(self, "Malditorium",
                    "This doesn't look like a Steam Licenses/Library page or a GOG order history page "
                    "(their usual wording wasn't found). Read it anyway?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if proceed != QMessageBox.Yes:
                    return
            saved = screenshot_import.save_picture(image)
            found = screenshot_import.find_matches(lines, list(self.games.values()), store)
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        self.fill()
        if not found:
            QMessageBox.information(self, "Malditorium", "No dates were found in that picture.")
            return
        ScreenshotReview(self, found, self.games, self.state, saved, store).exec()
        self.fill()

    def attach(self):
        files, _ = QFileDialog.getOpenFileNames(self, "EULA or agreement")
        for file in files:
            core.attach(self.game(), file)
        core.write_record(self.game(), self.record())

    def lookup_eula(self):
        """Opens a search for this game's own EULA in the system browser. This app makes no
        request itself; whatever page you find and save, Attach EULA or terms… stores it."""
        QDesktopServices.openUrl(QUrl(core.eula_search_url(self.game()["name"])))

    def open_record(self):
        path = core.write_record(self.game(), self.record())
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def change_cover_menu(self, button):
        menu = QMenu(self)
        choose_action = menu.addAction("Choose image file…")
        fetch_action = menu.addAction("Fetch from SteamGridDB…")
        clear_action = menu.addAction("Clear custom cover")
        clear_action.setEnabled(bool(self.record().get("cover")))
        chosen = menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        if chosen is choose_action:
            self.choose_cover_file()
        elif chosen is fetch_action:
            self.fetch_cover_steamgriddb()
        elif chosen is clear_action:
            core.clear_custom_cover(self.record())
            core.save(self.state)
            self.show_game()

    def choose_cover_file(self):
        """Just remembers where the picture already lives - never copies it into the app's own
        data, so point it at wherever you already keep cover art."""
        file, _ = QFileDialog.getOpenFileName(self, "Cover image", "", "PNG images (*.png)")
        if not file:
            return
        try:
            core.set_custom_cover(self.record(), file)
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        self.show_game()
        self.fill()

    def fetch_cover_steamgriddb(self):
        """Downloads one cover from SteamGridDB (needs the user's own free API key) and saves it
        next to their other pictures, then treats it exactly like any other custom cover: just a
        remembered path. Optional and convenience only - never required to check ownership or
        launch a game."""
        key = core.steamgriddb_key()
        if not key:
            key, ok = QInputDialog.getText(self, "SteamGridDB API key",
                "Get a free key at steamgriddb.com (Profile -> Preferences -> API), then paste it here:")
            if not ok or not key.strip():
                return
            key = key.strip()
            core.set_steamgriddb_key(key)
        game = self.game()
        try:
            matches = gridart.search(game["name"], key)
            if not matches:
                QMessageBox.information(self, "Malditorium", "No SteamGridDB match for this game.")
                return
            if len(matches) > 1:
                labels = [match["name"] for match in matches]
                label, ok = QInputDialog.getItem(self, "SteamGridDB", "Which game?", labels, 0, False)
                if not ok:
                    return
                match = matches[labels.index(label)]
            else:
                match = matches[0]
            images = gridart.grids(match["id"], key)
            if not images:
                QMessageBox.information(self, "Malditorium", "SteamGridDB has no cover art for this game.")
                return
            labels = [f"{image['width']}x{image['height']}" for image in images]
            label, ok = QInputDialog.getItem(self, "SteamGridDB", "Which cover?", labels, 0, False)
            if not ok:
                return
            image = images[labels.index(label)]
            data = gridart.download(image["url"])
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        picture = QImage.fromData(data)
        if picture.isNull():
            QMessageBox.warning(self, "Malditorium", "That didn't look like an image.")
            return
        safe_name = re.sub(r"[^\w -]", "", game["name"]).strip() or game["appid"]
        dest = core.cover_download_dir() / f"{safe_name}.png"
        picture.save(str(dest), "PNG")
        core.set_custom_cover(self.record(), dest)
        core.save(self.state)
        self.show_game()
        self.fill()

    def save_folder_menu(self, button):
        redirected = bool(self.record().get("save_folder"))
        menu = QMenu(self)
        pick_action = menu.addAction("Redirect save folder…")
        pick_action.setEnabled(not redirected)
        restore_action = menu.addAction("Restore (undo redirect)")
        restore_action.setEnabled(redirected)
        chosen = menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        if chosen is pick_action:
            self.choose_save_folder()
        elif chosen is restore_action:
            self.do_restore_save_folder()

    def choose_save_folder(self):
        """Point this at wherever the game currently keeps its save - there's no reliable way to
        find that automatically, since it varies by engine, Proton prefix layout and store."""
        folder = QFileDialog.getExistingDirectory(self, "Where does this game currently save?")
        if not folder:
            return
        if QMessageBox.question(self, "Malditorium",
                f"This copies everything in\n{folder}\ninto Malditorium's own keeping first, as a "
                "backup, then replaces that folder with a link to the copy. From then on the game "
                "reads and writes its saves straight into Malditorium, independent of Steam Cloud "
                "or a rebuilt Proton prefix. Reversible any time from here.\n\nRedirect it?") != QMessageBox.Yes:
            return
        try:
            core.set_save_folder(self.game(), self.record(), folder)
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        core.write_record(self.game(), self.record())
        QMessageBox.information(self, "Malditorium", "Save folder redirected.")

    def do_restore_save_folder(self):
        if QMessageBox.question(self, "Malditorium", "Put real files back at the original save "
                                "location and stop redirecting it?") != QMessageBox.Yes:
            return
        try:
            core.restore_save_folder(self.record())
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        core.write_record(self.game(), self.record())
        QMessageBox.information(self, "Malditorium", "Save folder restored.")

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Malditorium", "Wait for the copy to finish.")
            event.ignore()
            return
        # It may be blocked reading the controller; give it a moment, then end it outright.
        self.gamepad.stop()
        if self.gamepad.isRunning() and not self.gamepad.wait(2500):
            self.gamepad.terminate()
            self.gamepad.wait()
        # Keep the time played so far if the app is closed while a game runs.
        for appid in self.running:
            self.count_time(appid, time.monotonic())
        core.save(self.state)


class ProtonManager(QDialog):
    """Every Proton build found on this computer, which one is this app's own default (like Steam's
    default compatibility tool), and a way to copy one Steam or GOG Galaxy can't reach into this
    app's own folder, so a ban or an uninstalled client can't take it away."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Proton versions")
        self.resize(560, 360)
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Default Proton (used by \"Automatic\", like Steam's own default compatibility tool):"))
        self.default_box = QComboBox()
        self.default_box.addItem("No app-wide default (newest of your own, if any)", "auto")
        installed = core.protons()
        own_folder = core.DATA / "protons"
        for name, path in installed.items():
            self.default_box.addItem(name, name)
        self.default_box.setCurrentIndex(max(0, self.default_box.findData(core.default_runner())))
        self.default_box.activated.connect(self.set_default)
        box.addWidget(self.default_box)
        box.addSpacing(8)
        box.addWidget(QLabel("Found on this computer:"))
        self.rows_box = QVBoxLayout()
        box.addLayout(self.rows_box)
        box.addStretch()
        self.fill_rows()

    def fill_rows(self):
        while self.rows_box.count():
            item = self.rows_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        installed = core.protons()
        own_folder = core.DATA / "protons"
        for name, path in installed.items():
            row = QHBoxLayout()
            mine = Path(path).parent == own_folder
            row.addWidget(QLabel(name + ("  (already yours)" if mine else f"  ({Path(path).parent})")), 1)
            if not mine:
                button = QPushButton("Make my own copy")
                button.clicked.connect(lambda _=False, n=name: self.adopt(n))
                row.addWidget(button)
            holder = QWidget()
            holder.setLayout(row)
            self.rows_box.addWidget(holder)
        if not installed:
            self.rows_box.addWidget(QLabel("None found. Use Get Proton (GE)… to download one."))

    def set_default(self):
        core.set_default_runner(self.default_box.currentData())

    def adopt(self, name):
        try:
            core.adopt_proton(name)
        except Exception as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        QMessageBox.information(self, "Malditorium", f"{name} is now in this app's own folder.")
        self.fill_rows()


DLC_KIND = {"label": "DLC", "record_key": "dlc", "placeholder": "DLC name, e.g. Sakurajima",
           "note": core.note_dlc, "remove": core.remove_dlc_note, "find_folder": core.find_dlc_folder,
           "quarantine": core.quarantine_dlc, "restore": core.restore_dlc}
MOD_KIND = {"label": "mod", "record_key": "mods", "placeholder": "Mod name, e.g. Cool Visual Mod",
           "note": core.note_mod, "remove": core.remove_mod_note, "find_folder": core.find_mod_folder,
           "quarantine": core.quarantine_mod, "restore": core.restore_mod}


class ItemNotes(QDialog):
    """What you've found testing this game's own DLC or mods by hand, one piece at a time, with
    Steam closed. Never an automatic check - a game's own Steamworks ownership check, if it has
    one, asks the Steam client for an answer, not this app, so the only honest way to know is to
    actually try it and write down what happened."""
    def __init__(self, parent, game, record, state, kind):
        super().__init__(parent)
        self.game, self.record, self.state, self.kind = game, record, state, kind
        self.setWindowTitle(f"{kind['label']} notes — {game['name']}")
        self.resize(480, 420)
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Found by playing each one yourself, Steam fully closed - not an automatic check."))
        self.rows_box = QVBoxLayout()
        box.addLayout(self.rows_box)
        box.addStretch()
        box.addWidget(QLabel("Add or update a finding:"))
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText(kind["placeholder"])
        box.addWidget(self.name_field)
        self.works_field = QComboBox()
        self.works_field.addItems(["Works without Steam", "Needs Steam"])
        box.addWidget(self.works_field)
        self.note_field = QLineEdit()
        self.note_field.setPlaceholderText("Notes, optional, e.g. what you saw happen")
        box.addWidget(self.note_field)
        save = QPushButton("Save finding")
        save.clicked.connect(self.save_note)
        box.addWidget(save)
        self.fill_rows()

    def fill_rows(self):
        while self.rows_box.count():
            item = self.rows_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        entries = self.record.get(self.kind["record_key"], [])
        for entry in entries:
            row = QHBoxLayout()
            mark = "✅" if entry["works"] else "👎"
            text = f"{mark} {entry['name']} — tested {entry['when']}" + (f"\n{entry['note']}" if entry["note"] else "")
            if entry.get("quarantined_at"):
                text += "\nSet aside (files moved, not deleted)"
            label = QLabel(text)
            label.setWordWrap(True)
            row.addWidget(label, 1)
            if entry.get("quarantined_at"):
                restore = QPushButton("Restore")
                restore.clicked.connect(lambda _=False, e=entry: self.restore_note(e))
                row.addWidget(restore)
            elif self.kind["find_folder"](self.game, entry["name"]):
                set_aside = QPushButton("Set aside…")
                set_aside.clicked.connect(lambda _=False, e=entry: self.set_aside_note(e))
                row.addWidget(set_aside)
            remove = QPushButton("Remove")
            remove.clicked.connect(lambda _=False, n=entry["name"]: self.remove_note(n))
            row.addWidget(remove)
            holder = QWidget()
            holder.setLayout(row)
            self.rows_box.addWidget(holder)
        if not entries:
            self.rows_box.addWidget(QLabel("None noted yet."))

    def set_aside_note(self, entry):
        if QMessageBox.question(self, "Malditorium", f'Set "{entry["name"]}" aside? Its files are moved, not '
                               "deleted - you can restore it from here anytime.") != QMessageBox.Yes:
            return
        try:
            self.kind["quarantine"](self.game, entry)
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        self.fill_rows()

    def restore_note(self, entry):
        try:
            self.kind["restore"](entry)
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        self.fill_rows()

    def save_note(self):
        try:
            self.kind["note"](self.record, self.name_field.text(), self.works_field.currentIndex() == 0,
                              self.note_field.text())
        except RuntimeError as error:
            QMessageBox.warning(self, "Malditorium", str(error))
            return
        core.save(self.state)
        self.name_field.clear()
        self.note_field.clear()
        self.fill_rows()

    def remove_note(self, name):
        entries = self.record.get(self.kind["record_key"], [])
        entry = next((e for e in entries if e["name"].lower() == name.strip().lower()), None)
        if entry and entry.get("quarantined_at"):
            QMessageBox.warning(self, "Malditorium", "Restore it first - removing this note would lose "
                                "track of where its files should go back to.")
            return
        self.kind["remove"](self.record, name)
        core.save(self.state)
        self.fill_rows()


class ScreenshotReview(QDialog):
    """Shows what the screenshot was read as, for the user to confirm, change or drop before anything is saved."""
    def __init__(self, parent, found, games, state, saved_picture=None, store=None):
        super().__init__(parent)
        self.found, self.games, self.state, self.saved_picture, self.store = found, games, state, saved_picture, store
        self.setWindowTitle("Confirm what the screenshot found")
        self.resize(640, 420)
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Nothing is saved until you press Save. Pick the right game for each date, or Ignore."))
        self.rows = []
        for entry in found:
            line = QHBoxLayout()
            line.addWidget(QLabel(entry["date"] + ("  [DLC]" if entry["dlc"] else "")))
            combo = QComboBox()
            combo.addItem("Ignore this line", None)
            for appid, game in games.items():
                combo.addItem(game["name"], appid)
            if entry["dlc"]:
                combo.addItem(f"DLC for: {entry['text'] or 'unknown game'} (kept as a note, not a purchase)", "dlc")
            if entry["appid"] and entry["appid"] in games:
                combo.setCurrentIndex(combo.findData(entry["appid"]))
            combo.setToolTip(f"Read from: {entry['line']!r}")
            line.addWidget(combo, 1)
            box.addLayout(line)
            self.rows.append((entry, combo))
        box.addStretch()
        save = QPushButton("Save the ones I kept")
        save.clicked.connect(self.save)
        box.addWidget(save)

    def save(self):
        ledger = core.load_ledger()
        kept = 0
        for entry, combo in self.rows:
            appid = combo.currentData()
            if not appid or appid == "dlc":
                continue
            game = self.games[appid]
            label = f"Screenshot ({game['store']} order/licenses page, reviewed by you)"
            # The shared ledger is matched by name during a plain Steam receipt scan, and that scan
            # deliberately skips GOG games (so a same-named Steam receipt can't misdate a GOG copy).
            # Keep that rule: only a Steam game's date goes into the shared ledger.
            if game["store"] == "Steam":
                old = ledger.get(core.words(game["name"]))
                if old and old[1] > entry["date"]:
                    continue
                ledger[core.words(game["name"])] = [game["name"], entry["date"], "licenses"]
            record = self.state.setdefault(appid, {})
            record.update(bought=entry["date"], bought_source=label)
            core.write_record(game, record)
            kept += 1
        core.save_ledger(ledger)
        core.save(self.state)
        QMessageBox.information(self, "Malditorium", f"Saved {kept} purchase date(s).")
        self.accept()


def play_shortcut(appid):
    game = next((g for g in core.scan() if g["appid"] == appid), None)
    record = core.load().get(appid, {})
    # A backup still plays after the game is uninstalled from Steam.
    if not game and record.get("play_from"):
        game = {"appid": appid, "dir": record["play_from"], "prefix": ""}
    try:
        if not game or not record.get("exe"):
            raise RuntimeError("Open malditorium and test this game first.")
        core.launch(game, record)
    except Exception as error:
        QMessageBox.warning(None, "Malditorium", str(error))
        return 1
    return 0


def main():
    env = core.clean_env()
    for name in ("LD_LIBRARY_PATH", "QT_PLUGIN_PATH"):
        if name not in env:
            os.environ.pop(name, None)
    app = QApplication(sys.argv)
    if len(sys.argv) == 3 and sys.argv[1] == "--play":
        return play_shortcut(sys.argv[2])
    theme.apply(app)
    window = Window()
    window.show()
    window.gamepad.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
