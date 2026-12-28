"""Vertical mode selector for the desktop launcher."""
import random
import tkinter as tk
from pathlib import Path

from i18n import AUTO_LANG, LANGS, tr
from launcher_theme import ACCENT, ON_ACCENT, PANEL, BG, BORDER, PANEL_2, TEXT, MUTED, GREEN, RED, BLUE

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageTk
except ImportError:
    Image = None

FONT = Path(__file__).with_name("assets") / "fonts" / "Knewave-Regular.ttf"
COLORS = (("#ee5105", "#ffc924"), ("#0557c9", "#26dafa"), ("#7219bb", "#ff83cf"),
          ("#007761", "#72edb8"), ("#ac102e", "#ff8155"))


def lettering(text, width, height, colors):
    font = ImageFont.truetype(str(FONT), 160)
    x, y, r, b = font.getbbox(text)
    mask = Image.new("L", (r-x+40, b-y+40))
    ImageDraw.Draw(mask).text((20-x, 20-y), text, fill=255, font=font)
    factor = min(width / mask.width, height / mask.height)
    mask = mask.resize((max(1, int(mask.width*factor)), max(1, int(mask.height*factor))), Image.Resampling.LANCZOS)
    w, h = mask.size
    edge = max(2, h//36)
    outline = mask.filter(ImageFilter.MaxFilter(2*edge+1))
    ink = ImageOps.colorize(Image.linear_gradient("L").resize(mask.size), *colors)
    brush = ImageDraw.Draw(ink)
    rng = random.Random(11)
    for _ in range(w*h//105):
        px, py = rng.randrange(w), rng.randrange(h)
        if py > h*.55:
            brush.line((px, py, px+rng.randrange(1, 5), py), fill="#ffedaf")
    for offset in (0, 4, 12):
        brush.line((0, h*.79+offset, w, h*.70+offset), fill="#fff1bc", width=max(1, edge//3))
    art = Image.new("RGBA", mask.size)
    art.paste("#160c06", (edge, edge*2), outline.filter(ImageFilter.GaussianBlur(edge)))
    art.paste("#fffbd9", (0, 0), outline)
    art.paste(ink, (0, 0), mask)
    return art.rotate(7, resample=Image.Resampling.BICUBIC, expand=True)


class ModeMenu(tk.Canvas):
    def __init__(self, parent, entries, pointer, preview):
        self.preview = preview
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0, takefocus=True)
        self.create_image(0, 0, anchor="nw", tags="backdrop")
        self.pointer = pointer
        self.entries = entries
        self.group = None
        self.index = self.parent_index = 0
        self.bind("<Configure>", self.draw)
        self.bind("<Map>", self.draw)
        self.bind("<Button-4>", lambda e: self.navigate("up"))
        self.bind("<Button-5>", lambda e: self.navigate("down"))
        self.bind("<MouseWheel>", lambda e: self.navigate("up" if e.delta > 0 else "down"))
        self.bind("<Button-3>", lambda e: self.navigate("back"))
        for key in ("up", "down", "accept", "back"):
            self.tag_bind(key, "<Button-1>", lambda e, k=key: self.navigate(k))
            self.tag_bind(key, "<Enter>", lambda e: self.configure(cursor="hand2"))
            self.tag_bind(key, "<Leave>", lambda e: self.configure(cursor=""))

    def options(self):
        return self.group if self.group else self.entries()

    def navigate(self, key):
        options = self.options()
        self.index %= len(options)
        action = options[self.index][1]
        if key in ("up", "down"):
            self.index = (self.index + (1 if key == "down" else -1)) % len(options)
        elif key in ("back", "left") and self.group:
            self.group, self.index = None, self.parent_index
        elif key in ("accept", "right") and isinstance(action, list):
            self.group, self.parent_index, self.index = action, self.index, 0
        elif key == "accept":
            action()
            return
        else:
            return
        self.draw()

    def draw(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if min(w, h) < 40:
            return
        self.delete("ui")
        self.configure(cursor="")
        options = self.options()
        self.index %= len(options)
        key = options[self.index][0]
        self.preview(key)
        x, y = int(w*.285), int(h*.42)
        size = max(13, min(w//64, h//25))
        cream = "#fff9d4"
        def label(cx, cy, text, pixels, tag="", color=cream, **kw):
            for shift, fill in ((2, "#231407"), (0, color)):
                self.create_text(cx+shift, cy+shift, text=text, fill=fill, tags=("ui", tag),
                                 font=("Georgia", -pixels, "bold"), **kw)

        heading = tr(self.entries()[self.parent_index][0]) if self.group else tr("mode.select")
        if Image and FONT.is_file():
            heading_art = lettering(heading, int(w*.36), int(h*.115), ("#fffdec", "#ffe794"))
            self.heading = ImageTk.PhotoImage(heading_art, master=self)
            self.create_image(x, h*.076, image=self.heading, tags="ui")
        else:
            label(x, h*.065, heading, size+5)
        for sign, tag in ((-1, "up"), (1, "down")):
            cy = y + sign*h*.23
            if Image:
                self.hitbox = getattr(self, "hitbox", None) or tk.PhotoImage(master=self, width=100, height=44)
                self.create_image(x, cy, image=self.hitbox, tags=("ui", tag))
            for scale, fill in ((1.35, "#442005"), (1.24, cream), (.78, "#ffae21")):
                a = size*scale
                self.create_polygon(x-a, cy-sign*a*.32, x, cy+sign*a*.58, x+a, cy-sign*a*.32,
                                    x, cy+sign*a*.04, fill=fill, tags=("ui", tag))
        title = tr("mode."+key) if key.startswith("help.") else tr(key)
        if Image and FONT.is_file():
            art = lettering(title, int(w*.46), int(h*.32), COLORS[self.index % len(COLORS)])
            self.art = ImageTk.PhotoImage(art, master=self)
            self.create_image(x, y, image=self.art, tags=("ui", "accept"))
        else:
            label(x, y, title, size*2, "accept", width=w*.47, justify="center")
        self.create_image(x-46, h*.745, image=self.pointer, tags=("ui", "accept"))
        label(x+10, h*.745, f"{self.index+1:02} / {len(options):02}", size, "accept")

        # Tapered edges keep the lower caption legible over custom artwork.
        cy, half = int(h*.855), int(h*.057)
        for offset, fill in ((3, "#67401c"), (1, "#f5bb49"), (0, "#ffe59d")):
            d = half+offset
            self.create_polygon(0, cy, w*.05, cy-d, w*.96, cy-d, w, cy, w*.94, cy+d,
                                w*.04, cy+d, fill=fill, tags="ui")
        description = tr("mode."+key) if not key.startswith("help.") else tr(key)
        if key == "menu.ranked" and getattr(self, "queue_caption", None):
            description += "   ·   " + self.queue_caption
        self.create_text(w/2, cy, text=description, width=w*.88, justify="center", fill="#2d190a",
                         font=("Georgia", -size, "bold"), tags="ui")
        if Image:
            shade = Image.new("RGBA", (w, max(1, int(h*.09))))
            shade.putalpha(Image.linear_gradient("L").resize(shade.size).point(lambda v: v*.84))
            self.shade = ImageTk.PhotoImage(shade, master=self)
            self.create_image(0, h, anchor="sw", image=self.shade, tags="ui")
        label(w*.23, h*.96, "▲ ▼   "+tr("mode.move"), size)
        if self.group:
            label(w*.80, h*.96, "◀   "+tr("controls.back"), size, "back")


class ControlHints(tk.Frame):
    BUTTONS = {
        "keyboard": ("Enter", "Esc"),
        "xbox": ("A", "B"),
        "playstation": ("×", "○"),
        "switch": ("B", "A"),
        "generic": ("A", "B"),
    }

    CATEGORY = {"keyboard": "Q/E", "xbox": "LB/RB", "playstation": "L1/R1", "switch": "L/R", "generic": "L1/R1"}
    SOCIAL = {"keyboard": "F3", "xbox": "Y", "playstation": "△", "switch": "X", "generic": "Y"}
    PROFILE = {"keyboard": "F2", "xbox": "View", "playstation": "Share", "switch": "−", "generic": "Select"}
    OPTIONS = {"keyboard": "F1", "xbox": "☰  Start", "playstation": "OPTIONS", "switch": "+", "generic": "Start"}

    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x")
        self.row = tk.Frame(self, bg=BG)
        self.row.pack(pady=7)
        self.layout = None
        self.social = False
        self.store_hint = tk.StringVar(self)
        self.back_only = False
        self.show("keyboard")

    def show(self, layout, back_only=None, social=None):
        if social is None:
            social = self.social
        if back_only is None:
            back_only = self.back_only
        if (layout, back_only, social) == (self.layout, self.back_only, self.social):
            return
        if self.layout != layout:
            self.store_hint.set(tr("store.tabs", buttons=self.CATEGORY[layout]))
        self.layout, self.back_only, self.social = layout, back_only, social
        for child in self.row.winfo_children():
            child.destroy()
        keys = ["controls.accept", "controls.back", "controls.options", "controls.profile"]
        if social:
            keys.append("controls.social")
        for index, key in enumerate(keys):
            if back_only and index == 0:
                continue
            symbol = (*self.BUTTONS[layout], self.OPTIONS[layout], self.PROFILE[layout], self.SOCIAL[layout])[index]
            if layout == "keyboard" or (index >= 2 and symbol != "△"):
                badge = tk.Label(self.row, text=symbol, bg=PANEL_2, fg=TEXT, padx=9, pady=3,
                                 highlightthickness=1, highlightbackground=MUTED, font=("Segoe UI", 10, "bold"))
            else:
                badge = tk.Canvas(self.row, width=30, height=30, bg=BG, highlightthickness=0)
                color = GREEN if symbol == "△" else {
                    "xbox": (GREEN, RED), "playstation": (BLUE, RED)
                }.get(layout, (TEXT, TEXT))[index]
                badge.create_oval(2, 2, 28, 28, fill=PANEL_2, outline=color, width=2)
                if symbol == "×":
                    for y in (10, 20):
                        badge.create_line(10, y, 20, 30-y, fill=color, width=3)
                elif symbol == "○":
                    badge.create_oval(9, 9, 21, 21, outline=color, width=2)
                elif symbol == "△":
                    badge.create_polygon(15, 7, 23, 21, 7, 21, fill="", outline=color, width=2, joinstyle="round")
                else:
                    badge.create_text(15, 15, text=symbol, fill=color, font=("Segoe UI", -17, "bold"))
            badge.pack(side="left", padx=(16, 7))
            tk.Label(self.row, text=tr(key), font=("Segoe UI", 11, "bold"), bg=BG, fg=TEXT).pack(
                side="left", padx=(0, 16))


class OptionsMenu(tk.Frame):
    """Modal panel sharing the launcher's keyboard and gamepad navigation."""

    def __init__(self, app):
        super().__init__(app, bg=PANEL, highlightbackground=BORDER, highlightthickness=2,
                         padx=18, pady=15)
        self.app = app
        self.previous = app.focus_get()
        self.title = tk.Label(self, bg=PANEL, fg=ACCENT, font=("Segoe UI", 15, "bold"))
        self.title.pack(pady=(0, 10))
        self.rows = tk.Frame(self, bg=PANEL)
        self.rows.pack()
        self.main()
        self.place(relx=.5, rely=.5, anchor="center")
        self.lift()
        self.grab_set()
        self.focus_set()
        app._controls.show(app._controls.layout, False, False)

    def main(self, index=0):
        if self.app.backend.running:
            self.page(tr("controls.options"), [(tr("menu.help"), self.help_menu)], 0, self.close)
            return
        self.page(tr("controls.options"), [
            (tr("options.menu"), self.styles),
            (tr("lang.label").capitalize(), self.languages),
            (tr("zt.settings"), self.zerotier),
            (tr("menu.help"), self.help_menu),
            ("PCSX2", self.pcsx2),
            (tr("options.exit"), self.confirm_exit),
        ], index, self.close)

    def help_menu(self, index=0):
        topics = ("setup", "host", "join", "create_koth", "create_tournament")
        entries = [(tr("help." + topic), lambda t=topic: self.guide(t)) for topic in topics]
        entries.append((tr("menu.logs"), lambda: self.guide("logs")))
        self.page(tr("menu.help"), entries, index, lambda: self.main(3))

    def guide(self, topic):
        if topic == "logs":
            self.close()
            self.app.open_console()
            return
        previous = self.index
        self.guide_body = tk.Text(self, width=64, height=12, wrap="word", bg=PANEL, fg=TEXT, relief="flat")
        self.guide_body.insert("end", tr("help." + topic + "_body"))
        self.guide_body.configure(state="disabled")
        self.guide_body.pack(before=self.rows)
        self.title.configure(wraplength=490)

        def back():
            self.guide_body.destroy()
            self.guide_body = None
            self.help_menu(previous)

        self.page(tr("help." + topic), [(tr("controls.back"), back)], 0, back)

    def pcsx2(self, index=0):
        auto = self.app.v["auto_pcsx2"]

        def toggle():
            auto.set(not auto.get())
            self.app._save_boot_options()
            self.app._show_auto_boot()
            self.pcsx2()

        def paths():
            self.grab_release()
            def restore():
                if self.winfo_exists():
                    self.grab_set()
                    self.focus_set()
                    self.pcsx2(1)

            self.app._boot_settings(restore)

        self.page("PCSX2", [
            (("☑  " if auto.get() else "☐  ") + tr("boot.auto"), toggle),
            (tr("boot.paths"), paths),
            (tr("controls.back"), lambda: self.main(4)),
        ], index, lambda: self.main(4))

    def zerotier(self):
        self.close()
        self.app.configure_zerotier()

    def styles(self):
        styles = [("accordion", tr("options.accordion")), ("storm", "Storm")]
        self.choices(tr("options.menu"), styles, "menu_style", self.app._change_menu, 0)

    def languages(self):
        languages = [(AUTO_LANG, tr("lang.auto")), *LANGS.items()]
        self.choices(tr("lang.label").capitalize(), languages, "lang", self.app._change_lang, 1)

    def choices(self, title, choices, setting, apply, parent_index):
        var = self.app.v[setting]
        def choose(value):
            self.close()
            if var.get() != value:
                var.set(value)
                apply()

        current = 0
        items = []
        for index, (value, title_text) in enumerate(choices):
            if value == var.get():
                current = index
                title_text += "    ✓"
            items.append((title_text, lambda v=value: choose(v)))
        self.page(title, items, current, lambda: self.main(parent_index))

    def confirm_exit(self):
        self.page(tr("options.confirm"), [
            (tr("options.cancel"), lambda: self.main(5)),
            (tr("options.exit"), lambda: self.app.after_idle(self.app.destroy)),
        ], 0, lambda: self.main(5))

    def page(self, title, items, index, back):
        self.title.configure(text=title)
        self.items, self.back = items, back
        for row in self.rows.winfo_children():
            row.destroy()
        for i, (label, action) in enumerate(items):
            row = tk.Label(self.rows, width=38, wraplength=395, justify="left", anchor="w", padx=16, pady=8, text=label,
                           font=("Segoe UI", 11, "bold"), cursor="hand2")
            row.pack(pady=2)
            row.bind("<Motion>", lambda e, n=i: self.select(n))
            row.bind("<ButtonRelease-1>", lambda e, fn=action: fn())
        self.select(index)

    def select(self, index):
        self.index = index % len(self.items)
        for i, row in enumerate(self.rows.winfo_children()):
            active = i == self.index
            row.configure(bg=ACCENT if active else PANEL_2, fg=ON_ACCENT if active else TEXT)

    def navigate(self, key):
        if key == "options":
            self.close()
        elif key in ("back", "left"):
            self.back()
        elif key in ("up", "down") and getattr(self, "guide_body", None):
            self.guide_body.yview_scroll(2 if key == "down" else -2, "units")
        elif key in ("up", "down"):
            self.select(self.index + (1 if key == "down" else -1))
        elif key == "accept":
            self.items[self.index][1]()

    def close(self):
        self.grab_release()
        self.destroy()
        self.app._options = None
        self.app._sync_navigation()
        if self.previous and self.previous.winfo_exists():
            self.previous.focus_set()


class ActionPrompt(OptionsMenu):
    """A short choice that closes before handing control back to the current view."""
    def __init__(self, app, title, actions):
        self.question, self.actions = title, actions
        super().__init__(app)

    def main(self, index=0):
        self.title.configure(wraplength=450)
        items = [(tr("options.cancel"), self.close)]
        items.extend((label, lambda fn=fn: self.run(fn)) for label, fn in self.actions)
        self.page(self.question, items, 0, self.close)

    def run(self, fn):
        self.close()
        fn()


class SidePanel(tk.Frame):
    """Compact menu card with scrollable content and a shared control cursor."""
    def __init__(self, parent, title, background_file, width):
        super().__init__(parent, bg=PANEL, padx=14, pady=12)
        self.background_file = background_file
        self.targets = []
        self.cursor = 0
        tk.Label(self, text=title, bg=PANEL, fg=ACCENT, anchor="w", wraplength=width,
                 font=("Segoe UI", 15, "bold")).pack(fill="x", pady=(0, 8))
        self.canvas = tk.Canvas(self, bg=PANEL, width=width, height=1, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set, yscrollincrement=1)
        self.body = tk.Frame(self.canvas, bg=PANEL)
        self.canvas.create_window(0, 0, width=width, window=self.body, anchor="nw")

        def resize(_event):
            h = self.body.winfo_reqheight()
            self.canvas.configure(height=h, scrollregion=(0, 0, width, h))
            if h > parent.winfo_height() - 115:
                scroll.pack(side="right", fill="y")
            else:
                scroll.pack_forget()

        self.body.bind("<Configure>", resize)
        self.bind("<Configure>", resize)

    def controls(self, targets):
        self.targets = targets
        for i, target in enumerate(targets):
            target.bind("<Motion>", lambda e, n=i: self.point(n), add="+")
        self.point(0)

    def point(self, index):
        self.cursor = index % len(self.targets)
        for i, button in enumerate(self.targets):
            button.configure(highlightthickness=2, highlightbackground=ACCENT if i == self.cursor else PANEL)
        target = self.targets[self.cursor]
        if target.winfo_ismapped():
            y = target.winfo_rooty() - self.canvas.winfo_rooty()
            self.canvas.yview_scroll(min(y, 0) or max(0, y + target.winfo_height() - self.canvas.winfo_height()), "units")

    def navigate(self, key):
        if not self.targets:
            if key in ("up", "down"):
                self.canvas.yview_scroll(65 if key == "down" else -65, "units")
        elif key == "accept":
            self.targets[self.cursor].invoke()
        elif key in ("up", "down", "left", "right"):
            self.point(self.cursor + (1 if key in ("right", "down") else -1))

class SearchKeyboard(OptionsMenu):
    """Controller-friendly search, isolated from the catalogue until accepted."""
    def __init__(self, app, variable):
        self.variable = variable
        self.value = variable.get()
        self.keys = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") + ["␣", "⌫", "×", "OK"]
        super().__init__(app)

    def main(self, index=0):
        self.title.configure(wraplength=440)
        for i, key in enumerate(self.keys):
            button = tk.Label(self.rows, text=key, width=4, pady=8, cursor="hand2", font=("Segoe UI", 12, "bold"))
            button.grid(row=i // 8, column=i % 8, padx=2, pady=2)
            button.bind("<Motion>", lambda e, n=i: self.point(n))
            button.bind("<Button-1>", lambda e, n=i: self.choose(n))
        self.point(index)

    def point(self, index):
        self.index = index % len(self.keys)
        self.title.configure(text=tr("store.search") + "   " + self.value[-22:] + "▏")
        for i, button in enumerate(self.rows.winfo_children()):
            button.configure(bg=ACCENT if i == self.index else PANEL_2, fg=ON_ACCENT if i == self.index else TEXT)

    def choose(self, index):
        letter = self.keys[index]
        if letter == "OK":
            self.close()
            self.variable.set(self.value)
            return
        if letter == "⌫":
            self.value = self.value[:-1]
        elif letter == "×":
            self.value = ""
        else:
            self.value += " " if letter == "␣" else letter
        self.point(index)

    def navigate(self, key):
        if key in ("back", "options"):
            self.close()
        elif key == "accept":
            self.choose(self.index)
        else:
            self.point(self.index + {"up": -8, "down": 8, "right": 1, "left": -1}.get(key, 0))
