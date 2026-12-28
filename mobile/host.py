"""Android host orchestration; all gameplay and wire logic stays in netplay.py."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen

if __package__:
    from .backend import state_slot, validate_address
    from .mobile_locale import tr
else:
    from backend import state_slot, validate_address
    from mobile_locale import tr

SERVER = 'https://un5netplay.duckdns.org'
GAMES = {'un5': 'C071D4C1', 'un6': '688C83D6'}
ACTIVE = {'starting', 'preparing', 'waiting', 'playing', 'stopping'}


def file_tag(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def paths(directory, game):
    if game not in GAMES:
        raise ValueError(tr('Selecciona UN5 o UN6.'))
    root = Path(directory) / 'host' / game
    return root / 'match.p2s', root / 'symbols.json'


def prepare_files(directory, game, *, expected_state_tag=None):
    from discord_auth import AccountError
    from http.client import IncompleteRead
    from urllib.error import HTTPError, URLError

    try:
        return _prepare_files(directory, game, expected_state_tag=expected_state_tag)
    except (AccountError, URLError, TimeoutError, ConnectionError, IncompleteRead) as exc:
        if isinstance(exc, (AccountError, HTTPError)):
            if exc.code not in (0, 408, 502, 503, 504):
                raise
        elif isinstance(exc, URLError) and not isinstance(exc.reason, (TimeoutError, ConnectionError)):
            raise
    time.sleep(0.4)
    return _prepare_files(directory, game, expected_state_tag=expected_state_tag)


def _prepare_files(directory, game, *, expected_state_tag):
    from discord_auth import api_call, ssl_context
    from netlink import default_file
    state, symbols = paths(directory, game)
    info = {} if game == 'un6' else api_call(SERVER, 'GET', '/default')
    for kind, destination in (('state', state), ('symbols', symbols)):
        url, expected = default_file(SERVER, game, kind, info)
        if kind == 'state' and expected_state_tag is not None and expected != expected_state_tag:
            raise ValueError(tr('El estado anunciado por el anfitrión no está disponible para este juego.'))
        if not isinstance(expected, str) or len(expected) != 16 or any(c not in '0123456789abcdef' for c in expected):
            raise ValueError(tr('El servidor no publicó un identificador válido para {kind}', kind=kind))
        if destination.exists() and file_tag(destination) == expected:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_suffix('.part')
        try:
            digest, total = hashlib.sha256(), 0
            request = Request(url, headers={'User-Agent': 'UN5Mobile/0.2'})
            with urlopen(request, timeout=30, context=ssl_context()) as response, temp.open('wb') as output:
                while chunk := response.read(65536):
                    total += len(chunk)
                    if total > (128 * 1024 * 1024 if kind == 'state' else 1024 * 1024):
                        raise ValueError(tr('El archivo excede el tamaño esperado.'))
                    digest.update(chunk)
                    output.write(chunk)
            if digest.hexdigest()[:16] != expected:
                raise ValueError(tr('La descarga no coincide con el archivo publicado: {kind}', kind=kind))
            if kind == 'symbols':
                table = json.loads(temp.read_text())
                if not isinstance(table, dict) or not {'g_np', 'g_np_report'} <= table.keys():
                    raise ValueError(tr('Los símbolos no contienen NetPad.'))
            os.replace(temp, destination)
        finally:
            temp.unlink(missing_ok=True)
    return state, symbols


def zerotier_guest_state(game, host, announced_tag=None):
    from netlink import UN6_ORIGINAL_STATE_TAG
    from rooms import ZEROTIER_GAME_PORT
    from statesync import StateError, advertised_tag

    tag = announced_tag
    if tag is None:
        try:
            tag = advertised_tag(host, ZEROTIER_GAME_PORT)
        except StateError:
            pass
    if game == 'un6':
        if tag not in (None, UN6_ORIGINAL_STATE_TAG):
            raise ValueError(tr('UN6 requiere el estado original.'))
        return UN6_ORIGINAL_STATE_TAG
    return tag


def supports_port_reservation(config):
    if config.get('fixture') or config.get('ranked') or config.get('trial_dir'):
        return False
    role = config.get('role', 'host')
    mode = config.get('transport')
    return ((mode == 'p2p' and role in ('host', 'guest'))
            or (mode == 'challenge' and role == 'host'))


def session_arguments(config):
    from netlink import DEFAULT_SERVER, DEFAULT_API_URL
    state, symbols = paths(config['directory'], config['game'])
    transport = config.get('transport', 'direct')
    if transport not in ('direct', 'server', 'p2p', 'private-test', 'challenge', 'ipv6'):
        raise ValueError(tr('Modo de conexión desconocido.'))
    role = config.get('role', 'host')
    if role not in ('host', 'guest', 'watch'):
        raise ValueError(tr('Rol desconocido.'))
    slot = int(config['pine_slot'])
    if not 1 <= slot <= 65535:
        raise ValueError(tr('Puerto PINE inválido.'))
    if role == 'watch':
        return ['--symbols', str(symbols), '--pine-slot', str(slot), '--stop-file', config['stop_file'],
                'watch', '--state', str(state), '--preloaded-state', '--follow-pvp', '--connect', config['endpoint']]
    args = ['--symbols', str(symbols), '--pine-slot', str(slot), '--stop-file', config['stop_file'],
            role, '--state', str(state), '--delay', '3', '--auto-delay',
            '--nick', config.get('nick', 'Player1')]
    args += ['--port', '47400'] if role == 'host' else ['--bind-port', '0']
    if config.get('nat_pmp') is True and supports_port_reservation(config):
        args.append('--nat-pmp')
    if config.get('trial_dir') and transport != 'challenge':
        args += ['--session-epoch', config['session_epoch']]
    if transport == 'ipv6':
        import ipv6_link
        ipv6_link.parse(config['ipv6_invite'])
        return args + ['--server', '', '--ipv6']
    if transport == 'challenge':
        from netlink import test_code
        if config.get('fixture'):
            raise ValueError('El reto no admite cruces de torneo.')
        args += ['--server', '', '--private-test', test_code(config['test_code'])]
        return args + (['--no-announce', '--no-share-state'] if role == 'host' else [])
    if transport == 'private-test':
        from netlink import test_code
        if role != 'guest' or config.get('fixture'):
            raise ValueError('La prueba móvil requiere P2.')
        args[args.index('--nick') + 1] = 'Android P2'
        return args + ['--server', '', '--private-test', test_code(config['test_code'])]
    if config.get('spectators') and not config.get('fixture') and (role == 'host' or transport != 'direct'):
        args += ['--pvp-spectators', config['game']]
        if transport != 'direct' and config.get('address'):
            args += ['--pvp-spectator-address', config['address']]
    if role == 'host':
        if transport == 'direct' and config.get('address') and config.get('announce_zerotier') and not config.get('fixture'):
            args += ['--announce-zerotier', config['game'], '--share-zerotier-state']
        else:
            args += ['--no-announce']
    if transport != 'direct':
        args += ['--server', DEFAULT_SERVER, '--api-url', DEFAULT_API_URL]
        args.append({'p2p': '--p2p-auto', 'server': '--relay-only'}[transport])
        if role == 'host':
            room = (Path(config['trial_dir']) / 'room.json' if config.get('trial_dir')
                    else Path(config['directory']) / 'host-room.json')
            return args + ['--room-file', str(room)]
        room = str(config.get('room_id', '')).strip()
        if not room or len(room) > 64 or not all(c.isalnum() or c in '-_' for c in room):
            raise ValueError(tr('Selecciona una sala válida del servidor.'))
        return args + ['--room', room] + ([] if config.get('trial_dir') else ['--fetch-state'])
    preference = config.get('fixture_transport', 'direct-only') if config.get('round_robin') and config.get('fixture') else 'direct-only'
    bind = validate_address(config['address']) if preference != 'relay' and config.get('address') else '0.0.0.0'
    args += ['--zerotier', '--bind-address', bind, '--server', '']
    if fixture := config.get('fixture'):
        if bind == '0.0.0.0' and preference != 'relay':
            raise ValueError(tr('El cruce necesita una dirección local de ZeroTier.'))
        args += ['--tournament-fixture', str(fixture['event_id']), str(fixture['fixture_id']),
                 '--api-url', config['url'], '--fixture-game', config['game']]
        if config.get('round_robin'):
            args += ['--round-robin', '--fixture-transport', preference]
        return args + (['--no-share-state'] if role == 'host' else [])
    if role == 'guest':
        args += ['--connect', validate_address(config.get('host_ip', '')) + ':47400']
    return args


def host_arguments(config):
    return session_arguments(dict(config, role='host'))


def client_arguments(config):
    return session_arguments(dict(config, role='guest'))


def ensure_controllers(client):
    """Both virtual ports must exist; local input remains on pad 1 on either peer."""
    changed = []
    for section in ('Pad1', 'Pad2'):
        value = client.armsx2_get_setting(section, 'Type')
        if value in ('', 'None', 'NotConnected'):
            client.armsx2_set_setting(section, 'Type', 'DualShock2')
            changed.append(section)
        elif value != 'DualShock2':
            raise ValueError(tr('{section}: selecciona DualShock 2 en ARMSX2 (actual: {value}).', section=section, value=value))
    return changed


def wait_for_match(config, report, *, on_loaded=None):
    from core_link import PineCore, resolve_base
    from pine import Pine, PineError
    from netlink import UN6_ORIGINAL_STATE_TAG
    slot = state_slot(config['game'], config.get('variant'))
    state, symbols = paths(config['directory'], config['game'])
    un6 = config['game'] == 'un6'
    if un6 and file_tag(state) != UN6_ORIGINAL_STATE_TAG:
        raise ValueError(tr('UN6 requiere el estado original.'))
    deadline = time.monotonic() + 90
    loaded, configured, last, last_report = False, False, '', 0.0
    while time.monotonic() < deadline and not Path(config['stop_file']).exists():
        client = Pine(int(config['pine_slot']), timeout=2, transport='tcp')
        try:
            client.connect()
            status = client.status()
            if status == 2:
                raise ValueError(tr('Abre Naruto en ARMSX2.'))
            if client.game_crc() != GAMES[config['game']]:
                raise ValueError(tr('El juego abierto no coincide con el seleccionado.'))
            if Path(config['stop_file']).exists():
                break
            if not configured:
                ensure_controllers(client)
                configured = True
            if not loaded:
                # ARMSX2 displays slots starting at 1, while PINE starts at 0.
                if Path(config['stop_file']).exists():
                    break
                report('preparing', tr('Cargando {game} desde el slot {slot} de ARMSX2…',
                                       game=config['game'].upper(), slot=slot))
                client.load_state(slot - 1)
                loaded = True
                if on_loaded:
                    on_loaded()
                time.sleep(1.5)
            base, _, _ = resolve_base(client, symbols)
            if not PineCore(base, pine=client, serial=None).frozen():
                raise ValueError(tr('Falta el estado compartido preparado en el slot {slot} de ARMSX2.', slot=slot))
            if un6 and client.read(0xA19A34, 4) != 0x0C07FA84:
                raise ValueError(tr('El estado de UN6 en el slot {slot} de ARMSX2 no coincide con el de esta partida.', slot=slot))
            if Path(config['stop_file']).exists():
                break
            return
        except (PineError, OSError, RuntimeError, ValueError, KeyError) as error:
            last = str(error)
            if time.monotonic() - last_report >= 3:
                report('preparing', tr('Vuelve a ARMSX2 y pulsa Reanudar.') + ' ' + last)
                last_report = time.monotonic()
        finally:
            client.close()
        time.sleep(0.5)
    if Path(config['stop_file']).exists():
        raise InterruptedError(tr('Creación cancelada.'))
    raise RuntimeError(tr('No se pudo preparar NetPad en 90 s. {detail}', detail=last))


def run_host(config, report):
    """Runs in its own Android service process; never in the Kivy activity."""
    import netplay
    argv = session_arguments(config)
    if config.get('transport') == 'ipv6':
        os.environ['UN5_IPV6_INVITE'] = config['ipv6_invite']
    state, symbols = paths(config['directory'], config['game'])
    if not state.is_file() or not symbols.is_file():
        raise ValueError(tr('Prepara primero los archivos compartidos.'))
    if config.get('transport') in ('server', 'p2p'):
        from appdata import load_session, clear_session
        from discord_auth import api_call, AccountError, account_game_nick
        token, account = load_session()
        if token:
            try:
                account = api_call(SERVER, 'GET', '/accounts/me', token=token)
            except AccountError as error:
                if error.code == 401:
                    clear_session()
                raise RuntimeError(tr('No se pudo verificar Discord. Revisa la sesión en la pestaña Discord.')) from None
            os.environ['UN5_NETPLAY_SESSION'] = token
            config = dict(config, nick=account_game_nick(account) or config.get('nick', 'Android P1'))
            argv = session_arguments(config)
        else:
            os.environ.pop('UN5_NETPLAY_SESSION', None)
            if config.get('role') == 'guest':
                raise ValueError(tr('Inicia sesión con Discord para entrar al servidor principal.'))
        if config.get('role') == 'guest':
            from netlink import Api, DEFAULT_API_URL
            room = Api(DEFAULT_API_URL).get_room(config['room_id'])
            if room.get('tag') != file_tag(state):
                raise ValueError(tr('La sala no usa el estado del juego seleccionado.'))
    elif config.get('transport') not in ('private-test', 'challenge', 'ipv6'):
        from appdata import load_session
        token, _ = load_session()
        if config.get('fixture') and not token:
            raise ValueError(tr('Inicia sesión con Discord para conectar al cruce.'))
        if token:
            os.environ['UN5_SCOREBOARD_SESSION'] = token
        else:
            os.environ.pop('UN5_SCOREBOARD_SESSION', None)
    # Android detection is built into Pine. No subprocess executable is required.
    loaded = False

    def mark_loaded():
        nonlocal loaded
        loaded = True

    def prepare():
        wait_for_match(config, report, on_loaded=mark_loaded)
        report('preparing', tr('Estado, mandos y hook comprobados. Conectando…'))
        return True

    observing = config.get('role') == 'watch'
    try:
        if not config.get('fixture') and not observing:
            prepare()
        if observing:
            os.environ['UN5_SPECTATOR_KEY'] = config['spectator_key']
            return netplay.main(argv, prepare_watch=prepare)
        if config.get('fixture'):
            os.environ['UN5_FIXTURE_LOGIN'] = token
        if config.get('fixture'):
            return netplay.main(argv, prepare_fixture=prepare)
        if config.get('trial_dir'):
            return netplay.main(argv, android_trial=config['trial_dir'])
        return netplay.main(argv, prepare_restart=prepare)
    finally:
        if observing:
            os.environ.pop('UN5_SPECTATOR_KEY', None)
        if config.get('fixture'):
            os.environ.pop('UN5_FIXTURE_LOGIN', None)
        if loaded:
            release_controls(config, symbols, report)


def release_controls(config, symbols, report):
    # The UI can freeze ARMSX2 while stopping. Retry release after the user
    # returns, rather than leaving the game's NetPad barrier armed forever.
    from core_link import NP_MAGIC, PineCore, resolve_base
    from pine import Pine, PineError
    report('stopping', tr('Liberando controles. Mantén ARMSX2 visible…'))
    deadline = time.monotonic() + 30
    released = False
    while time.monotonic() < deadline:
        client = Pine(int(config['pine_slot']), timeout=2, transport='tcp')
        try:
            client.connect()
            if client.game_crc() != GAMES[config['game']]:
                break
            base, _, _ = resolve_base(client, symbols)
            core = PineCore(base, pine=client, serial=None)
            if core.get('magic') != NP_MAGIC:
                break
            core.put('hold', 0)
            core.stop()
            released = True
            break
        except (PineError, OSError, RuntimeError, ValueError):
            pass
        finally:
            client.close()
        time.sleep(0.5)
    if not released:
        raise RuntimeError(tr('No se pudieron liberar los controles. Abre ARMSX2 y recarga un estado o reinicia el juego.'))
