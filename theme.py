"""Light, dark, or any background colour. Text colour is chosen to stay readable."""
import json
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QColorDialog, QMenu
import core

PRESETS = {"Midnight blue": "#141b33", "Forest": "#14261c", "Plum": "#2a1730", "Crimson": "#2e1216",
           "OLED black": "#000000", "Sand": "#efe6d2", "Mint": "#dff2e8", "Sakura": "#fbe4ec"}
FIXED = {"light": "#f0f0f0", "dark": "#222427"}
_original = None


def load():
    try:
        choice = json.loads((core.DATA / "theme.json").read_text())
        if choice["mode"] in ("system", "light", "dark") or (choice["mode"] == "custom" and QColor(choice["colour"]).isValid()):
            return choice
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"mode": "system"}


def save(choice):
    core.private()
    (core.DATA / "theme.json").write_text(json.dumps(choice))


def mix(a, b, amount):
    return QColor(*(round(x + (y - x) * amount) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def luminance(colour):
    parts = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in colour.getRgbF()[:3]]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def palette(background):
    back = QColor(background)
    black, white = QColor("#000000"), QColor("#ffffff")
    # whichever of black or white contrasts more with this background
    dark = 1.05 / (luminance(back) + 0.05) > (luminance(back) + 0.05) / 0.05
    text = QColor("#f2f2f2") if dark else QColor("#111111")
    base = mix(back, black, 0.25) if dark else mix(back, white, 0.6)
    button = mix(back, white, 0.09) if dark else mix(back, black, 0.05)
    result = QPalette()
    roles = QPalette
    for role, colour in ((roles.Window, back), (roles.WindowText, text), (roles.Base, base),
                         (roles.AlternateBase, button), (roles.Text, text), (roles.Button, button),
                         (roles.ButtonText, text), (roles.ToolTipBase, base), (roles.ToolTipText, text),
                         (roles.PlaceholderText, mix(text, back, 0.4)), (roles.Highlight, QColor("#2f6fb0")),
                         (roles.HighlightedText, white), (roles.Light, mix(button, white, 0.2)),
                         (roles.Mid, mix(button, black, 0.2)), (roles.Dark, mix(button, black, 0.4))):
        result.setColor(role, colour)
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        result.setColor(roles.Disabled, role, mix(text, back, 0.55))
    return result


def apply(app, choice=None):
    global _original
    if _original is None:
        _original = (app.style().name(), QPalette(app.palette()))
    choice = choice or load()
    if choice["mode"] == "system":
        app.setStyle(_original[0])
        app.setPalette(_original[1])
        return
    app.setStyle("Fusion")  # the one style that honours every colour
    app.setPalette(palette(FIXED.get(choice["mode"]) or choice["colour"]))


def menu(parent, app, changed):
    """The Appearance button's menu. changed() redraws anything painted by hand."""
    def use(choice):
        save(choice)
        apply(app, choice)
        changed()

    def pick():
        current = load().get("colour", "#222427")
        colour = QColorDialog.getColor(QColor(current), parent, "Background colour")
        if colour.isValid():
            use({"mode": "custom", "colour": colour.name()})

    result = QMenu(parent)
    for title, mode in (("Follow system", "system"), ("Light mode", "light"), ("Dark mode", "dark")):
        result.addAction(title, lambda m=mode: use({"mode": m}))
    result.addSeparator()
    for title, colour in PRESETS.items():
        result.addAction(title, lambda c=colour: use({"mode": "custom", "colour": c}))
    result.addSeparator()
    result.addAction("Custom colour…", pick)
    return result
