"""Foreground host service entry point, intentionally independent of Kivy."""
from contextlib import suppress
import json
import os
from pathlib import Path
import sys
import time

from backend import configure_storage
from mobile_locale import set_language, tr


def show_notification(transport='direct', role='host', message=None, incoming=False):
    # p4a's default channel has IMPORTANCE_NONE. Use a visible, ongoing channel
    # for this user-started network session instead of an invisible notification.
    from jnius import autoclass
    service = autoclass('org.kivy.android.PythonService').mService
    Context = autoclass('android.content.Context')
    Channel = autoclass('android.app.NotificationChannel')
    Manager = autoclass('android.app.NotificationManager')
    manager = service.getSystemService(Context.NOTIFICATION_SERVICE)
    channel_id = 'un5_netplay_host'
    manager.createNotificationChannel(Channel(channel_id, tr('Partida Naruto Netplay'), Manager.IMPORTANCE_LOW))
    intent = service.getPackageManager().getLaunchIntentForPackage(service.getPackageName())
    PendingIntent = autoclass('android.app.PendingIntent')
    pending = PendingIntent.getActivity(service, 0, intent,
                                       PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)
    Builder = autoclass('android.app.Notification$Builder')
    if message is None:
        message = (tr('Coordinando turnos con Django') if role == 'koth'
                   else tr('Conectando como espectador…') if role == 'watch'
                   else tr('CLIENTE P2 · Conectando a P1. Mantén ARMSX2 visible y reanudado.') if role == 'guest'
                   else tr('Sala UN5 · esperando jugador 2') if transport in ('server', 'p2p')
                   else tr('Esperando jugador 2 · UDP 47400'))
    notification = (Builder(service, channel_id).setSmallIcon(service.getApplicationInfo().icon)
                    .setContentTitle('Naruto Netplay · ' + ({'host': 'Host P1', 'guest': tr('Cliente P2'), 'koth': 'KOTH', 'watch': tr('Espectador'), 'tournament': 'Torneos'}[role]))
                    .setContentText(message)
                    .setContentIntent(pending).setOngoing(True).build())
    service.startForeground(1, notification)
    if incoming:
        restart_channel, title = {
            'koth': ('un5_koth_turn', 'Monte Myōboku'),
            'tournament': ('un5_tournament_turn', 'Torneos'),
        }.get(role, ('un5_netplay_restart', tr('Solicitar reinicio')))
        manager.createNotificationChannel(Channel(restart_channel, title, Manager.IMPORTANCE_HIGH))
        alert = (Builder(service, restart_channel).setSmallIcon(service.getApplicationInfo().icon)
                 .setContentTitle('Naruto Netplay').setContentText(message).setContentIntent(pending)
                 .setAutoCancel(True).build())
        manager.notify(2, alert)
    else:
        manager.cancel(2)


def finish_match_window(session):
    from jnius import autoclass
    service = autoclass('org.kivy.android.PythonService').mService
    autoclass('org.un5.narutonetplay.MatchWindow').complete(service, session)


def main(*, ranked_api=None):
    import fcntl
    config = json.loads(os.environ['PYTHON_SERVICE_ARGUMENT'])
    configure_storage(config['directory'])
    set_language(config.get('language'))
    from appdata import write_json
    from host import run_host
    status_path = Path(config['directory']) / 'host-status.json'
    lock = (Path(config['directory']) / 'host.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return
    terminal_message = ''
    confirmed = False
    mapping_status = ''
    from pvp_restart import MESSAGES, paths as restart_paths
    from spectator import invitation_path
    transient = (*restart_paths(config['stop_file']), invitation_path(config['stop_file']))

    from threading import Lock
    status_lock = Lock()
    timeline = []
    route = ''

    def report(state, message):
        with status_lock:
            write_status(state, message)
        if 'ranked' in config and state in ('playing', 'preparing') and str(message).startswith('UN6 FT3'):
            with suppress(Exception):
                show_notification(config.get('transport'), config.get('role'), message)

    def write_status(state, message):
        if not timeline or timeline[-1] != state:
            timeline.append(state)
            del timeline[:-8]
        room_id = config.get('room_id', '') if config.get('role') == 'guest' else ''
        if 'ranked' not in config and config.get('transport') in ('server', 'p2p') and config.get('role', 'host') == 'host':
            try:
                room_id = json.loads((Path(config['directory']) / 'host-room.json').read_text()).get('room_id', '')
            except (OSError, ValueError):
                pass
        if mapping_status and state in ('waiting', 'playing'):
            message = str(message) + '\n' + mapping_status
        if room_id and state in ('waiting', 'playing'):
            message = tr('Sala UN5: {room}', room=room_id) + '\n' + str(message)
        write_json(status_path, {'phase': state, 'timeline': timeline, 'route': route, 'ranked_id': config.get('ranked_id'),
                                 'ranked_confirmed': confirmed, 'message': str(message)[-1800:],
                                 'room_id': room_id, 'transport': config.get('transport', 'direct'),
                                 'role': config.get('role', 'host'),
                                 'tournament': bool(config.get('fixture')),
                                 'koth_event_id': config.get('koth_event_id'),
                                 'koth_observing': bool(config.get('observing')),
                                 'koth_board': config.get('koth_board'),
                                 'time': time.time(), 'pid': os.getpid(),
                                 'pine_slot': config['pine_slot']}, private=True)

    class StatusOutput:
        def __init__(self, output):
            self.output, self.pending = output, ''
        def write(self, text):
            nonlocal terminal_message, mapping_status, route
            self.output.write(text)
            self.pending = (self.pending + text)[-4000:]
            while '\n' in self.pending:
                line, self.pending = self.pending.split('\n', 1)
                if config.get('role') == 'koth':
                    if line.startswith('connection: '):
                        path = line.removeprefix('connection: ').strip()
                        config['koth_path'] = '' if path == 'connecting' else path
                    continue
                if config.get('role') == 'watch' and line.startswith(('Espectador:', 'ESPECTADOR:')):
                    if line.startswith('ESPECTADOR:'):
                        report('playing', tr('Reproduciendo el combate.'))
                    else:
                        terminal_message = line
                        report('waiting', line)
                elif line.startswith('PVP_RESTART_STATE '):
                    continue
                elif line.startswith('PVP_RESTART '):
                    phase = line.split()[-1]
                    message = MESSAGES.get(phase, 'Partida activa.')
                    if phase == 'reloading':
                        message = 'Vuelve a ARMSX2 y pulsa Reanudar.'
                    with suppress(Exception):
                        show_notification(config.get('transport', 'direct'), config.get('role', 'host'), tr(message),
                                          incoming=phase == 'incoming')
                elif line.startswith('failed: P2P'):
                    terminal_message = line.removeprefix('failed: ')
                elif line.startswith('NAT-PMP:'):
                    mapping_status = line
                elif line.startswith('P2P:'):
                    report('waiting', line)
                elif line.startswith(('PvP:', 'ZeroTier: conexión agotada.')):
                    terminal_message = line
                elif config.get('fixture') and line.startswith(('ZeroTier: rival:', 'ZeroTier: punto guardado.')):
                    turn = line.startswith('ZeroTier: rival:')
                    message = 'Tu cruce · ' + line.split(': ', 2)[2] if turn else line.split('. ', 1)[1]
                    report('waiting', message)
                    with suppress(Exception):
                        show_notification(role='tournament', message=message, incoming=turn)
                elif line.startswith(('ZeroTier:', 'Prueba P2P:', 'IPv6:', 'connection: IPv6 directo')):
                    report('waiting', line)
                elif line.startswith(('No se pudo coordinar el cruce', 'Torneo: completaste tus cruces', 'Torneo: serie completada',
                                      'Torneo: conexión cerrada', 'Torneo: el cruce inicial')):
                    terminal_message = line
                elif line.startswith('host: waiting'):
                    report('waiting', 'HOST P1 · UDP 47400\n' + line)
                elif line.startswith('host: room '):
                    report('waiting', tr('HOST P1 · Sala publicada en el servidor UN5. Esperando jugador 2.'))
                elif line in ('connection: P2P directo', 'connection: Netplay (relay)'):
                    route = line.removeprefix('connection: ')
                    report('waiting', tr('Conexión P2P directa') if route == 'P2P directo' else route)
                elif line.startswith('guest:'):
                    report('waiting', 'CLIENTE P2 · ' + line)
                elif line.startswith('waiting for the other PC'):
                    report('waiting', tr('CLIENTE P2 · Conectando a P1. Mantén ARMSX2 visible y reanudado.')
                           if config.get('role') == 'guest' else
                           tr('HOST P1 · Esperando jugador 2. Mantén ARMSX2 visible y reanudado.')
                           if config.get('transport') in ('server', 'p2p') else
                           tr('HOST P1 · Esperando jugador 2 en UDP 47400. Mantén ARMSX2 visible y reanudado.'))
                elif line.startswith('frame='):
                    report('playing', f'{route} · {line}' if route else line)
            return len(text)
        def flush(self):
            self.output.flush()

    output = sys.stdout
    sys.stdout = StatusOutput(output)
    overlay = presence = None
    try:
        for path in transient:
            path.unlink(missing_ok=True)
        if 'ranked' in config:
            show_notification(role=config['role'], message=tr('UN6 FT3 · Preparando la serie…'))
        else:
            show_notification(config.get('transport', 'direct'), config.get('role', 'host'))
        from floating import create_overlay
        overlay = create_overlay(config)
        if config.get('community'):
            from presence import start_presence
            presence = start_presence()
        if 'ranked' in config:
            from discord_auth import api_call
            from ranked_series import service_series
            from appdata import load_session
            terminal_message = service_series(config, report, ranked_api or api_call, load_session)
            confirmed = True
            code = 0
        elif config.get('role') == 'koth':
            from koth import run_koth
            def notify_turn(message):
                with suppress(Exception):
                    show_notification(role='koth', message=message, incoming=True)
            code = run_koth(config, report, notify_turn)
        else:
            message = {'guest': 'CLIENTE P2 · Conectando a P1. Mantén ARMSX2 visible y reanudado.',
                       'watch': 'Conectando como espectador…'}.get(config.get('role'),
                                                                'Host P1 iniciando. Vuelve a ARMSX2 y pulsa Reanudar.')
            report('starting', tr(message))
            code = run_host(config, report)
        report('stopped' if code == 0 else 'error',
               terminal_message or tr('Sesión finalizada (código {code}).', code=code))
    except InterruptedError as error:
        report('stopped', tr(str(error)))
    except BaseException as error:
        report('error', tr(str(error)))
    finally:
        if presence is not None:
            presence.set()
        with suppress(Exception):
            from jnius import autoclass
            service = autoclass('org.kivy.android.PythonService').mService
            if service is not None:
                context = autoclass('android.content.Context')
                service.getSystemService(context.NOTIFICATION_SERVICE).cancel(2)
        try:
            if overlay is not None:
                with suppress(Exception):
                    overlay.close()
            if config.get('ranked_id'):
                with suppress(OSError):
                    Path(config['stop_file']).unlink(missing_ok=True)
            for path in transient:
                with suppress(OSError):
                    path.unlink(missing_ok=True)
        finally:
            sys.stdout = output
            lock.close()
            if config.get('match_window'):
                try:
                    finish_match_window(config['match_window'])
                except Exception as error:
                    print('ARMSX2: no se pudo solicitar el cierre:', error, file=sys.stderr)


if __name__ == '__main__':
    main()
