"""Inline ninja profile. Artwork coordinates are percentages of the available space."""
import base64
import io
import re
import tkinter as tk
from pathlib import Path
from tkinter import font

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk

from appdata import DATA_DIR
from i18n import get_lang, tr
from launcher_account import FightHistory, player_avatar, portrait_paths, village_symbols
from launcher_menu import ActionPrompt
from launcher_social import request
from launcher_ranked import COLORS, TITLES, draw_badge, rank_name, read_rating
from launcher_theme import ACCENT, BG, GREEN, MUTED, RED, TEXT

DEFAULT = dict(zoom=100, x=50, y=50, size=92, left=50, bottom=5)
FIELDS = ("zoom", "x", "y", "size", "left", "bottom")
RANKS = ("#ffbf46", "#c7d5e7", "#d49267", "#7898b7", "#7898b7")
ASSETS = Path(__file__).with_name("assets")


def fit_scene(source, size, layout):
    w, h = size
    scale = max(w / source.width, h / source.height) * layout["zoom"] / 100
    cw, ch = min(source.width, w / scale), min(source.height, h / scale)
    x = (source.width - cw) * layout["x"] / 100
    y = (source.height - ch) * layout["y"] / 100
    return source.resize(size, Image.Resampling.BICUBIC, box=(x, y, min(source.width, x+cw), min(source.height, y+ch)))


def contain(image, w, h):
    scale = min(w / image.width, h / image.height)
    return image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                        Image.Resampling.LANCZOS)


def decode(data):
    if data:
        try:
            with Image.open(io.BytesIO(data)) as source:
                return source.convert("RGBA")
        except (OSError, ValueError):
            pass


class ProfileView(tk.Canvas):
    def __init__(self, parent, app, public=None):
        super().__init__(parent, bg=BG, highlightthickness=0, takefocus=True)
        self.app, self.public, self.session = app, public, app.backend.session
        self.user = public or app.backend.account
        self.rank_info = public or {}
        self.rank_pending = False
        self.layout = {**DEFAULT, **self.user.get("layout", {})}
        self.private = public.get("private", False) if public else None
        self.stats = public.get("stats") if public else None
        self.scene = self.character = self.base = None
        self.avatar = None if public else decode(app.backend.avatar_png)
        self.poses = []
        self.pose_job = None
        self.portraits = {}
        self.pending = set()
        self.actions = [
            ("history.title", app._open_history), ("pf.custom", self.customize),
            ("ninja.review", lambda: app._load_ninja(edit=True)),
            ("pf.privacy", self.privacy), ("pf.signout", self.logout)]
        self.row, self.index = ("cards" if public else "actions"), 0
        self.edit = None
        self.busy = False
        self.message = self.error = ""
        self.redraw_job = None
        self.fonts = {}
        self.bind("<Unmap>", lambda e: self.stop_pose())
        self.bind("<Configure>", lambda e: app._redraw_background())
        self.bind("<Map>", lambda e: app._redraw_background())
        self.bind("<Button-1>", self.click)
        self.bind("<Motion>", self.hover)
        self.hits = {}
        self.show_badges()
        self.update_artwork()
        if public:
            if public.get("avatar_url"):
                app._window_task(self, lambda: player_avatar(public["avatar_url"]), self.avatar_ready)
            self.load_portraits()
        else:
            self.settings()
            self.load_stats()

    def avatar_ready(self, data, error):
        self.avatar = decode(data)
        self.schedule()

    def show_badges(self):
        self.badges = []
        lang = {"es": 0, "en": 1, "pt": 2}.get(get_lang(), 0)
        for i, item in enumerate(self.public.get("badges", []) if self.public else self.app.ninja_badges):
            if self.public and not i:
                item = {**item, **village_symbols().get(self.public.get("village"), {})}
            icon = decode(base64.b64decode(item.get("band") or item["icon"]))
            self.badges.append((item["labels"][lang], icon))
        self.schedule()

    def update_artwork(self):
        app, session, public = self.app, self.session, self.public
        local = {}
        if not public:
            bg = app.v["background_id"].get()
            if re.fullmatch(r"[0-9]+", bg):
                local["background"] = DATA_DIR / "backgrounds" / f"{bg}.png"
            try:
                folder = app._character_folder(app.v["character_id"].get(), app.v["character_version"].get())
                local["character"] = folder / "idle.png"
            except ValueError:
                pass
        token = self.art_token = object()

        def layer(kind):
            if public and public.get(kind):
                return app.store_thumbnail(public[kind], session, kind + "s", profile=True)
            path = local.get(kind)
            if not path or not path.is_file():
                path = ASSETS / ("Banner_Menu/menu1.png" if kind == "background" else "naruto_mascot.png")
            with Image.open(path) as source:
                return source.convert("RGBA")

        def ready(kind, image):
            if token != self.art_token or app.backend.session != session:
                return
            if kind == "background":
                self.scene = image.convert("RGB") if image else None
                app._redraw_background()
            else:
                bounds = image.getchannel("A").point(lambda v: 255 if v >= 32 else 0).getbbox() if image else None
                self.character = image.crop(bounds) if bounds else None
                self.schedule()

        self.poses = []
        if not public:
            path = (local["character"].with_name("poses.png") if "character" in local
                    else ASSETS / "naruto_mascot_poses.png")
            if path.is_file():
                def read_poses():
                    with Image.open(path) as source:
                        sheet = source.convert("RGBA")
                    w, h = sheet.width // 2, sheet.height // 2
                    frames = []
                    for x, y in ((0, 0), (w, 0), (0, h), (w, h)):
                        pose = sheet.crop((x, y, x+w, y+h))
                        if pose.getbbox():
                            pose = pose.crop(pose.getbbox())
                            pose.thumbnail((720, 720))
                            frames.append(pose)
                    return frames

                def poses_ready(frames, error):
                    if self.art_token == token and frames:
                        self.poses = frames
                        self.schedule()

                app._window_task(self, read_poses, poses_ready)
        for kind in ("background", "character"):
            app._window_task(self, lambda k=kind: layer(k), lambda image, error, k=kind: ready(k, image))

    def stop_pose(self):
        if self.pose_job is not None:
            self.after_cancel(self.pose_job)
            self.pose_job = None

    def play_pose(self, index=0):
        self.pose_job = None
        if self.edit is not None or not self.winfo_ismapped():
            return
        self.itemconfigure("pet", image=self.pet_frames[index])
        last = index == len(self.pet_frames) - 1
        self.pose_job = self.after(14000 if last else 290, self.play_pose, 0 if last else index+1)

    def settings(self, **changes):
        if self.busy:
            return
        self.busy = True
        self.message = tr("pf.saving") if changes else ""
        self.schedule()

        def done(data, error):
            self.busy = False
            if error or not isinstance(data, dict) or "private" not in data:
                self.message = tr("pf.failed")
            else:
                if "un6_badge" in data:
                    self.rank_info = data
                self.private = data["private"]
                self.layout = {**DEFAULT, **data.get("layout", {})}
                self.message = tr("pf.saved") if changes else ""
                self.edit = None
                self.app._redraw_background()
            if "un6_badge" not in self.rank_info and not self.rank_pending:
                self.load_own_badge()
            self.schedule()

        session = self.session
        self.app._window_task(self, lambda: request(session, "settings", **changes), done)

    def load_own_badge(self):
        # Older social endpoints omit the badge. The rating endpoint is self-only.
        session = self.session
        self.rank_pending = True

        def done(result, error):
            self.rank_pending = False
            if self.app.backend.session != session or "un6_badge" in self.rank_info:
                return
            if not error and result and result[0]:
                data = result[0]
                self.rank_info = {"un6_badge": data["rank"] if data["placed"] else None}
            self.schedule()

        self.app._window_task(self, lambda: read_rating(session), done)

    def load_stats(self, force=False):
        if self.public:
            return
        self.error = tr("history.loading")
        self.schedule()

        def done(stats, error):
            if not self.winfo_exists():
                return
            self.error = tr("history.error") if error else ""
            if not error:
                self.stats = stats
                self.load_portraits()
            self.schedule()
        self.app.profile_cache.load(self.app, done, force)

    def favorites(self):
        return (self.stats or {}).get("favorites", [])[:5]

    def load_portraits(self):
        for item in self.favorites():
            path = item.get("portrait") or portrait_paths().get(item["name"])
            if not path or path in self.pending or path in self.portraits:
                continue
            self.pending.add(path)

            def ready(image, error, p=path):
                self.pending.discard(p)
                if image and image.getbbox():
                    self.portraits[p] = image.crop(image.getbbox())
                    self.schedule()
            self.app._window_task(self, lambda p=path: FightHistory.fetch_portrait(p, 384), ready)

    def prompt(self, key, actions):
        self.app._options = ActionPrompt(self.app, tr(key), actions)

    def privacy(self):
        if not self.busy:
            self.prompt("pf.privacy", [(tr("pf.public"), lambda: self.settings(private=False)),
                                        (tr("pf.private"), lambda: self.settings(private=True))])

    def customize(self):
        items = [(tr(label), lambda i=i: self.app._profile_inventory(i))
                 for i, label in enumerate(("store.title", "store.characters", "store.banners"))]
        items.append((tr("pf.adjust"), self.start_edit))
        self.prompt("pf.custom", items)

    def start_edit(self):
        if self.busy:
            return
        self.original = self.layout.copy()
        self.edit = 0
        self.message = ""
        self.schedule()

    def adjust(self, key):
        if self.busy:
            return
        if key == "back":
            self.layout = self.original
            self.edit = None
            self.message = ""
        elif key == "accept":
            self.settings(layout=self.layout.copy())
            return
        elif key in ("up", "down"):
            self.edit = (self.edit + (1 if key == "down" else -1)) % len(FIELDS)
        elif key in ("left", "right"):
            field = FIELDS[self.edit]
            low, high = {"zoom": (100, 200), "size": (40, 100)}.get(field, (0, 100))
            self.layout[field] = max(low, min(high, self.layout[field] + (5 if key == "right" else -5)))
        self.app._redraw_background()
        self.schedule()

    def logout(self):
        self.prompt("pf.signout", [(tr("pf.signout"), self.app.backend.acct_logout)])

    def on_result(self, op, ok, err):
        if not self.app.backend.account:
            self.app._close_profile()
        elif not ok:
            self.message = str(err)
            self.schedule()

    def navigate(self, key):
        if self.edit is not None:
            self.adjust(key)
            return
        count = len(self.favorites())
        if key in ("up", "down") and count and not self.public:
            self.row = "cards" if self.row == "actions" else "actions"
            self.index = min(self.index, count - 1)
        elif key in ("left", "right"):
            limit = count if self.row == "cards" else len(self.actions)
            self.index = (self.index + (1 if key == "right" else -1)) % max(1, limit)
        elif key == "accept" and self.row == "cards" and count:
            item = self.favorites()[self.index]
            self.app._options = ActionPrompt(self.app, item["name"], [])
            dialog = self.app._options
            dialog.page(item["name"], [(tr("controls.back"), dialog.close)], 0, dialog.close)
            image = self.portraits.get(item.get("portrait") or portrait_paths().get(item["name"]))
            if image is not None:
                dialog.portrait = ImageTk.PhotoImage(contain(image, 320, min(330, self.winfo_height()*.63)), master=dialog)
                tk.Label(dialog, image=dialog.portrait, bg=dialog.cget("bg")).pack(before=dialog.rows)
            if not (self.private and self.public):
                summary = "   ·   ".join((f"{tr('stats.total')} {item['uses']}", f"{tr('stats.wins')} {item['wins']}",
                                        f"{item['rate']:.1f}%"))
                tk.Label(dialog, text=summary, bg=dialog.cget("bg"), fg=TEXT).pack(before=dialog.rows, pady=6)
            return
        elif key == "accept" and self.row == "actions":
            self.actions[self.index][1]()
            return
        self.focus_ring()

    def hover(self, event):
        for (row, index), (x, y, r, b) in self.hits.items():
            if x <= event.x <= r and y <= event.y <= b:
                if row in ("cards", "actions") and (row, index) != (self.row, self.index):
                    self.row, self.index = row, index
                    self.focus_ring()
                return row, index

    def click(self, event):
        hit = self.hover(event)
        if not hit:
            return
        row, index = hit
        if row == "edit":
            self.adjust(index)
        elif row == "refresh":
            self.load_stats(True)
        elif row == "privacy":
            self.privacy()
        elif row in ("actions", "cards"):
            self.navigate("accept")

    def focus_ring(self):
        self.delete("focus")
        box = self.hits.get((self.row, self.index))
        if box:
            x, y, r, b = box
            self.create_polygon(x+10, y, r-10, y, r, y, r, y+10, r, b-10, r, b, r-10, b,
                                x+10, b, x, b, x, b-10, x, y+10, x, y, smooth=True,
                                fill="", outline="#ffbd48", width=3, tags="focus")

    def schedule(self):
        if self.redraw_job is None:
            self.redraw_job = self.after(20, self.render)

    def backdrop(self, image):
        self.base = image
        self.schedule()

    def destroy(self):
        self.stop_pose()
        if self.redraw_job is not None:
            self.after_cancel(self.redraw_job)
        super().destroy()

    def render(self):
        self.redraw_job = None
        if self.base is None or not self.winfo_ismapped():
            return
        self.stop_pose()
        self.delete("all")
        self.hits.clear()
        scene = self.base.convert("RGBA")
        w, h = scene.size
        if w < 400 or h < 215:
            return
        scale = min(w / 1640, h / 765)
        small = max(11, round(16 * scale))
        normal = max(12, round(18 * scale))
        title = max(15, round(25 * scale))
        pad = max(7, round(15 * scale))
        left = int(w * .29)
        right = w - pad
        top = int(h * .19) if h >= 510 else pad
        end = h - pad
        bh = max(33, round(52 * scale))
        bottom = end if self.public else end - bh - pad
        panel = (9, 23, 36, 220)
        ink = ImageDraw.Draw(scene)
        fonts = self.fonts

        def text(x, y, value, size=normal, color=TEXT, anchor="w", width=None, bold=True):
            value = str(value)
            while True:
                if (size, bold) not in fonts:
                    fonts[size, bold] = font.Font(self, family="Segoe UI", size=-size,
                                                  weight="bold" if bold else "normal")
                face = fonts[size, bold]
                if not width or face.measure(value) <= width:
                    break
                if size <= 10:
                    while value and face.measure(value + "…") > width:
                        value = value[:-1]
                    value += "…"
                    break
                size -= 1
            self.create_text(x, y, text=value, anchor=anchor, font=face, fill=color)

        def box(rect, fill=panel, border="#566f85", radius=12):
            x, y, r, b = map(round, rect)
            overlay = Image.new("RGBA", (r-x+1, b-y+1))
            ImageDraw.Draw(overlay).rounded_rectangle((0, 0, r-x, b-y), radius=radius, fill=fill, outline=border)
            scene.alpha_composite(overlay, (x, y))

        def centered(rect, value, size=normal, color=TEXT):
            x, y, r, b = rect
            text((x+r)/2, (y+b)/2, value, size, color, "center", r-x-9)

        # Identity and equipped companion have their own safe area.
        iw = left - 2*pad
        ih = min(int(h*.36), max(114, int(iw*.37)))
        box((pad, pad, left-pad, pad+ih))
        av = int(min(iw*.27, ih*.73))
        ax, ay = 2*pad, pad+(ih-av)//2
        ink.ellipse((ax-2, ay-2, ax+av+2, ay+av+2), fill=ACCENT)
        name = self.user["name" if self.public else "nick"]
        if self.avatar:
            avatar = ImageOps.fit(self.avatar, (av, av))
            mask = Image.new("L", avatar.size)
            ImageDraw.Draw(mask).ellipse((0, 0, av-1, av-1), fill=255)
            scene.paste(avatar, (ax, ay), mask)
        else:
            text(ax+av/2, ay+av/2, name[:1], title, BG, "center")
        tx = ax + av + pad
        available = left - tx - 2*pad
        text(tx, pad + ih*.19, name, title, width=available)
        sub = tr("social." + self.public["status"]) if self.public else "@" + self.user.get("username", name)
        text(tx, pad + ih*.39, sub, normal, ACCENT, width=available)
        for i, (label, icon) in enumerate(reversed(self.badges[:2])):
            cy = round(pad + ih*(.61+i*.21))
            offset = 0
            if icon:
                icon = contain(icon, available*.29, ih*.18)
                scene.alpha_composite(icon, (tx, cy-icon.height//2))
                offset = icon.width+5
            text(tx+offset, cy, label, small, width=available-offset, bold=False)
        # The competitive badge is public, independently of combat statistics.
        strip = max(46, round(85*scale))
        sy = pad + ih + pad//2
        record = self.rank_info.get("un6_card") or {}
        lines = []
        if "pc" in record:
            lines.append("   ·   ".join(tr("board."+key)+" #"+str(record[key])
                                      for key in ("world", "country", "village") if record.get(key)))
        if "wins" in record and not (self.public and self.private):
            rate = str(record["win_rate"])+"%" if record.get("win_rate") is not None else "—"
            lines.append(f"{tr('stats.wins')} {record['wins']}   ·   {tr('stats.losses')} {record['losses']}   ·   {rate}")
            lines.append(f"{tr('rank.streak')} {record['streak']}   ·   {tr('rank.best')} {record['best_streak']}")
            if record.get("peak"):
                name, division = record["peak"].rsplit(" ", 1)
                lines.append(tr("board.peak")+"  "+rank_name(name)+" "+division)
        line_h = small+4
        extra = line_h*len(lines)
        box((pad, sy, left-pad, sy+strip+extra))
        for n, line in enumerate(lines):
            text(2*pad, sy+strip+n*line_h+small/2, line, small, width=iw-2*pad)
        rank = self.rank_info.get("un6_badge")
        valid = (isinstance(rank, dict) and type(rank.get("tier")) is int
                 and 0 <= rank["tier"] < len(TITLES) and rank.get("division") in ("III", "II", "I"))
        color = COLORS[rank["tier"]] if valid else TEXT
        if valid:
            caption = rank_name(TITLES[rank["tier"]]) + " " + rank["division"]
        elif "un6_badge" in self.rank_info and rank is None:
            caption = tr("rank.new")
        else:
            caption = tr("rank.loading" if self.rank_pending else "rank.unavailable")
        try:
            self.rank_images = draw_badge(self, pad+strip//2, sy+strip//2, strip-6,
                                          rank if valid else None)
        except OSError:
            pass
        if "pc" in record:
            caption += "  ·  " + tr("rank.points", n=record["pc"])
        text(pad+strip, sy+strip*.31, tr("menu.ranked")+" · UN6", small, ACCENT, width=iw-strip-pad)
        text(pad+strip, sy+strip*.69, caption, title, color, width=iw-strip-pad)
        ih += strip + pad//2 + extra
        if self.character:
            area = h-ih-3*pad
            ratio = self.layout["size"]/100
            pet = contain(self.character, iw*ratio, area*ratio)
            x = pad + round((iw-pet.width)*self.layout["left"]/100)
            y = end-pet.height-round((area-pet.height)*self.layout["bottom"]/100)
            self.pet_frames = []
            px = x + pet.width//2
            feet = y + pet.height
            for pose in self.poses:
                frame = contain(pose, min(2*(px-pad), 2*(left-pad-px), iw*ratio), pet.height)
                self.pet_frames.append(ImageTk.PhotoImage(frame, master=self))
            self.pet_frames.append(ImageTk.PhotoImage(pet, master=self))
            shadow = Image.new("RGBA", pet.size)
            shadow.putalpha(pet.getchannel("A").point(lambda n: n//2))
            scene.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(pad/2)), (x+4, y+6))
            self.create_image(px, feet, anchor="s", image=self.pet_frames[-1], tags="pet")
            if self.poses and self.edit is None:
                self.pose_job = self.after(6500, self.play_pose)

        box((left, top, right, bottom))
        x0, x1 = left+pad, right-pad
        line = max(26, int(42*scale))
        mid = top+line//2+3
        ink.rectangle((x0, mid-title//2, x0+4, mid+title//2), fill=ACCENT)
        text(x0+pad+3, mid, tr("stats.title"), title, width=(x1-x0)*.52)
        if self.private is not None:
            color = ACCENT if self.private else GREEN
            rect = (x1-8*normal, mid-normal, x1, mid+normal)
            box(rect, (12, 30, 35, 240), color)
            centered(rect, tr("pf.private" if self.private else "pf.public"), small, color)
            if not self.public:
                self.hits["privacy", 0] = rect
        if not self.public:
            rect = (x1-16*normal, mid-normal, x1-9*normal, mid+normal)
            centered(rect, "↻ " + tr("store.refresh"), small)
            self.hits["refresh", 0] = rect

        y0 = top+line+5
        y1 = y0+max(44, int(78*scale))
        box((x0, y0, x1, y1), (7, 16, 26, 195))
        hidden = bool(self.public and self.private)
        if hidden:
            centered((x0, y0, x1, y1), tr("pf.hidden"), normal, MUTED)
        else:
            for i, (key, color) in enumerate(zip(("total","wins","losses","rate"), (TEXT,GREEN,RED,ACCENT))):
                cw = (x1-x0)/4
                cx = x0+(i+.5)*cw
                if i:
                    ink.line((cx-cw/2, y0+6, cx-cw/2, y1-6), fill="#496079")
                text(cx, y0+(y1-y0)*.26, tr("stats."+key), normal, TEXT, "center", cw-10, False)
                value = (self.stats or {}).get(key, "—")
                if key == "rate" and value != "—":
                    value = f"{value:.1f}%"
                text(cx, y0+(y1-y0)*.69, value, int(title*1.25), color, "center")
        text(x0, y1+line/2, tr("stats.favorite"), title)
        note = self.message or self.error
        if note:
            text(x1, y1+line/2, note, small, ACCENT, "e", (x1-x0)*.47)
        cy, cb = y1+line, bottom-pad
        gap = max(6, pad-3)
        cw = (x1-x0-4*gap)/5
        if not self.favorites():
            label = "history.loading" if self.stats is None else "stats.unknown" if self.stats.get("total") else "history.empty"
            centered((x0, cy, x1, cb), tr(label), normal, MUTED)
        for i, item in enumerate(self.favorites()):
            x = round(x0+i*(cw+gap))
            r = round(x+cw)
            rect = (x, cy, r, cb)
            box(rect, (13, 28, 44, 236), RANKS[i])
            # A subtle tint behind the portrait separates each rank from the scenery.
            tint = Image.new("RGBA", (max(1, r-x-4), max(1, cb-cy-4)), RANKS[i])
            gradient = Image.linear_gradient("L").resize(tint.size)
            tint.putalpha(gradient.point(lambda value: max(0, 88 - value//2)))
            scene.alpha_composite(tint, (x+2, cy+2))
            self.hits["cards", i] = rect
            foot = cb-5 if hidden else cb-3*small-2*gap
            pic_end = foot-normal*2-5
            photo = self.portraits.get(item.get("portrait") or portrait_paths().get(item["name"]))
            if photo and pic_end > cy+8:
                picture = contain(photo, cw-6, pic_end-cy-4)
                scene.alpha_composite(picture, ((x+r-picture.width)//2, pic_end-picture.height))
            box((x+3, cy+3, x+3+normal*2, cy+normal+8), (8,15,24,235), RANKS[i], 6)
            text(x+normal+3, cy+normal/2+6, f"#{i+1}", small, RANKS[i], "center")
            first, sep, variant = item["name"].partition(" (")
            text(x+gap, pic_end+normal, first, normal, width=cw-gap*2)
            if sep:
                text(x+gap, pic_end+normal*2, "("+variant, small, MUTED, width=cw-gap*2)
            if not hidden:
                for j, (key, label) in enumerate((("uses", "total"), ("wins", "wins"))):
                    y = foot+gap+j*(small+2)
                    text(x+gap, y, tr("stats."+label), small, TEXT, width=cw*.6, bold=False)
                    text(r-gap, y, item[key], small, TEXT, "e")
                rate = item["rate"]
                y = cb-gap-small//2
                length = max(12, cw-2*gap-4*small)
                ink.rounded_rectangle((x+gap, y-3, x+gap+length, y+3), radius=3, fill="#374858")
                if rate > 0:
                    ink.rectangle((x+gap, y-3, x+gap+length*rate/100, y+3), fill=GREEN)
                text(r-gap, y, f"{rate:.1f}%", small, GREEN, "e")

        if self.edit is not None:
            field = FIELDS[self.edit]
            buttons = [("up","▲"), ("down","▼"), ("left","−"), (None,tr("pf."+field)+" "+str(self.layout[field])+"%"),
                       ("right","+"), ("accept",tr("pf.save")), ("back",tr("options.cancel"))]
            unit = (right-left)/14
            pos = left
            for (key, label), weight in zip(buttons, (1,1,1,6,1,2,2)):
                rect = (pos, end-bh, pos+unit*weight-4, end)
                box(rect)
                centered(rect, label, small)
                if key:
                    self.hits["edit", key] = rect
                pos += unit*weight
        elif not self.public:
            width = (right-left+gap)/5
            for i, (label, _) in enumerate(self.actions):
                x = left + i*width
                rect = (x, end-bh, x+width-gap, end)
                box(rect)
                centered(rect, tr(label), small, RED if i == 4 else TEXT)
                self.hits["actions", i] = rect
        self.photo = ImageTk.PhotoImage(scene.convert("RGB"), master=self)
        self.tag_lower(self.create_image(0, 0, anchor="nw", image=self.photo))
        self.focus_ring()
