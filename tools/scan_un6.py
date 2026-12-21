"""Lee el selector base de UN6 sin modificar PCSX2 ni el catálogo original."""
import argparse
import hashlib
import json
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_SHA256 = "613a17e2973ea6a8e79a78af57182cf9822c2e7aec777282183d22200f2ca87c"
ROWS = (0xC9C578, 0xC9C640)
COLUMNS = 42


def extract(state, characters):
    with state.open("rb") as source:
        if hashlib.sha256(source.read()).hexdigest() != STATE_SHA256:
            raise ValueError("Se requiere el estado base de UN6 verificado (688C83D6)")
        source.seek(0)
        with zipfile.ZipFile(source) as archive:
            memory = archive.read("eeMemory.bin")
    grid = {}
    for row, address in enumerate(ROWS):
        for column, cid in enumerate(struct.unpack_from("<42I", memory, address)):
            if cid in grid or str(cid) not in characters:
                raise ValueError(f"ID duplicado o desconocido en {row}, {column}: {cid}")
            char = characters[str(cid)]
            grid[cid] = dict(code=char["code"], name=char["name"], fila=row, columna=column)
            for key in ("fila", "columna"):
                if key in char and char[key] != grid[cid][key]:
                    print(f"{char['code']} · {key} manual {char[key]}, detectada {grid[cid][key]}")
    return grid, memory


def registered_variants(memory, characters, grid):
    variants = {}
    for key, char in characters.items():
        cid = int(key)
        if cid in grid or not 1 <= cid <= 93:
            continue
        # La tabla original de nombres contiene un puntero cada ocho bytes.
        address, = struct.unpack_from("<I", memory, 0x91D904 + 8 * cid)
        name = memory[address:address + 128].split(b"\0", 1)[0].decode("latin-1")
        if name != char["name"]:
            raise ValueError(f"El nombre de UN6 no coincide para el ID {cid}")
        variants[cid] = dict(code=char["code"], name=name, seleccion_directa_confirmada=False)
    return variants


def competitive_roster(grid, variants):
    rules = json.loads((ROOT / "docs/un6/banlist.json").read_text(encoding="utf-8"))
    groups = rules["competitivo_un6"]["seleccion_inicial"]
    catalog = {**grid, **variants}
    blocked = set()
    for entries in groups.values():
        for key, code in entries.items():
            cid = int(key)
            if cid not in catalog or catalog[cid]["code"] != code:
                raise ValueError(f"Banlist incompatible con UN6 para {key} / {code}")
            blocked.add(cid)
    if not variants.keys() <= blocked:
        raise ValueError("Revisar variantes sin regla de selección inicial")
    return {cid: char for cid, char in grid.items() if cid not in blocked}


def verify(grid, report):
    # En la prueba local J1 usa la fila inferior y J2 la superior.
    expected = {(v["fila"], v["columna"]): k for k, v in grid.items()}
    seen = set()
    for line in report.read_text().splitlines():
        column, p1, p2 = map(int, line.split())
        for row, cid in enumerate((p2, p1)):
            pos = row, column
            if pos in seen or expected.get(pos) != cid:
                raise ValueError(f"Revisar fila {row}, columna {column}, ID observado {cid}")
            seen.add(pos)
    if len(seen) != len(ROWS) * COLUMNS:
        raise ValueError(f"Prueba incompleta, solo {len(seen)} posiciones")
    print(f"{len(seen)} posiciones coinciden con PCSX2")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--verificar", type=Path, help="Archivo con columna, ID J1 e ID J2 separados por espacios")
    parser.add_argument("--destino", type=Path, default=ROOT / "docs" / "un6")
    args = parser.parse_args()
    catalog = json.loads((ROOT / "chars_un6.json").read_text(encoding="utf-8"))["characters"]
    grid, memory = extract(args.state, catalog)
    variants = registered_variants(memory, catalog, grid)
    roster = competitive_roster(grid, variants)
    if args.verificar:
        verify(grid, args.verificar)
    extra = [v["code"] for k, v in catalog.items() if int(k) not in grid]
    lines = ["# UN6 · Selector de personajes", "",
             "La columna inicial es 0. Cada pulsación a la derecha suma una columna.",
             "La fila superior es 0 y la inferior es 1. Cada casilla muestra código, nombre e ID.",
             "", "| Columna | Superior · 0 | Inferior · 1 |", "|---:|---|---|"]
    cells = {(v["fila"], v["columna"]): f"`{v['code']}` {v['name']} ({k})" for k, v in grid.items()}
    for col in range(COLUMNS):
        lines.append(f"| {col} | {cells[0, col]} | {cells[1, col]} |")
    lines.extend(["", "## Códigos sin casilla propia en la cuadrícula base", "",
                  ", ".join(extra), "", "Las variantes y transformaciones requieren comprobación aparte."])
    lines.extend(["", "## Variantes registradas en UN6", "",
                  "Los nombres coinciden con la tabla interna del juego. Los códigos proceden del catálogo local.",
                  "La selección directa sigue sin confirmar. [Ver prueba con R1](README.md#prueba-con-r1).",
                  "", "| ID | Código | Nombre en UN6 |", "|---:|---|---|"])
    for cid, variant in variants.items():
        lines.append(f"| {cid} | `{variant['code']}` | {variant['name']} |")
    args.destino.mkdir(parents=True, exist_ok=True)
    (args.destino / "competitivo.json").write_text(json.dumps(roster, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    (args.destino / "variantes.json").write_text(json.dumps(variants, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    (args.destino / "personajes.json").write_text(json.dumps(grid, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    (args.destino / "personajes.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"{len(grid)} casillas, {len(extra)} códigos sin casilla propia")


if __name__ == "__main__":
    main()
