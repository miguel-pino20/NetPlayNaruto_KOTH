"""Poll a menu controller without opening a second window or grabbing the device."""
import ctypes as c
import sys
import time


def direction(x, y):
    if max(abs(x), abs(y)) < 17500:
        return None
    if abs(y) >= abs(x):
        return "up" if y < 0 else "down"
    return "left" if x < 0 else "right"


class MenuInput:
    """Wait for neutral on focus changes. Only vertical movement auto-repeats."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = "blocked"
        self.repeat_at = 0

    def step(self, key, now):
        if key is None:
            self.previous = None
        elif self.previous == "blocked":
            return None
        elif key != self.previous:
            self.previous = key
            self.repeat_at = now + .42
            return key
        elif key in ("up", "down") and now >= self.repeat_at:
            self.repeat_at = now + .13
            return key
        return None


def controller_layout(kind, vendor, name):
    # SDL_GameControllerType takes precedence over names from third-party pads.
    if kind in (1, 2):
        return "xbox"
    if kind in (3, 4, 7):
        return "playstation"
    if kind in (5, 11, 12, 13):
        return "switch"
    name = name.lower()
    if vendor == 0x054c or any(t in name for t in ("dualshock", "dualsense", "playstation", "ps4", "ps5")):
        return "playstation"
    if vendor == 0x057e or any(t in name for t in ("nintendo", "switch", "joy-con")):
        return "switch"
    if vendor == 0x045e or "xbox" in name:
        return "xbox"
    return "generic"


class XInput:
    @property
    def layout(self):
        return "xbox" if self.slot is not None else None

    class State(c.Structure):
        _fields_ = [("packet", c.c_uint32), ("buttons", c.c_uint16),
                    ("triggers", c.c_uint8 * 2), ("axes", c.c_int16 * 4)]

    def __init__(self):
        try:
            lib = c.WinDLL("xinput1_4")
        except OSError:
            lib = c.WinDLL("xinput9_1_0")
        self.read = lib.XInputGetState
        self.read.argtypes = [c.c_uint32, c.POINTER(self.State)]
        self.slot = None
        self.scan_at = 0

    def poll(self):
        state = self.State()
        if self.slot is None:
            if time.monotonic() < self.scan_at:
                return None
            self.scan_at = time.monotonic() + 1
            slots = range(4)
        else:
            slots = (self.slot,)
        for slot in slots:
            if self.read(slot, c.byref(state)) == 0:
                self.slot = slot
                for mask, key in ((0x20, "profile"), (0x10, "options"), (0x2000, "back"), (0x1000, "accept"), (1, "up"),
                                  (2, "down"), (4, "left"), (8, "right"), (0x8000, "social"), (0x4000, "refresh"),
                                  (0x100, "previous"), (0x200, "next")):
                    if state.buttons & mask:
                        return key
                return direction(state.axes[0], -state.axes[1])
        self.slot = None
        return None

    def close(self):
        self.slot = None


class SDLController:
    FLAGS = 0x2000  # SDL_INIT_GAMECONTROLLER

    def __init__(self, *, embedded=False, android=False):
        self.embedded = embedded
        library = "libSDL2.so" if android else "libSDL2-2.0.so.0"
        if sys.platform == "win32":
            from pathlib import Path
            if getattr(sys, "frozen", False):
                library = Path(sys._MEIPASS) / "SDL2.dll"
            else:
                import sdl2dll
                library = Path(sdl2dll.get_dllpath()) / "SDL2.dll"
        s = self.s = c.CDLL(str(library))
        self.layout = None
        for name, result in (("GetType", c.c_int), ("GetVendor", c.c_uint16), ("Name", c.c_char_p)):
            func = getattr(s, "SDL_GameController" + name, None)
            if func:
                func.argtypes = [c.c_void_p]
                func.restype = result
        # The same physical south/east pair on all three layouts.
        s.SDL_SetHintWithPriority(b"SDL_GAMECONTROLLER_USE_BUTTON_LABELS", b"0", 2)
        s.SDL_GameControllerOpen.restype = c.c_void_p
        for name in ("GetAttached", "Close"):
            getattr(s, "SDL_GameController" + name).argtypes = [c.c_void_p]
        for name in ("GetAxis", "GetButton"):
            getattr(s, "SDL_GameController" + name).argtypes = [c.c_void_p, c.c_int]
        s.SDL_GameControllerGetAxis.restype = c.c_int16
        s.SDL_GameControllerGetButton.restype = c.c_uint8
        if s.SDL_InitSubSystem(self.FLAGS):
            raise OSError("SDL controller initialization failed")
        if not embedded:
            s.SDL_GameControllerEventState(0)
            s.SDL_JoystickEventState(0)
        self.pads = {}
        self.active = None
        self.scan_at = 0

    def _scan(self):
        s = self.s
        for index in range(s.SDL_NumJoysticks()):
            instance = s.SDL_JoystickGetDeviceInstanceID(index)
            if instance < 0 or instance in self.pads or not s.SDL_IsGameController(index):
                continue
            pad = s.SDL_GameControllerOpen(index)
            if pad:
                kind = getattr(s, "SDL_GameControllerGetType", lambda _: 0)(pad)
                vendor = getattr(s, "SDL_GameControllerGetVendor", lambda _: 0)(pad)
                name = s.SDL_GameControllerName(pad) or b""
                self.pads[instance] = pad, controller_layout(kind, vendor, name.decode(errors="replace"))

    def poll(self):
        s = self.s
        now = time.monotonic()
        if not self.pads and now < self.scan_at:
            return None
        if not getattr(self, "embedded", False):
            s.SDL_PumpEvents()
        s.SDL_GameControllerUpdate()
        if now >= self.scan_at:
            self.scan_at = now + 1
            self._scan()
        for instance, (pad, layout) in list(self.pads.items()):
            if not s.SDL_GameControllerGetAttached(pad):
                s.SDL_GameControllerClose(pad)
                del self.pads[instance]
                if instance == self.active:
                    self.active = self.layout = None
                continue
            key = self._read(pad)
            if key:
                self.active, self.layout = instance, layout
                return key
        return None

    def _read(self, pad):
        s = self.s
        for button, key in ((4, "profile"), (6, "options"), (1, "back"), (0, "accept"), (11, "up"), (12, "down"),
                            (13, "left"), (14, "right"), (3, "social"), (2, "refresh"),
                            (9, "previous"), (10, "next")):
            if s.SDL_GameControllerGetButton(pad, button):
                return key
        return direction(s.SDL_GameControllerGetAxis(pad, 0),
                         s.SDL_GameControllerGetAxis(pad, 1))

    def close(self):
        for pad, _ in self.pads.values():
            self.s.SDL_GameControllerClose(pad)
        self.pads.clear()
        self.active = None
        self.layout = None
        self.s.SDL_QuitSubSystem(self.FLAGS)


def open_controller():
    try:
        return SDLController()
    except (ImportError, OSError, AttributeError):
        if sys.platform != "win32":
            return None
    try:
        return XInput()
    except (OSError, AttributeError):
        return None
