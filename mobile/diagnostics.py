"""Read-only Android checks, with explicit repair of private downloads."""
from pathlib import Path
import re
import time

from discord_auth import api_call
from netlink import default_file

if __package__:
    from . import emulator, host
    from .backend import load_preferences
    from .mobile_locale import tr
else:
    import emulator
    import host
    from backend import load_preferences
    from mobile_locale import tr


def history(directory):
    state = load_preferences(Path(directory) / 'host-status.json')
    names = dict(starting='Inicio', preparing='Preparación', waiting='Espera',
                 playing='En partida', stopping='Cerrando', stopped='Fin', error='Error')
    phases = state.get('timeline')
    if not isinstance(phases, list):
        phases = [state.get('phase')]
    steps = [tr(names[p]) for p in phases[-8:] if isinstance(p, str) and p in names]
    if not steps:
        return tr('Sin historial.')
    route = state.get('route')
    if route in ('P2P directo', 'Netplay (relay)'):
        steps.append(tr(route))
    return tr('Última sesión') + ' · ' + ' → '.join(steps)


def pine_status(slot, game):
    try:
        port = int(slot)
        if not 1 <= port <= 65535:
            raise ValueError
    except (TypeError, ValueError):
        return tr('Puerto inválido')
    crc = emulator.probe(port)
    if crc is None:
        time.sleep(.3)
        crc = emulator.probe(port)
    if crc is None:
        return tr('Activa PINE y reanuda ARMSX2.')
    if not crc:
        return tr('Abre el juego.')
    if crc != host.GAMES[game]:
        return tr('CRC incorrecto. Se espera {crc}.', crc=host.GAMES[game])
    return 'OK · ' + crc


def inspect_game(directory, game, device, uri, slot, repair=False):
    lines = []
    if repair:
        try:
            host.prepare_files(directory, game)
            lines.append(tr('Archivos verificados.'))
        except Exception:
            lines.append(tr('Falló la reparación. Revisa la red y el espacio libre.'))
    try:
        device.intent()
        lines.append('ARMSX2 · OK')
    except Exception:
        lines.append(tr('ARMSX2 no disponible.'))
    missing = not uri
    if uri:
        try:
            device.document(uri)
        except Exception:
            missing = True
    lines.append('ISO/CHD · ' + (tr('Elige el archivo de nuevo.') if missing else 'OK'))
    try:
        lines.append('PINE · ' + pine_status(slot, game))
    except Exception:
        lines.append(tr('No se pudo consultar PINE.'))
    try:
        info = api_call(host.SERVER, 'GET', '/default', timeout=3)
        if not isinstance(info, dict) or not all(
                re.fullmatch('[a-f0-9]{16}', str(info.get(k))) for k in ('state', 'symbols')):
            raise ValueError
        lines.append('HTTPS · OK')
    except Exception:
        info = {}
        lines.append(tr('Servidor HTTPS sin verificar. Revisa la red.'))
    damaged = False
    if info or game == 'un6':
        for kind, label, path in zip(('state', 'symbols'), ('Estado', 'Símbolos'), host.paths(directory, game)):
            _, expected = default_file(host.SERVER, game, kind, info)
            try:
                ok = host.file_tag(path) == expected
            except OSError:
                ok = False
            damaged |= not ok
            lines.append(tr(label) + ' · ' + ('OK' if ok else tr('Falta o no coincide')))
    else:
        lines.append(tr('Archivos sin verificar.'))
    lines.append(history(directory))
    return '\n'.join(lines), damaged, missing
