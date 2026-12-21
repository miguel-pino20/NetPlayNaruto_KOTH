"""Prueba local de UN6 A35, sin cola, red ni registro de resultados."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import time

from core_link import PineCore, symbol_address
from netplay import state_tag
from pine import Pine
from un6_selection import LocalSelection, STAGES, UN6_ORIGINAL_STATE_TAG

ROOT = Path(__file__).resolve().parents[1]


def roster():
    catalog = json.loads((ROOT / 'docs/un6/competitivo.json').read_text(encoding='utf-8'))
    return {item['code']: (int(cid), item) for cid, item in catalog.items()}


def prepare(pine, state, first, second, stage_id):
    if stage_id not in STAGES:
        raise ValueError('Escenario no permitido')
    tag = state_tag(state)
    if tag != UN6_ORIGINAL_STATE_TAG or pine.game_crc() != '688C83D6':
        raise ValueError('Se necesita el estado original de UN6 A35')
    # PINE carga por número de ranura. Comprobar el archivo antes de cargarlo.
    if state.name != 'SLUS-55606 (688C83D6).09.p2s':
        raise ValueError('Se requiere el archivo de la ranura 9 de PCSX2')
    core = PineCore(symbol_address(path=ROOT / 'symbols_un6.json'), pine=pine)
    selector = LocalSelection(core, pine, tag)
    pine.load_state(9)
    time.sleep(.8)
    selector.begin()
    selector.characters(first[1], second[1])
    cursors = selector.no_support((first[0], second[0]))
    selector.open_stages()
    selector.stage(stage_id)
    return cursors


def main():
    players = roster()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('estado', type=Path, help='Archivo de la ranura 9 activa de PCSX2')
    parser.add_argument('j1', choices=players)
    parser.add_argument('j2', choices=players)
    parser.add_argument('mapa', type=int, choices=STAGES)
    parser.add_argument('--local', required=True, action='store_true',
                        help='Recargar la ranura 9 en una sesión local sin partida en curso')
    args = parser.parse_args()
    with closing(Pine().connect()) as pine:
        prepare(pine, args.estado, players[args.j1], players[args.j2], args.mapa)
    print(args.j1, 'vs', args.j2, '· Nenhum ·', STAGES[args.mapa])


if __name__ == '__main__':
    main()
