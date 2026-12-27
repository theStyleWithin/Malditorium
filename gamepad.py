"""Optional controller support. Translates a connected gamepad's buttons, d-pad and left stick into
the same keyboard navigation this app already understands: Up/Down/Left/Right move between games
and buttons, A confirms (Enter), B goes back or closes a dialog (Escape), and the shoulder buttons
cycle the top tabs (Tab/Shift+Tab). Typing (search, dates, account names) still needs a keyboard -
no on-screen keyboard here. Needs the evdev package and read access to /dev/input; with either
missing, controller support is simply off, same as tesseract or umu-launcher being absent."""
from PySide6.QtCore import QCoreApplication, QEvent, QThread, Qt, Signal
from PySide6.QtGui import QKeyEvent

try:
    import evdev
    from evdev import ecodes
except ImportError:
    evdev = None

BUTTONS = {
    "BTN_SOUTH": Qt.Key_Return, "BTN_A": Qt.Key_Return,
    "BTN_EAST": Qt.Key_Escape, "BTN_B": Qt.Key_Escape,
    "BTN_TL": Qt.Key_Backtab, "BTN_TR": Qt.Key_Tab,
}
HAT_KEYS = {(0, -1): Qt.Key_Up, (0, 1): Qt.Key_Down, (-1, 0): Qt.Key_Left, (1, 0): Qt.Key_Right}
AXIS_KEYS = {("ABS_X", -1): Qt.Key_Left, ("ABS_X", 1): Qt.Key_Right,
             ("ABS_Y", -1): Qt.Key_Up, ("ABS_Y", 1): Qt.Key_Down}
STICK_DEADZONE = 12000  # out of a typical 16-bit axis range, so resting drift never sends a key


def key_for_button(code_name):
    """The Qt key a controller button maps to, or None if this app doesn't use that button."""
    return BUTTONS.get(code_name)


def key_for_hat(x, y):
    """The Qt key a d-pad position maps to, or None if it's back at rest (0, 0)."""
    return HAT_KEYS.get((x, y))


def key_for_axis(code_name, direction):
    """The Qt key a stick axis maps to for a push in this direction (-1 or 1), or None."""
    return AXIS_KEYS.get((code_name, direction))


def axis_direction(value):
    """-1, 1 or None for a raw stick value, with a dead zone so resting drift sends nothing."""
    if value <= -STICK_DEADZONE:
        return -1
    if value >= STICK_DEADZONE:
        return 1
    return None


def send_key(window, key, press):
    """Posts a synthetic key press (or release) to whatever has focus, same as a real keyboard key."""
    app = QCoreApplication.instance()
    if not app:
        return
    target = app.focusWidget() or window
    event = QKeyEvent(QEvent.KeyPress if press else QEvent.KeyRelease, key, Qt.NoModifier)
    QCoreApplication.postEvent(target, event)


def button_name(code):
    """The evdev name for a key/button code, e.g. "BTN_SOUTH". A code can have more than one name
    (aliases); the first one is good enough here."""
    name = ecodes.keys.get(code, "")
    return name[0] if isinstance(name, list) else name


def find_gamepad():
    """The first connected device with the usual face buttons, or None if nothing looks like one."""
    if not evdev:
        return None
    for path in evdev.list_devices():
        try:
            device = evdev.InputDevice(path)
        except OSError:
            continue
        caps = device.capabilities().get(ecodes.EV_KEY, [])
        if ecodes.BTN_SOUTH in caps or ecodes.BTN_GAMEPAD in caps:
            return device
        device.close()
    return None


class GamepadThread(QThread):
    """Watches for a controller and, once one shows up, turns its input into key events for as
    long as this app runs. If it's unplugged, goes back to watching rather than giving up."""
    found = Signal(str)

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.stopping = False
        self.axis_state = {}

    def run(self):
        if not evdev:
            return
        while not self.stopping:
            device = find_gamepad()
            if not device:
                self.msleep(2000)
                continue
            self.found.emit(device.name)
            try:
                self.read(device)
            except OSError:
                pass  # unplugged mid-use; go back to watching for one
            finally:
                device.close()

    def read(self, device):
        for event in device.read_loop():
            if self.stopping:
                return
            if event.type == ecodes.EV_KEY:
                key = key_for_button(button_name(event.code))
                if key and event.value in (0, 1):
                    send_key(self.window, key, event.value == 1)
            elif event.type == ecodes.EV_ABS and event.code == ecodes.ABS_HAT0X:
                self.hat(device, event.code, event.value)
            elif event.type == ecodes.EV_ABS and event.code == ecodes.ABS_HAT0Y:
                self.hat(device, event.code, event.value)
            elif event.type == ecodes.EV_ABS and event.code in (ecodes.ABS_X, ecodes.ABS_Y):
                self.axis(event.code, event.value)

    def hat(self, device, code, value):
        x = value if code == ecodes.ABS_HAT0X else device.absinfo(ecodes.ABS_HAT0X).value
        y = value if code == ecodes.ABS_HAT0Y else device.absinfo(ecodes.ABS_HAT0Y).value
        key = key_for_hat(x, y)
        if key:
            send_key(self.window, key, True)
            send_key(self.window, key, False)

    def axis(self, code, value):
        name = "ABS_X" if code == ecodes.ABS_X else "ABS_Y"
        direction = axis_direction(value)
        if self.axis_state.get(name) == direction:
            return
        self.axis_state[name] = direction
        if direction is not None:
            key = key_for_axis(name, direction)
            if key:
                send_key(self.window, key, True)
                send_key(self.window, key, False)

    def stop(self):
        self.stopping = True
