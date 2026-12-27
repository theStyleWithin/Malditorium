"""The All games view: every store in one place, with search, sorting and favourites."""
import time
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget
import core


def duration(seconds):
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def when(stamp):
    return time.strftime("%Y-%m-%d", time.localtime(stamp)) if stamp else "never"


def arrange(games, state, search="", order="Name", favourites=False, show_hidden=False):
    found = [g for g in games if search.casefold() in g["name"].casefold()
             and (not favourites or state.get(g["appid"], {}).get("favourite"))
             and (show_hidden or not state.get(g["appid"], {}).get("hidden"))]
    found.sort(key=lambda g: g["name"].casefold())
    key = {"Recently played": "last_played", "Most played": "seconds"}.get(order)
    if key:
        found.sort(key=lambda g: state.get(g["appid"], {}).get(key, 0), reverse=True)
    return found


SIZES = {"Small": (90, 135), "Medium": (120, 180), "Large": (160, 240), "Extra large": (210, 315)}


def art(game, size=SIZES["Medium"], record=None):
    width, height = size
    pixmap = QPixmap(core.cover(game, record) or "")
    if not pixmap.isNull():
        return pixmap.scaled(width, height, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(0, 0, width, height)
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#3b4252"))
    painter = QPainter(pixmap)
    font = QFont()
    font.setPixelSize(max(11, round(height / 12)))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor("#eceff4"))
    painter.drawText(pixmap.rect().adjusted(8, 8, -8, -8), Qt.AlignCenter | Qt.TextWordWrap, game["name"])
    painter.end()
    return pixmap


class AllGames(QWidget):
    def __init__(self, changed):
        """changed() asks the main window to fill the lists again."""
        super().__init__()
        self.search, self.order, self.view = QLineEdit(), QComboBox(), QComboBox()
        self.search.setPlaceholderText("Search all games")
        self.order.addItems(["Name", "Recently played", "Most played"])
        self.view.addItems(["Covers", "List"])
        self.favourites = QCheckBox("Favourites only")
        self.show_hidden = QCheckBox("Show hidden")
        self.show_hidden.setToolTip("Games you removed from the list - still owned, still in your "
                                    "Ownership record, just out of the way because Steam-free play "
                                    "didn't work out for them")
        self.size = QComboBox()
        self.size.addItems(SIZES)
        self.size.setCurrentText("Medium")
        self.size.setToolTip("Cover size")
        self.list = QListWidget()
        row = QHBoxLayout()
        row.addWidget(self.search, 1)
        for widget in (self.order, self.view, self.size, self.favourites, self.show_hidden):
            row.addWidget(widget)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addLayout(row)
        box.addWidget(self.list, 1)
        self.search.textChanged.connect(lambda *_: changed())
        self.order.currentIndexChanged.connect(lambda *_: changed())
        self.view.currentIndexChanged.connect(lambda *_: changed())
        self.size.currentIndexChanged.connect(lambda *_: changed())
        self.favourites.toggled.connect(lambda *_: changed())
        self.show_hidden.toggled.connect(lambda *_: changed())

    def fill(self, games, state, keep=None):
        covers = self.view.currentText() == "Covers"
        width, height = SIZES[self.size.currentText()]
        self.list.clear()
        self.list.setViewMode(QListWidget.IconMode if covers else QListWidget.ListMode)
        self.list.setMovement(QListWidget.Static)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setWordWrap(True)
        self.list.setSpacing(10 if covers else 0)
        self.list.setIconSize(QSize(width, height) if covers else QSize(24, 36))
        for game in arrange(games, state, self.search.text(), self.order.currentText(),
                           self.favourites.isChecked(), self.show_hidden.isChecked()):
            record = state.get(game["appid"], {})
            mark = "🚫 " if record.get("hidden") else ("★ " if record.get("favourite") else "")
            text = mark + game["name"]
            if not covers:
                text += f"   ({game['store']}, {duration(record.get('seconds', 0))}, last played {when(record.get('last_played'))})"
            item = QListWidgetItem(QIcon(art(game, (width, height), record)), text)
            item.setData(Qt.UserRole, game["appid"])
            item.setToolTip("Removed from the list - right-click to add it back" if record.get("hidden")
                           else f"{game['store']} game")
            if covers:
                item.setSizeHint(QSize(width + 30, height + 50))
            self.list.addItem(item)
            if game["appid"] == keep:
                self.list.setCurrentItem(item)
