"""Render the launcher village glyphs from SVG paths. Development dependency: CairoSVG."""
import base64
import json
from pathlib import Path

import cairosvg

# Each glyph is drawn around (18, 13.5) on the metal plate.
GLYPHS = {
    "konohagakure": "M27 4L23 7C18 4 13 7 11 12L7 22H18C25 22 28 13 22 10C16 6 11 16 17 17C21 18 22 13 19 13",
    "kirigakure": "M8 13L13 6M18 13L23 6M13 21L18 14M23 21L28 14",
    "sunagakure": "M13 5H23V9L20 14L23 19V22H13V19L16 14L13 9ZM13 9H23",
    "kumogakure": "M6 20H19Q21 20 20 17L17 14H26Q30 14 28 11L25 8H17Q14 8 16 11L18 13H11Q8 13 9 16L11 18M12 10H6Q4 6 9 6H14",
    "amegakure": "M9 7V20M15 7V20M21 7V20M27 7V20",
    "iwagakure": "M6 19L8 9L17 5L24 10L19 14L18 18H12L8 21ZM13 21L15 14L24 10L28 20Z",
    "kusagakure": "M6 20L12 7L15 19L21 7L24 19L30 6",
    "takigakure": "M14 5V13H7L14 21M22 5V13H29L22 21M18 4V16",
    "otogakure": "M17 18V5Q25 6 24 12Q23 9 17 9M17 18A4 3 0 1 1 9 18A4 3 0 1 1 17 18",
    "uzushiogakure": "M18 14C17 10 23 11 22 15C20 22 9 17 13 9C18 0 32 11 24 20L21 22",
    "yugakure": "M8 20L14 7M15 20L21 7M22 20L28 7",
    "shimogakure": "M9 7H27L23 17L20 11L17 22L14 12L12 16Z",
    "hoshigakure": "M18 4L21 10L28 11L23 16L24 23L18 19L12 23L13 16L8 11L15 10Z",
    "yukigakure": "M13 7h1M23 7h1M18 13h1M12 19h1M22 19h1",
    "getsugakure": "M22 5A9 9 0 1 0 22 22Q11 14 22 5Z",
    "soragakure": "M9 8L18 12L27 8L23 16L18 20L13 16ZM14 14L18 16L22 14",
    "tanigakure": "M8 14L18 5L28 14M12 16L18 11L24 16L22 22H14Z",
    "ishigakure": "M10 10L18 5L26 10V18L18 22L10 18ZM10 10L18 14L26 10M18 14V22",
    "nadeshiko": "M18 5A9 9 0 1 1 17.9 5ZM18 14L10 11L15 7ZM18 14L21 7L26 11ZM18 14L24 20L19 22ZM18 14L15 22L10 17Z",
    "takumi": "M7 7H29V20H7ZM7 13H29M14 7V13M22 7V13M18 13V20",
}

BAND = """
<path fill="#202342" stroke="#080e22" stroke-width="2" d="M67 11Q90 2 109 10L99 15L111 19Q89 23 69 19M68 18Q88 16 106 42L94 39L92 46Q86 31 68 27"/>
<path fill="#525583" d="M78 14Q94 7 103 10ZM78 23Q92 27 99 37Z"/>
<path fill="#282d55" stroke="#0b1025" stroke-width="2" d="M5 6Q37 1 76 5L79 35Q41 31 4 36Q1 19 5 6Z"/>
<path fill="#525780" d="M6 7L42 4L24 7ZM6 32L40 31L8 34Z"/>
"""
PLATE = """
<defs><linearGradient id="steel" x2="1" y2=".25">
<stop stop-color="#828ca9"/><stop offset=".3" stop-color="#e3e7f5"/>
<stop offset=".52" stop-color="#b0b9d1"/><stop offset=".85" stop-color="#d5daec"/>
<stop offset="1" stop-color="#8993b2"/></linearGradient></defs>
<rect x="9" y="8" width="63" height="23" rx="4" fill="url(#steel)" stroke="#151a31" stroke-width="1.6"/>
<path stroke="#fff" opacity=".7" d="M13 10H68"/>
<path stroke="#434963" stroke-width="3" stroke-linecap="round" d="M14 14v0M14 20v0M14 26v0M67 14v0M67 20v0M67 26v0"/>
"""


def render(code, band):
    view, size = ("0 0 113 48", (113, 48)) if band else ("24 6 33 27", (33, 27))
    base = BAND + PLATE if band else '<rect x="24" y="6" width="33" height="27" rx="6" fill="url(#steel)"/>'
    if not band:
        base = PLATE.split("</defs>")[0] + "</defs>" + base
    width = 3.3 if code == "yukigakure" else 1.9
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}">{base}
        <path transform="translate(22.5 6)" d="{GLYPHS[code]}" stroke="#191d34" stroke-width="{width}"
              stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>"""
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=size[0], output_height=size[1])
    return base64.b64encode(png).decode()


if __name__ == "__main__":
    data = {code: {"icon": render(code, False), "band": render(code, True)} for code in GLYPHS}
    Path(__file__).with_name("symbols.json").write_text(json.dumps(data, indent=2) + "\n")
