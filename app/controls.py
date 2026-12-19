import ctypes as C
import fcntl
import os
from pathlib import Path
import struct
import time


class DualSense:
    """Read only the Sony gamepad node, including devices connected after login."""
    event = struct.Struct("@llHHi")

    def __init__(self):
        self.fd = None
        self.path = None
        self.scan_at = 0
        self.axes = [0., 0.]
        self.right_axes = [0., 0.]
        self.ranges = {}
        self.direction = None
        self.repeat_at = 0.

    def scan(self):
        word, bit = divmod(304, struct.calcsize("@L") * 8)  # BTN_SOUTH identifies the gamepad.
        for node in Path("/sys/class/input").glob("event*"):
            try:
                dev = node / "device"
                if (dev / "id/vendor").read_text().strip() != "054c":
                    continue
                # sysfs prints the most significant word first, without leading zeroes.
                keys = (dev / "capabilities/key").read_text().split()
                if len(keys) <= word or not (int(keys[-1-word], 16) & (1 << bit)):
                    continue
                self.path = Path("/dev/input") / node.name
                self.fd = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK)
                for code in (0, 1, 3, 4):  # ABS_X/Y and ABS_RX/RY
                    try:
                        value, low, high, *_ = struct.unpack("6i", fcntl.ioctl(self.fd, 0x80184540+code, bytes(24)))
                    except OSError:
                        continue
                    if high > low:
                        self.ranges[code] = (low, high)
                        self.set_axis(code, value)
                break
            except OSError:
                self.disconnect()

    def disconnect(self):
        if self.fd is not None:
            os.close(self.fd)
        self.fd = None
        self.axes = [0., 0.]
        self.right_axes = [0., 0.]
        self.ranges.clear()
        self.direction = None

    def set_axis(self, code, value):
        low, high = self.ranges[code]
        normalized = max(-1., min(1., 2 * (value-low) / (high-low) - 1))
        if code in (0, 1):
            self.axes[code] = normalized
        else:
            self.right_axes[code-3] = normalized

    def stick_navigation(self, actions, now):
        x, y = self.axes
        # Favour the current axis near a diagonal so a held stick stays on one row.
        bias = 0.
        if self.direction in ("left", "right"):
            bias = .12
        elif self.direction in ("up", "down"):
            bias = -.12
        if abs(x) + bias >= abs(y):
            direction, strength = ("right" if x > 0 else "left"), abs(x)
        else:
            direction, strength = ("down" if y > 0 else "up"), abs(y)
        if max(abs(x), abs(y)) < .32:
            self.direction = None
        elif direction != self.direction and strength >= .55:
            self.direction = direction
            self.repeat_at = now + .45
            actions.append(direction)
        elif direction == self.direction and strength >= .32 and now >= self.repeat_at:
            self.repeat_at = now + .18
            actions.append(direction)

    def poll(self, navigate=False):
        now = time.monotonic()
        if not navigate:
            self.direction = None
        if self.fd is None and time.monotonic() >= self.scan_at:
            self.scan_at = time.monotonic() + 2
            self.scan()
        if self.fd is None:
            return []
        actions = []
        try:
            data = os.read(self.fd, self.event.size * 80)
            if not data:
                self.disconnect()
            for _, _, kind, code, val in self.event.iter_unpack(data):
                if kind == 1 and val == 1:
                    key = {304:"select",305:"back",315:"home",316:"ps",317:"keyboard",307:"play",
                           310:"prev",311:"next",308:"skip",314:"subs",
                           544:"up",545:"down",546:"left",547:"right"}.get(code)
                    if key:
                        actions.append(key)
                elif kind == 3 and code in (16,17) and val:
                    actions.append((("left","right") if code==16 else ("up","down"))[val>0])
                elif kind == 3 and code in self.ranges:
                    self.set_axis(code, val)
                elif kind == 0 and code == 0 and navigate:
                    # Process complete reports so a quick flick between two polls is kept.
                    self.stick_navigation(actions, now)
        except BlockingIOError:
            pass
        except OSError:
            self.disconnect()
        if navigate and self.fd is not None:
            self.stick_navigation(actions, now)
        return actions


class RequestCookie(C.Structure):
    _fields_ = [("sequence", C.c_uint)]


class KeyEvent(C.Structure):
    _fields_ = [
        ("type", C.c_int), ("serial", C.c_ulong), ("send_event", C.c_int),
        ("display", C.c_void_p), ("window", C.c_ulong), ("root", C.c_ulong),
        ("subwindow", C.c_ulong), ("time", C.c_ulong), ("x", C.c_int), ("y", C.c_int),
        ("x_root", C.c_int), ("y_root", C.c_int), ("state", C.c_uint), ("keycode", C.c_uint),
    ]


class DesktopInput:
    lock_masks = (0, 2, 16, 18)  # Caps Lock and Num Lock
    shortcuts = (("h", 8, "home"), ("k", 8, "keyboard"), ("Menu", 0, "keyboard"),
                 ("XF86Keyboard", 0, "keyboard"), ("F2", 0, "keyboard"))
    keyboard_keys = (("Up", 0, "up"), ("Down", 0, "down"), ("Left", 0, "left"),
                     ("Right", 0, "right"), ("Return", 0, "select"), ("KP_Enter", 0, "select"),
                     ("Escape", 0, "back"), ("XF86Back", 0, "back"))

    def __init__(self):
        self.x = C.CDLL("libX11.so.6")
        self.test = C.CDLL("libXtst.so.6")
        self.x.XOpenDisplay.argtypes = [C.c_char_p]
        self.x.XOpenDisplay.restype = C.c_void_p
        self.display = C.c_void_p(self.x.XOpenDisplay(None))
        self.x.XStringToKeysym.argtypes = [C.c_char_p]
        self.x.XStringToKeysym.restype = C.c_ulong
        self.x.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]
        self.x.XKeysymToKeycode.restype = C.c_uint
        self.x.XkbKeycodeToKeysym.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_int]
        self.x.XkbKeycodeToKeysym.restype = C.c_ulong
        bridge = C.CDLL("libX11-xcb.so.1")
        bridge.XGetXCBConnection.argtypes = [C.c_void_p]
        bridge.XGetXCBConnection.restype = C.c_void_p
        self.connection = bridge.XGetXCBConnection(self.display)
        self.xcb = C.CDLL("libxcb.so.1")
        self.xcb.xcb_grab_key_checked.argtypes = [C.c_void_p, C.c_uint8, C.c_uint32, C.c_uint16,
                                                  C.c_uint8, C.c_uint8, C.c_uint8]
        self.xcb.xcb_grab_key_checked.restype = RequestCookie
        self.xcb.xcb_ungrab_key_checked.argtypes = [C.c_void_p, C.c_uint8, C.c_uint32, C.c_uint16]
        self.xcb.xcb_ungrab_key_checked.restype = RequestCookie
        self.xcb.xcb_request_check.argtypes = [C.c_void_p, RequestCookie]
        self.xcb.xcb_request_check.restype = C.c_void_p
        self.libc = C.CDLL(None)
        self.libc.free.argtypes = [C.c_void_p]

    def code(self, name):
        return self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(name.encode()))

    def bind(self, window_id, keys, enabled=True):
        for name, modifiers, _ in keys:
            code = self.code(name)
            if not code:
                continue
            for locks in self.lock_masks:
                if enabled:
                    cookie = self.xcb.xcb_grab_key_checked(self.connection, 0, window_id,
                                                           modifiers | locks, code, 1, 1)
                else:
                    cookie = self.xcb.xcb_ungrab_key_checked(self.connection, code, window_id, modifiers | locks)
                error = self.xcb.xcb_request_check(self.connection, cookie)
                if error:
                    self.libc.free(error)

    def grabbed_actions(self):
        event = (C.c_long * 24)()
        actions = []
        if not self.x.XPending(self.display):
            return actions
        bindings = {(self.code(name), modifiers): action
                    for name, modifiers, action in self.shortcuts + self.keyboard_keys}
        while self.x.XPending(self.display):
            self.x.XNextEvent(self.display, C.byref(event))
            key = C.cast(event, C.POINTER(KeyEvent)).contents
            if key.type == 2:  # KeyPress
                action = bindings.get((key.keycode, key.state & 0xff & ~18))
                if action:
                    actions.append(action)
        return actions

    def character(self, char, caps_lock=False):
        keysym = ord(char)  # The on-screen layout uses printable ASCII.
        code = self.x.XKeysymToKeycode(self.display, keysym)
        for level in (0, 1):
            if code and self.x.XkbKeycodeToKeysym(self.display, code, 0, level) == keysym:
                self.emit_key(code, shift=(level == 1) ^ (caps_lock and char.isalpha()))
                return

    def key(self, name, shift=False):
        self.emit_key(self.code(name), shift)

    def emit_key(self, key, shift=False):
        if not key:
            return
        modifier = self.code("Shift_L")
        emit = self.test.XTestFakeKeyEvent
        if shift:
            emit(self.display, modifier, 1, 0)
        emit(self.display, key, 1, 0)
        emit(self.display, key, 0, 0)
        if shift:
            emit(self.display, modifier, 0, 0)
        self.x.XFlush(self.display)

    def click(self):
        for down in (1,0):
            self.test.XTestFakeButtonEvent(self.display, 1, down, 0)
        self.x.XFlush(self.display)
