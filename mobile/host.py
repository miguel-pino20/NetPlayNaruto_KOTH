"""Android host orchestration; all gameplay and wire logic stays in netplay.py."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen

if __package__:
    from .backend import validate_address
    from .mobile_locale import tr
else:
    from backend import validate_address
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


def session_arguments(config):
    from netlink import DEFAULT_SERVER, DEFAULT_API_URL
    state, symbols = paths(config['directory'], config['game'])
    transport = config.get('transport', 'direct')
    if transport not in ('direct', 'server'):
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
    if config.get('spectators') and not config.get('fixture') and (role == 'host' or transport == 'server'):
        args += ['--pvp-spectators', config['game']]
        if transport == 'server' and config.get('address'):
            args += ['--pvp-spectator-address', config['address']]
    if role == 'host':
        if transport == 'direct' and config.get('address') and config.get('announce_zerotier') and not config.get('fixture'):
            args += ['--announce-zerotier', config['game'], '--share-zerotier-state']
        else:
            args += ['--no-announce']
    if transport == 'server':
        args += ['--server', DEFAULT_SERVER, '--api-url', DEFAULT_API_URL, '--relay-only']
        if role == 'host':
            return args + ['--room-file', str(Path(config['directory']) / 'host-room.json')]
        room = str(config.get('room_id', '')).strip()
        if not room or len(room) > 64 or not all(c.isalnum() or c in '-_' for c in room):
            raise ValueError(tr('Selecciona una sala válida del servidor.'))
        return args + ['--room', room, '--fetch-state']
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


def wait_for_match(config, report):
    from core_link import PineCore, resolve_base
    from pine import Pine, PineError
    from netlink import UN6_ORIGINAL_STATE_TAG
    state, symbols = paths(config['directory'], config['game'])
    un6 = config['game'] == 'un6'
    if un6 and file_tag(state) != UN6_ORIGINAL_STATE_TAG:
        raise ValueError(tr('UN6 requiere el estado original.'))
    slot = 1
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
            if not configured:
                ensure_controllers(client)
                configured = True
            if not loaded:
                # ARMSX2 displays slots starting at 1, while PINE starts at 0.
                client.load_state(slot - 1)
                loaded = True
                time.sleep(1.5)
            base, _, _ = resolve_base(client, symbols)
            if not PineCore(base, pine=client, serial=None).frozen():
                raise ValueError(tr('Falta el estado compartido preparado en el slot {slot} de ARMSX2.', slot=slot))
            if un6 and client.read(0xA19A34, 4) != 0x0C07FA84:
                raise ValueError(tr('El estado de UN6 en el slot {slot} de ARMSX2 no coincide con el de esta partida.', slot=slot))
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


class FileSignal:
    def __init__(self, path):
        self.path = Path(path)

    def is_set(self):
        return self.path.exists()

    def clear(self):
        self.path.unlink(missing_ok=True)


def wait_for_accel2(config, cancelled, report):
    from check_accel2_pad_probe import validate_game, validate_probe
    from pine import Pine, PineError

    deadline = time.monotonic() + 90
    load_requested = controllers_ready = False
    last_error = ''
    next_report = 0
    while time.monotonic() < deadline and not cancelled.is_set():
        pine = Pine(int(config['pine_slot']), timeout=2, transport='tcp')
        try:
            pine.connect()
            validate_game(pine)
            if not controllers_ready:
                ensure_controllers(pine)
                controllers_ready = True
            if not load_requested:
                pine.load_state(0)  # Slot 1 visible en ARMSX2.
                load_requested = True
                time.sleep(1.5)
            if validate_probe(pine):
                return
            last_error = tr('Vuelve a cargar el estado de prueba para activar la espera.')
        except (PineError, OSError, ValueError) as error:
            last_error = str(error)
        finally:
            pine.close()
        if time.monotonic() >= next_report:
            report('preparing', tr('Vuelve a ARMSX2 y pulsa Reanudar.') + ' ' + last_error)
            next_report = time.monotonic() + 3
        time.sleep(.5)
    if cancelled.is_set():
        raise InterruptedError(tr('Creación cancelada.'))
    raise RuntimeError(tr('Instala el estado de ACC2 en el slot 1 de ARMSX2. {detail}', detail=last_error))


def run_accel2(config, report):
    from appdata import write_json
    from build_accel2_sync_state import HOLD, MODE
    from check_accel2_pad_probe import PROBE_PORT, connect_peer, validate_probe
    from pine import Pine, PineError

    role = config.get('role')
    if config.get('transport') != 'direct' or role not in ('host', 'guest'):
        raise ValueError(tr('ACC2 solo está disponible para pruebas directas por ZeroTier.'))
    address = validate_address(config['address'])
    peer = validate_address(config['host_ip']) if role == 'guest' else None
    if peer == address:
        raise ValueError(tr('Introduce la IPv4 asignada por ZeroTier.'))
    root = Path(config['directory'])
    cancelled = FileSignal(config['stop_file'])
    mark_requested = FileSignal(root / 'acc2.mark')
    mark_requested.clear()
    delay = None

    def connected(frames):
        nonlocal delay
        delay = frames
        waiting(False)

    def waiting(is_waiting):
        message = tr('ACC2 conectado. Tu mando principal controla a {player}. Retardo: {delay} cuadros.',
                     player='P1' if role == 'host' else 'P2', delay=delay)
        if is_waiting:
            message += '\n' + tr('Esperando al otro emulador…')
        report('playing', message)

    try:
        wait_for_accel2(config, cancelled, report)
        report('waiting', tr('ACC2 ZeroTier · {address}:{port}. Mantén ARMSX2 visible y reanudado.',
                            address=peer or address, port=PROBE_PORT))
        connect_peer(address, peer, int(config['pine_slot']), cancelled, connected, waiting,
                     state_slot=0, log_dir=root / 'logs' / 'acc2',
                     on_log=lambda path: write_json(root / 'acc2-log.json', {'name': path.name}, private=True),
                     mark_requested=mark_requested, pine_transport='tcp')
        return 0
    finally:
        if cancelled.is_set():
            report('stopping', tr('Liberando controles. Mantén ARMSX2 visible…'))
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                pine = Pine(int(config['pine_slot']), timeout=2, transport='tcp')
                try:
                    pine.connect()
                    validate_probe(pine)
                    pine.batch([('w', MODE, 0, 4), ('w', HOLD, 0, 4)])
                    break
                except (OSError, PineError):
                    time.sleep(.5)
                finally:
                    pine.close()


def run_host(config, report):
    """Runs in its own Android service process; never in the Kivy activity."""
    if config['game'] == 'acc2':
        return run_accel2(config, report)
    import netplay
    argv = session_arguments(config)
    state, symbols = paths(config['directory'], config['game'])
    if not state.is_file() or not symbols.is_file():
        raise ValueError(tr('Prepara primero los archivos compartidos.'))
    if config.get('transport') == 'server':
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
    else:
        from appdata import load_session
        token, _ = load_session()
        if config.get('fixture') and not token:
            raise ValueError(tr('Inicia sesión con Discord para conectar al cruce.'))
        if token:
            os.environ['UN5_SCOREBOARD_SESSION'] = token
        else:
            os.environ.pop('UN5_SCOREBOARD_SESSION', None)
    # Android detection is built into Pine. No subprocess executable is required.
    def prepare():
        wait_for_match(config, report)
        report('preparing', tr('Estado, mandos y hook comprobados. Conectando…'))
        return True

    observing = config.get('role') == 'watch'
    if not config.get('fixture') and not observing:
        prepare()
    try:
        if observing:
            os.environ['UN5_SPECTATOR_KEY'] = config['spectator_key']
            return netplay.main(argv, prepare_watch=prepare)
        if config.get('fixture'):
            os.environ['UN5_FIXTURE_LOGIN'] = token
        if config.get('fixture'):
            return netplay.main(argv, prepare_fixture=prepare)
        return netplay.main(argv, prepare_restart=prepare)
    finally:
        if observing:
            os.environ.pop('UN5_SPECTATOR_KEY', None)
        if config.get('fixture'):
            os.environ.pop('UN5_FIXTURE_LOGIN', None)
        # The UI can freeze ARMSX2 while stopping. Retry release after the user
        # returns, rather than leaving the game's NetPad barrier armed forever.
        from core_link import PineCore, resolve_base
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
