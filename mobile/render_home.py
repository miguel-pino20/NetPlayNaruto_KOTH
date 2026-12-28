"""Render the desktop Storm lettering for Kivy. Run on the build host only."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image
from i18n import set_lang, tr
from launcher_menu import lettering, COLORS

KEYS = ('menu.pvp', 'menu.ranked', 'nav.koth', 'nav.tournaments', 'menu.missions',
        'menu.collection', 'store.nav', 'menu.inventory', 'menu.games')


def render(folder):
    folder.mkdir(exist_ok=True, parents=True)
    with Image.open(ROOT / 'assets/logo_naruto.png') as logo:
        logo = logo.convert('RGBA')
        logo = logo.crop(logo.getbbox())
        logo.thumbnail((200, 160))
        logo.save(folder / 'logo.png')
    for lang in ('es', 'en', 'pt'):
        set_lang(lang)
        for i, key in enumerate(KEYS):
            color = COLORS[(i if i < 6 else i-6) % len(COLORS)]
            lettering(tr(key), 880, 240, color).save(folder / f'{lang}-{key}.png')
        for key in ('mode.select', 'menu.collection'):
            lettering(tr(key), 690, 87, ('#fffdec', '#ffe794')).save(folder / f'{lang}-head-{key}.png')


if __name__ == '__main__':
    render(Path(__file__).parent / 'build/home_art')
