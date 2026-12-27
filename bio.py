"""The profile bio: paragraphs and pictures, kept in order. Saved as text with one marker per picture."""
import hashlib, json, re, shutil
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMimeData, Qt, QUrl
from PySide6.QtGui import QImage, QImageReader, QTextCursor, QTextDocument, QTextImageFormat
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QMessageBox, QPushButton, QTextEdit, QVBoxLayout, QWidget
import core

MARK = "\ufffc"
NAME = re.compile(r"[0-9a-f]{64}\.(png|jpg)")
MIME = "application/x-malditorium-bio"
TYPES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")


def folder(account_id):
    return core.DATA / "bio" / account_id


def forget(account_id):
    if re.fullmatch(r"[0-9a-f]{32}", account_id):
        shutil.rmtree(folder(account_id), ignore_errors=True)


def keep(account_id, image):
    """Shrink and re-save a picture (dropping camera and location data). Returns its file name."""
    if image.isNull():
        raise RuntimeError("That file could not be read as a picture.")
    if image.width() > 1280 or image.height() > 4000:
        image = image.scaled(1280, 4000, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    kind = "PNG" if image.hasAlphaChannel() else "JPG"
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, kind, 85 if kind == "JPG" else -1)
    raw = bytes(data)
    name = f"{hashlib.sha256(raw).hexdigest()}.{kind.lower()}"
    core.private()
    folder(account_id).mkdir(parents=True, exist_ok=True)
    (folder(account_id) / name).write_bytes(raw)
    return name


class Editor(QTextEdit):
    def __init__(self):
        super().__init__()
        self.account_id = ""
        self.setAcceptRichText(False)

    # what is in the box, as (text with markers, picture names)
    def parts(self, start=0, end=None):
        text, names = [], []
        document = self.document()
        end = document.characterCount() - 1 if end is None else end
        block = document.begin()
        while block.isValid():
            if block.blockNumber() and start < block.position() <= end:
                text.append("\n")
            for it in block:
                piece = it.fragment()
                low, high = max(start, piece.position()), min(end, piece.position() + piece.length())
                if low >= high:
                    continue
                words = piece.text()[low - piece.position():high - piece.position()]
                if piece.charFormat().isImageFormat():
                    names += [piece.charFormat().toImageFormat().name()] * len(words)
                text.append(words.replace("\u2028", "\n"))
            block = block.next()
        return "".join(text), names

    def put_picture(self, cursor, name):
        image = QImage(str(folder(self.account_id) / name))
        if image.isNull():
            cursor.insertText("[missing picture]")
            return
        self.document().addResource(QTextDocument.ImageResource, QUrl(name), image)
        shape = QTextImageFormat()
        shape.setName(name)
        width = min(image.width(), 600, max(200, self.viewport().width() - 30))
        shape.setWidth(width)
        shape.setHeight(image.height() * width / image.width())
        cursor.insertImage(shape)

    def put(self, cursor, text, names):
        pieces = text.split(MARK)
        for index, piece in enumerate(pieces):
            cursor.insertText(piece)
            if index < len(pieces) - 1 and index < len(names):
                self.put_picture(cursor, names[index])

    def load(self, account_id, text, names):
        self.account_id = account_id
        self.blockSignals(True)
        self.clear()
        self.put(QTextCursor(self.document()), text, names)
        self.document().clearUndoRedoStacks()
        self.blockSignals(False)

    def add_picture(self, image):
        """A new picture goes on its own line, and typing carries on below it."""
        name = keep(self.account_id, image)
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.removeSelectedText()
        if not cursor.atBlockStart():
            cursor.insertBlock()
        self.put_picture(cursor, name)
        cursor.insertBlock()
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def createMimeDataFromSelection(self):
        cursor = self.textCursor()
        text, names = self.parts(cursor.selectionStart(), cursor.selectionEnd())
        data = QMimeData()
        data.setText(text.replace(MARK, ""))
        data.setData(MIME, json.dumps([self.account_id, text, names]).encode())
        return data

    def canInsertFromMimeData(self, source):
        return source.hasUrls() or source.hasImage() or source.hasText() or source.hasFormat(MIME)

    def insertFromMimeData(self, source):
        # Only files on this computer are read; web links stay as text.
        files = [u.toLocalFile() for u in source.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(TYPES)]
        try:
            if source.hasFormat(MIME):
                account, text, names = json.loads(bytes(source.data(MIME)))
                if account == self.account_id and all(NAME.fullmatch(n) for n in names):
                    cursor = self.textCursor()
                    self.put(cursor, text, names)
                    self.setTextCursor(cursor)
                    return
            if files:
                for file in files:
                    reader = QImageReader(file)
                    reader.setAutoTransform(True)
                    self.add_picture(reader.read())
            elif source.hasImage():
                self.add_picture(QImage(source.imageData()))
            elif source.hasText():
                self.textCursor().insertText(source.text().replace(MARK, ""))
        except (RuntimeError, ValueError, OSError) as error:
            QMessageBox.warning(self, "Malditorium", str(error))


class BioPanel(QWidget):
    def __init__(self, changed):
        """changed(account_id, text, picture_names) is called after every edit."""
        super().__init__()
        self.changed, self.loaded = changed, None
        self.editor = Editor()
        self.editor.textChanged.connect(self.save)
        self.add = QPushButton("Add picture…")
        self.add.clicked.connect(lambda *_: self.pick())
        self.done = QPushButton("Save")
        self.done.clicked.connect(lambda *_: self.finish())
        self.edit = QPushButton("Edit bio")
        self.edit.clicked.connect(lambda *_: self.set_editing(True))
        row = QHBoxLayout()
        row.addStretch()
        for button in (self.add, self.done, self.edit):
            row.addWidget(button)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.editor, 1)
        box.addLayout(row)

    def open(self, account_id, text, names):
        if self.loaded == account_id:
            return
        self.loaded = account_id
        self.editor.load(account_id, text, names)
        self.set_editing(not text)

    def set_editing(self, on):
        editor = self.editor
        editor.setReadOnly(not on)
        editor.setFrameShape(QFrame.StyledPanel if on else QFrame.NoFrame)
        editor.setStyleSheet("" if on else "QTextEdit { border: none; background: transparent; }")
        editor.setPlaceholderText("Write whatever you want here. Drag pictures in." if on else "")
        self.add.setVisible(on)
        self.done.setVisible(on)
        self.edit.setVisible(not on)

    def save(self):
        if self.loaded:
            self.changed(self.loaded, *self.editor.parts())

    def finish(self):
        self.save()
        text, names = self.editor.parts()
        # Pictures taken out of the bio are removed from storage once it is saved.
        if folder(self.loaded).is_dir():
            for file in folder(self.loaded).iterdir():
                if file.name not in names:
                    file.unlink()
        self.set_editing(not text)

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add pictures", "", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(f) for f in files])
        if files:
            self.editor.insertFromMimeData(data)

    def toPlainText(self):
        return self.editor.parts()[0]

    def setPlainText(self, text):
        self.editor.setPlainText(text)
