"""Shared framing for the owner, editor and visitor."""
from math import dist

from kivy.metrics import dp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.slider import Slider
from kivy.uix.stencilview import StencilView
from kivy.uix.switch import Switch

from mobile_locale import tr

DEFAULT_LAYOUT = dict(zoom=100, x=50, y=50, size=92, left=50, bottom=5)
LIMITS = {'zoom': (100, 200), 'size': (40, 100)}
LAYERS = {
    'background': (('zoom', 'Zoom'), ('x', 'Horizontal'), ('y', 'Vertical')),
    'character': (('size', 'Tamaño'), ('left', 'Horizontal'), ('bottom', 'Base')),
}


def normalized_layout(values):
    result = DEFAULT_LAYOUT.copy()
    if isinstance(values, dict):
        for key in result:
            value = values.get(key)
            if type(value) is int:
                low, high = LIMITS.get(key, (0, 100))
                result[key] = max(low, min(high, value))
    return result


class ProfilePreview(AnchorLayout):
    def __init__(self, app, layout, *, sources=None):
        super().__init__(size_hint_y=None, height=dp(132))
        self.layout = normalized_layout(layout)
        self.edit_layer = None
        self.drag = self.pinch = None
        self.points = {}
        self.on_change = None
        if sources is None:
            sources = app.backdrop.source, app.character_art.source
        self.frame = StencilView(size_hint=(None, None))
        self.add_widget(self.frame)
        self.scene = Image(source=sources[0], fit_mode='fill')
        self.character = Image(source=sources[1], fit_mode='fill')
        for art in (self.scene, self.character):
            art.opacity = 1 if art.source else 0
            self.frame.add_widget(art)
            art.bind(texture_size=self.redraw)
        self.frame.bind(pos=self.redraw)
        self.bind(size=self.redraw)
        self.redraw()

    def redraw(self, *_):
        # Keep the same crop in the small profile card and the editor.
        frame = self.frame
        width = min(self.width, self.height * 16 / 9)
        frame.size = width, width * 9 / 16
        cfg = self.layout
        for image in (self.scene, self.character):
            w, h = image.texture_size
            if not w or not h:
                continue
            if image is self.scene:
                scale = max(frame.width/w, frame.height/h) * cfg['zoom'] / 100
                x, y = cfg['x'], 100 - cfg['y']
            else:
                scale = min(frame.width/w, frame.height/h) * cfg['size'] / 100
                x, y = cfg['left'], cfg['bottom']
            image.size = w*scale, h*scale
            image.pos = (frame.x + (frame.width-image.width)*x/100,
                         frame.y + (frame.height-image.height)*y/100)

    def on_touch_down(self, touch):
        if not self.edit_layer or not self.frame.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        if self.pinch or touch.is_mouse_scrolling:
            return False
        if self.drag:
            primary, _, _, layer = self.drag
            distance = dist(self.points[primary], touch.pos)
            if distance < dp(4):
                return False
            key = LAYERS[layer][0][0]
            self.pinch = touch, distance, key, self.layout[key]
        else:
            self.drag = (touch, touch.pos, self.layout.copy(), self.edit_layer)
        self.points[touch] = touch.pos
        touch.grab(self)
        return True

    def on_touch_move(self, touch):
        if not self.drag or touch.grab_current is not self:
            return super().on_touch_move(touch)
        self.points[touch] = touch.pos
        primary, (x, y), original, layer = self.drag
        if self.pinch:
            secondary, distance, key, initial = self.pinch
            low, high = LIMITS[key]
            value = round(initial * dist(self.points[primary], self.points[secondary]) / distance)
            self.layout[key] = min(high, max(low, value))
            self.on_change()
            return True
        art = self.scene if layer == 'background' else self.character
        dx, dy = self.frame.width - art.width, self.frame.height - art.height
        _, (horizontal, _), (vertical, _) = LAYERS[layer]
        if abs(dx) >= 1:
            self.layout[horizontal] = round(original[horizontal] + (touch.x-x)*100/dx)
        if abs(dy) >= 1:
            sign = -1 if layer == 'background' else 1
            self.layout[vertical] = round(original[vertical] + sign*(touch.y-y)*100/dy)
        self.layout = normalized_layout(self.layout)
        self.on_change()
        return True

    def on_touch_up(self, touch):
        if self.drag and touch.grab_current is self:
            touch.ungrab(self)
            self.points.pop(touch, None)
            if self.pinch:
                primary, _, _, layer = self.drag
                other = self.pinch[0] if touch is primary else primary
                self.drag = (other, self.points[other], self.layout.copy(), layer)
                self.pinch = None
            else:
                self.drag = None
            return True
        return super().on_touch_up(touch)


class ProfileEditor:
    def __init__(self, hub, data):
        self.hub = hub
        self.syncing = False
        app = hub.app
        page = hub.pages['editor']
        page.clear_widgets()
        top = hub.row(page)
        top.add_widget(app.label('Perfil privado', 44, 14))
        self.private = Switch(active=data['private'], size_hint_x=.65)
        top.add_widget(self.private)
        for label, action in [('Restablecer encuadre', self.reset), ('Cancelar', hub.back), ('Guardar', self.save)]:
            button = app.button(top, label, action)
            button.font_size = dp(13)
            button.height = dp(44)
        body = BoxLayout(spacing=dp(8))
        page.add_widget(body)
        self.preview = ProfilePreview(app, data.get('layout'))
        self.preview.size_hint = (.54, 1)
        self.preview.on_change = self.sync
        body.add_widget(self.preview)
        controls = app.rounded_panel((.035, .09, .15, .94), padding=6, height=160)
        controls.size_hint = (.46, 1)
        body.add_widget(controls)
        tabs = hub.row(controls)
        self.tabs = {}
        for layer, label in [('background', 'Fondo'), ('character', 'Personaje')]:
            button = app.button(tabs, label, lambda value=layer: self.select(value))
            button.height = dp(44)
            self.tabs[layer] = button
        self.fields = []
        for index in range(3):
            row = BoxLayout()
            controls.add_widget(row)
            label = app.label('', 32, 12)
            label.size_hint = (.46, 1)
            row.add_widget(label)
            slider = Slider(step=1, padding=dp(12), cursor_size=(dp(21), dp(21)), size_hint_x=.54)
            row.add_widget(slider)
            slider.bind(value=lambda _, value, i=index: self.change(i, value))
            self.fields.append((label, slider))
        self.select('background')
        app.say('Arrastra la capa o ajusta cada barra con izquierda y derecha.')

    def select(self, layer):
        self.preview.edit_layer = layer
        for key, button in self.tabs.items():
            button.background_color = (.14, .46, .49, 1) if layer == key else (.18, .26, .43, 1)
        self.sync()

    def sync(self):
        self.syncing = True
        for (key, title), (label, slider) in zip(LAYERS[self.preview.edit_layer], self.fields):
            slider.range = LIMITS.get(key, (0, 100))
            slider.value = self.preview.layout[key]
            label.text = f'{tr(title)}  {int(slider.value)}%'
        self.syncing = False
        self.preview.redraw()

    def change(self, index, value):
        if not self.syncing:
            key, _ = LAYERS[self.preview.edit_layer][index]
            self.preview.layout[key] = int(value)
            self.sync()

    def reset(self):
        self.preview.layout = DEFAULT_LAYOUT.copy()
        self.sync()

    def save(self):
        layout = self.preview.layout.copy()
        private = self.private.active

        def saved(data):
            if (not isinstance(data, dict) or data.get('private') is not private
                    or not isinstance(data.get('layout'), dict)
                    or any(data['layout'].get(key) != value for key, value in layout.items())):
                self.hub.app.say('No se confirmó el cambio de perfil.')
                return
            for widget in self.hub.pages['profile'].walk():
                if isinstance(widget, ProfilePreview):
                    widget.layout = layout.copy()
                    widget.redraw()
            self.hub.back()
        self.hub.social('settings', saved, private=private, layout=layout)
