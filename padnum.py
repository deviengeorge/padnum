#!/usr/bin/python3
"""padnum: your laptop touchpad as a numpad with volume/brightness sliders.
Hold the hold key to use it, release to hide. `padnum` opens settings, `padnum --daemon` waits hidden."""
import fcntl, glob, json, math, os, re, shutil, struct, subprocess, sys

APP_ID = "io.github.deviengeorge.padnum"
OPTIONS = [("volume", "Volume slider"), ("brightness", "Brightness slider"),
           ("backspace", "Backspace key"), ("minus", "Minus key"), ("plus", "Plus key")]
SLIDERS = ("volume", "brightness")
SIDE = ("backspace", "minus", "plus")
FACE = {"backspace": "⌫", "minus": "-", "plus": "+"}
# hold_key name: (label, evdev keycode)
HOLD_KEYS = {"caps-lock": ("Caps Lock", 58), "right-ctrl": ("Right Ctrl", 97), "left-ctrl": ("Left Ctrl", 29),
             "left-alt": ("Left Alt", 56), "off": ("Off", None)}
CAPS = 58  # remappers such as keyd only report Caps on release, so its state is polled
DEFAULTS = {**{name: True for name, _ in OPTIONS},
            "hold_key": "caps-lock", "hold_ms": 250, "accent": "#f5a83b",
            "bottom_margin": 60, "touchpad": "auto", "typer": "auto"}
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "padnum", "config.json")
SLIDER_W = 0.15  # width of each slider, fraction of pad


def valid(name, value):
    if type(value) is not type(DEFAULTS[name]):
        return False
    if name == "hold_key":
        return value in HOLD_KEYS
    if name == "typer":
        return value in ("auto", "wtype", "xdotool", "uinput")
    if name == "accent":
        return bool(re.fullmatch("#[0-9a-fA-F]{6}", value))
    if name in ("hold_ms", "bottom_margin"):
        return 0 <= value <= 5000
    return True


def load_conf(path=CONF):
    conf = dict(DEFAULTS)
    try:
        with open(path) as f:
            saved = json.load(f)
        conf.update({k: v for k, v in saved.items() if k in DEFAULTS and valid(k, v)})
    except FileNotFoundError:
        pass
    except (OSError, ValueError, AttributeError) as e:
        print(f"padnum: ignoring bad config {path}: {e}", file=sys.stderr)
    return conf


def save_conf(conf, path=CONF):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(conf, f, indent=2)
        f.write("\n")


def session(env):
    """-> (gdk backend, typing tool) for this desktop."""
    if env.get("XDG_SESSION_TYPE") != "wayland" and not env.get("WAYLAND_DISPLAY"):
        return "x11", "xdotool"
    desktop = env.get("XDG_CURRENT_DESKTOP", "").upper()
    if "GNOME" in desktop:
        return "x11", "uinput"  # no layer-shell: overlay goes through XWayland
    if "KDE" in desktop:
        return "wayland", "uinput"  # no virtual-keyboard protocol
    return "wayland", "wtype"


def layout(conf):
    """Enabled controls as {id: (x, y, w, h)}, normalised to the pad. Numpad is always there."""
    rects, x = {}, 0.0
    for name in SLIDERS:
        if conf[name]:
            rects[name] = (x, 0, SLIDER_W, 1)
            x += SLIDER_W
    side = [k for k in SIDE if conf[k]]
    w = (1 - x) / (4 if side else 3)
    for r, row in enumerate((("7", "8", "9"), ("4", "5", "6"), ("1", "2", "3"), ("0", "."))):
        for c, key in enumerate(row):
            span = 2 if key == "0" else 1
            rects[key] = (x + (c + (key == ".")) * w, r / 4, span * w, 1 / 4)
    for i, key in enumerate(side):  # remaining side keys stretch to fill the column
        rects[key] = (x + 3 * w, i / len(side), w, 1 / len(side))
    return rects


def zone(x, y, conf):
    x, y = min(max(x, 0), .999), min(max(y, 0), .999)
    for name, (rx, ry, rw, rh) in layout(conf).items():
        if rx <= x < rx + rw + 1e-9 and ry <= y < ry + rh + 1e-9:
            return name


def level(y):
    return round(min(max((0.92 - y) / 0.84, 0), 1) * 100)  # 8% dead margin top/bottom


BACKEND, TYPER = session(os.environ)
os.environ["GDK_BACKEND"] = os.environ.get("PADNUM_BACKEND", BACKEND)
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
import cairo
from gi.repository import Gio, GLib, Gtk, Gdk, Pango, PangoCairo
try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):
    GtkLayerShell = None  # X11-only systems

EVIOCGRAB = 0x40044590
EVIOCGKEY = 0x80604518  # 96-byte key bitmap
EVIOCGABS = 0x80184540
BTN_TOUCH = 0x14a
EVENT = struct.Struct("llHHi")
W, H, HEAD, PAD = 480, 288, 42, 9
TOTAL_W, TOTAL_H = W + 2 * PAD, HEAD + H + PAD
# evdev keycodes used by the uinput typer
UINPUT_KEYS = {**{str(n): n + 1 for n in range(1, 10)}, "0": 11, ".": 52, "backspace": 14, "minus": 74, "plus": 78}


def make_uinput():
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    fcntl.ioctl(fd, 0x40045564, 1)  # UI_SET_EVBIT EV_KEY
    for code in UINPUT_KEYS.values():
        fcntl.ioctl(fd, 0x40045565, code)  # UI_SET_KEYBIT
    fcntl.ioctl(fd, 0x405C5503, struct.pack("4H80sI", 3, 0x1209, 0x0001, 1, b"padnum keys", 0))  # UI_DEV_SETUP
    fcntl.ioctl(fd, 0x5501)  # UI_DEV_CREATE
    return fd


def type_command(tool, key):
    if tool == "wtype":
        return ["wtype", "-k", "BackSpace"] if key == "backspace" else ["wtype", "--", FACE.get(key, key)]
    if key == "backspace":
        return ["xdotool", "key", "--clearmodifiers", "BackSpace"]
    return ["xdotool", "type", "--clearmodifiers", "--", FACE.get(key, key)]


def volume_get():
    if shutil.which("wpctl"):
        return round(float(subprocess.check_output(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], text=True).split()[1]) * 100)
    out = subprocess.check_output(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], text=True)
    return int(re.search(r"(\d+)%", out).group(1))


def slider_command(which, pct):
    if which == "brightness":
        return ["brightnessctl", "-q", "set", f"{pct}%"]
    if shutil.which("wpctl"):
        return ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{pct}%"]
    return ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"]


def find_keyboards():
    """Every device that has letter keys (includes keyd's virtual keyboard)."""
    found = []
    for caps in glob.glob("/sys/class/input/event*/device/capabilities/key"):
        with open(caps) as f:
            bits = int("".join(w.rjust(16, "0") for w in f.read().split()), 16)
        if bits >> 30 & 1:  # KEY_A
            found.append("/dev/input/" + caps.split("/")[4])
    return found


def find_touchpad(wanted="auto"):
    if wanted != "auto":
        return wanted
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        with open(path) as f:
            if "touchpad" in f.read().lower():
                return "/dev/input/" + path.split("/")[4]
    sys.exit("padnum: no touchpad found; set \"touchpad\" to /dev/input/eventN in " + CONF)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        self.conf = load_conf()
        self.settings = False
        self.on = self.grabbed = self.held = False
        self.timer = None
        self.caps = False
        self.x = self.y = 0.0
        self.down = False
        self.start = self.hot = None
        self.levels = dict.fromkeys(SLIDERS, 0)
        self.uinput = None

    def do_command_line(self, line):
        args = line.get_arguments()[1:]
        first = self.win is None
        if first:
            self.build()
        if "--daemon" not in args:  # daemon stays hidden until the hold key
            self.show_settings()
        return 0

    def show_settings(self):
        self.set_on(False)  # settings are clicked with the pointer
        self.settings = True
        self.win.show_all()
        self.area.queue_draw()

    def hide(self):
        self.set_on(False)
        self.settings = False
        self.win.hide()  # stay resident so the hold key keeps working

    def build(self):
        GLib.timeout_add(100, self.poll_caps)
        try:
            self.fd = os.open(find_touchpad(self.conf["touchpad"]), os.O_RDONLY | os.O_NONBLOCK)
        except PermissionError:
            sys.exit("padnum: cannot read the touchpad. Add yourself to the 'input' group, then log in again.")
        self.typer = TYPER if self.conf["typer"] == "auto" else self.conf["typer"]
        if self.typer == "uinput":
            self.uinput = make_uinput()
        self.range = []
        for axis in (0, 1):
            info = struct.unpack("6i", fcntl.ioctl(self.fd, EVIOCGABS + axis, bytes(24)))
            self.range.append((info[1], info[2] - info[1]))
        self.read_levels()
        layered = bool(GtkLayerShell) and os.environ["GDK_BACKEND"] == "wayland" and GtkLayerShell.is_supported()
        # without layer-shell use an override-redirect popup: on top, never focused
        self.win = win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL if layered else Gtk.WindowType.POPUP)
        if layered:
            GtkLayerShell.init_for_window(win)
            GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_margin(win, GtkLayerShell.Edge.BOTTOM, self.conf["bottom_margin"])
            # never take keyboard focus, so typed digits go to the app underneath
            GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
        else:
            display = Gdk.Display.get_default()
            screen = (display.get_primary_monitor() or display.get_monitor(0)).get_geometry()
            win.move(screen.x + (screen.width - TOTAL_W) // 2,
                     screen.y + screen.height - TOTAL_H - self.conf["bottom_margin"])
        self.add_window(win)
        visual = win.get_screen().get_rgba_visual()
        if visual:
            win.set_visual(visual)
        win.set_app_paintable(True)
        self.area = area = Gtk.DrawingArea()
        area.set_size_request(TOTAL_W, TOTAL_H)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        area.connect("draw", self.draw)
        area.connect("button-press-event", self.mouse_press)
        win.add(area)
        GLib.io_add_watch(self.fd, GLib.IO_IN, self.read_pad)
        self.keyboards = []
        for path in find_keyboards():  # read only, never grabbed
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError as e:
                print("cannot watch", path, e, file=sys.stderr)
                continue
            self.keyboards.append(fd)
            GLib.io_add_watch(fd, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.read_keys)

    def read_levels(self):
        try:
            self.levels["volume"] = min(volume_get(), 100)
        except (OSError, subprocess.CalledProcessError, ValueError, IndexError, AttributeError) as e:
            print("cannot read volume:", e, file=sys.stderr)
        try:
            out = subprocess.check_output(["brightnessctl", "-m"], text=True)
            self.levels["brightness"] = int(out.split(",")[3].rstrip("%"))
        except (OSError, subprocess.CalledProcessError, ValueError, IndexError) as e:
            print("cannot read brightness:", e, file=sys.stderr)

    # --- on/off ---
    def set_on(self, on):
        if on:
            self.settings = False
            self.area.queue_draw()
        if on == self.on:
            return
        self.on = on
        self.down = False
        self.start = self.hot = None
        if on:
            self.read_levels()
            if self.grab():
                GLib.timeout_add(100, self.grab)
        else:
            self.held = False
            if self.grabbed:
                fcntl.ioctl(self.fd, EVIOCGRAB, 0)
                self.grabbed = False
        self.area.queue_draw()

    def grab(self):
        if not self.on or self.grabbed:
            return False
        keys = fcntl.ioctl(self.fd, EVIOCGKEY, bytes(96))
        if keys[BTN_TOUCH // 8] & (1 << BTN_TOUCH % 8):
            return True  # grabbing mid-touch leaves libinput stuck; retry after lift
        fcntl.ioctl(self.fd, EVIOCGRAB, 1)
        self.grabbed = True
        return False

    # --- input ---
    def read_pad(self, *_):
        while True:
            try:
                data = os.read(self.fd, EVENT.size * 64)
            except BlockingIOError:
                return True
            except OSError:
                sys.exit("padnum: touchpad disappeared")  # service restarts us
            for _s, _u, kind, code, value in EVENT.iter_unpack(data):
                if not self.on:
                    continue
                if kind == 3 and code in (0, 1):
                    lo, span = self.range[code]
                    setattr(self, "xy"[code], (value - lo) / span)
                elif kind == 1 and code == BTN_TOUCH:
                    self.down = bool(value)
                    if not value:
                        self.release()
                elif kind == 0 and self.down:
                    self.touch()

    def read_keys(self, fd, _cond):
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            return True
        except OSError:
            self.keyboards.remove(fd)
            os.close(fd)  # keyboard unplugged
            return False
        for _s, _u, kind, code, value in EVENT.iter_unpack(data):
            if kind != 1 or value == 2:  # not a key, or autorepeat
                continue
            code_wanted = HOLD_KEYS[self.conf["hold_key"]][1]
            if code != code_wanted:
                self.cancel_hold()  # another key: it was a shortcut
            elif code != CAPS:
                self.press() if value else self.release_hold()
        return True

    def press(self):
        self.cancel_hold()
        self.timer = GLib.timeout_add(self.conf["hold_ms"], self.hold_start)

    def release_hold(self):
        self.cancel_hold()
        if self.held:
            self.show_settings() if self.was_settings else self.hide()

    def poll_caps(self):
        down = HOLD_KEYS[self.conf["hold_key"]][1] == CAPS and self.is_down(CAPS)
        if down != self.caps:
            self.caps = down
            self.press() if down else self.release_hold()
        return True

    def cancel_hold(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None

    def is_down(self, code):
        # key state ioctl also works on the keyboard keyd has grabbed, where Caps is visible
        return any(fcntl.ioctl(fd, EVIOCGKEY, bytes(96))[code // 8] & (1 << code % 8) for fd in self.keyboards)

    def hold_start(self):
        self.timer = None
        if not self.on:
            self.was_settings = self.settings
            self.win.show_all()
            self.set_on(True)
            self.held = True
        return False

    def touch(self):
        here = zone(self.x, self.y, self.conf)
        if self.start is None:
            self.start = here
        if self.start in self.levels:  # slider keeps the finger until lift
            self.slide(self.start, level(self.y))
            here = self.start
        self.hot = here
        self.area.queue_draw()

    def release(self):
        key, same = self.start, self.start == self.hot
        self.start = self.hot = None
        if same and key and key not in self.levels:
            self.send(key)
        self.area.queue_draw()

    def send(self, key):
        if self.typer == "uinput":
            for value in (1, 0):
                os.write(self.uinput, EVENT.pack(0, 0, 1, UINPUT_KEYS[key], value) + EVENT.pack(0, 0, 0, 0, 0))
            return
        try:
            subprocess.run(type_command(self.typer, key), timeout=2)
        except (OSError, subprocess.TimeoutExpired) as e:
            print("cannot type:", e, file=sys.stderr)

    def slide(self, which, pct):
        if which == "brightness":
            pct = max(pct, 5)  # never black out the screen
        if pct == self.levels[which]:
            return
        self.levels[which] = pct
        try:
            subprocess.Popen(slider_command(which, pct))
        except OSError as e:
            print(f"cannot set {which}:", e, file=sys.stderr)

    def mouse_press(self, _w, e):  # settings only; the pad itself is driven by touch
        if not self.settings or e.button != 1 or e.type != Gdk.EventType.BUTTON_PRESS:
            return
        if e.y < HEAD:
            if e.x > TOTAL_W - 44:
                self.hide()
            return
        if not (PAD <= e.x < PAD + W and e.y < HEAD + H):
            return
        row = int((e.y - HEAD) / H * (len(OPTIONS) + 2))
        if row < len(OPTIONS):
            key = OPTIONS[row][0]
            self.conf[key] = not self.conf[key]
        elif row == len(OPTIONS):
            names = list(HOLD_KEYS)
            self.conf["hold_key"] = names[(names.index(self.conf["hold_key"]) + 1) % len(names)]
        else:
            return self.hide()
        save_conf(self.conf)
        self.area.queue_draw()

    # --- drawing: flat graphite, one accent used only for state ---
    def draw(self, _w, cr):
        bg, key, side = (.075, .075, .08), (.145, .145, .155), (.105, .105, .112)
        line, ink, dim = (.22, .22, .235), (.91, .90, .87), (.52, .51, .49)
        amber = tuple(int(self.conf["accent"][i:i + 2], 16) / 255 for i in (1, 3, 5))

        def rounded(x, y, w, h, r):
            r = min(r, w / 2, h / 2)
            cr.new_sub_path()
            for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                              (x + r, y + h - r, 90), (x + r, y + r, 180)):
                cr.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
            cr.close_path()

        def fill(x, y, w, h, r, color):
            rounded(x, y, w, h, r)
            cr.set_source_rgb(*color)
            cr.fill()

        def text(s, x, y, size=20, color=ink, bold=False, align=0.5):
            lay = PangoCairo.create_layout(cr)  # Pango does font fallback for symbols
            weight = "Medium " if bold else ""
            lay.set_font_description(Pango.FontDescription(f"Inter, Sans {weight}{size * 3 // 4}"))
            lay.set_text(s, -1)
            tw, th = lay.get_pixel_size()
            cr.set_source_rgb(*color)
            cr.move_to(x - tw * align, y - th / 2)
            PangoCairo.show_layout(cr, lay)

        def hairline(y):
            cr.set_source_rgb(*line)
            cr.rectangle(PAD, int(y), W, 1)
            cr.fill()

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        fill(0, 0, TOTAL_W, TOTAL_H, 14, bg)
        rounded(.5, .5, TOTAL_W - 1, TOTAL_H - 1, 14)
        cr.set_source_rgb(*(amber if self.on else line))
        cr.set_line_width(1)
        cr.stroke()

        mid = HEAD / 2
        cr.set_source_rgb(*(amber if self.on else dim))
        cr.arc(PAD + 8, mid, 3.5, 0, 2 * math.pi)
        cr.fill()
        title = "Settings" if self.settings else "Touchpad on"
        text(title, PAD + 22, mid, 16, ink, True, 0)
        hold = HOLD_KEYS[self.conf["hold_key"]]
        if self.settings:
            text("✕", TOTAL_W - 26, mid, 16, dim)
        elif hold[1]:
            text(f"release {hold[0]} to hide", TOTAL_W - PAD - 6, mid, 14, dim, align=1)

        if self.settings:
            rh = H / (len(OPTIONS) + 2)
            rows = [(label, self.conf[k]) for k, label in OPTIONS]
            for i, (label, on) in enumerate(rows):
                y = HEAD + i * rh
                hairline(y)
                text(label, PAD + 8, y + rh / 2, 16, ink if on else dim, align=0)
                sx = PAD + W - 46
                fill(sx, y + rh / 2 - 9, 36, 18, 9, amber if on else line)
                cr.set_source_rgb(*(bg if on else dim))
                cr.arc(sx + (27 if on else 9), y + rh / 2, 6, 0, 2 * math.pi)
                cr.fill()
            y = HEAD + len(rows) * rh
            hairline(y)
            text("Hold-to-use key", PAD + 8, y + rh / 2, 16, align=0)
            text(hold[0] + "  ›", PAD + W - 10, y + rh / 2, 16, amber, align=1)
            y += rh
            fill(PAD, y + 3, W, rh - 3, 8, ink)
            text("Done", PAD + W / 2, y + rh / 2 + 1, 16, bg, True)
            return

        for name, (rx, ry, rw, rh) in layout(self.conf).items():
            x, y, w, h = PAD + rx * W + 3, HEAD + ry * H + 3, rw * W - 6, rh * H - 6
            hot = self.hot == name
            if name in self.levels:
                fill(x, y, w, h, 8, side)
                cr.save()
                rounded(x, y, w, h, 8)
                cr.clip()
                top = y + h * (1 - self.levels[name] / 100)
                fill(x, top, w, y + h - top, 0, (.27, .26, .25) if not hot else (.34, .32, .29))
                fill(x, top, w, 2, 0, amber)
                cr.restore()
                text("Vol" if name == "volume" else "Light", x + w / 2, y + 18, 13, dim)
                text(str(self.levels[name]), x + w / 2, y + h - 20, 18, ink, True)
                continue
            label, color, size, face = FACE.get(name, name), ink, 24, key
            if name in SIDE:
                face, color = side, dim
            if hot:
                face, color = ink, bg
            fill(x, y, w, h, 8, face)
            text(label, x + w / 2, y + h / 2, size, color)


if __name__ == "__main__":
    App().run(sys.argv)
