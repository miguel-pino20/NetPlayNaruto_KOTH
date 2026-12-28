"""FT3 coordinator for the Android host service."""
import hashlib
import json
import time
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import UUID

from appdata import write_json
from discord_auth import AccountError
from netlink import via_zerotier
from ranked_protocol import failure_reason, request
from un6_selection import validate_plan

if __package__:
    from .host import run_host, validate_address
else:
    from host import run_host, validate_address


def session_id(token):
    # The service reads credentials from private storage, never from the Intent.
    return hashlib.sha256(token.encode()).hexdigest()


def service_series(config, report, api, load_session):
    token, account = load_session()
    if not token or session_id(token) != config.get('ranked_owner'):
        raise InterruptedError('UN6: la sesión cambió antes de iniciar la serie.')
    config = dict(config, nick=(account or {}).get('nick') or 'Player')
    return run_series(config, report, api, lambda: token if load_session()[0] == token else None)


def match_config(config, series, folder):
    epoch = UUID(config['ranked']['offer']).hex
    method = series['method']
    role = {'p1': 'host', 'p2': 'guest'}[series['role']]
    match = dict(directory=config['directory'], game='un6', role=role,
                 pine_slot=config['pine_slot'], stop_file=config['stop_file'],
                 trial_dir=str(folder), session_epoch=epoch, nick=config.get('nick', 'Player'))
    if method == 'p2p':
        match.update(transport='challenge', test_code=epoch[:12])
    elif method == 'netplay':
        match.update(transport='server', room_id=series.get('endpoint'))
    elif method == 'zerotier':
        local = validate_address(config['address'])
        if role == 'guest' and not via_zerotier(local, (series['endpoint'], 47400)):
            raise ValueError('UN6: ruta ZeroTier inválida')
        match.update(transport='direct', address=local, host_ip=series.get('endpoint'))
    else:
        raise ValueError('UN6: ruta desconocida')
    return match


class Series:
    def __init__(self, folder, initial):
        self.folder = folder
        self.role, self.method = initial['role'], initial['method']
        self.plan = validate_plan(initial['plan'])
        self.epoch = 0
        self.score = [0, 0]
        write_json(folder / 'plan.json', self.plan)

    def apply(self, data):
        score, epoch = data['score'], data['epoch']
        if (data['role'] != self.role or data['method'] != self.method
                or validate_plan(data['plan']) != self.plan
                or not isinstance(score, list) or len(score) != 2
                or any(type(n) is not int or not old <= n <= 2 for old, n in zip(self.score, score))
                or data['fight'] != self.plan[sum(score)]
                or type(epoch) is not int or not 1 <= epoch <= 32
                or epoch not in (self.epoch, self.epoch + 1)
                or sum(score) - sum(self.score) > epoch - self.epoch or sum(score) >= epoch):
            raise ValueError('UN6: secuencia FT3 incompatible')
        if not self.epoch or score != self.score:
            write_json(self.folder / 'score.json', score)
            self.score = score
        if epoch != self.epoch:
            write_json(self.folder / f'fight-{epoch}.json', data['fight'])
            self.epoch = epoch
        if data.get('confirmed') is True:
            (self.folder / f'confirmed-{epoch}').touch()

    def progress(self, match, running):
        try:
            progress = json.loads((self.folder / 'progress.json').read_text())
        except (OSError, ValueError):
            progress = {}
        if not running:
            return dict(failure=progress.get('failure', 'closed'), source=progress.get('source', 'process'))
        if self.role == 'p1':
            if self.method == 'zerotier':
                progress['endpoint'] = match['address']
            elif self.method == 'netplay':
                with suppress(OSError, ValueError, KeyError):
                    room = json.loads((self.folder / 'room.json').read_text())
                    progress['endpoint'] = str(room['room_id'])
        return progress

    def result(self, data):
        if data['status'] != 'finished':
            raise RuntimeError('UN6 · ' + failure_reason(data))
        score, receipt = data['score'], data['receipt']
        if (data['role'] != self.role or not isinstance(score, list) or len(score) != 2
                or any(type(n) is not int or not old <= n <= 3 for old, n in zip(self.score, score))
                or max(score) != 3 or sum(score) != sum(self.score) + 1
                or not isinstance(receipt, dict)
                or any(type(receipt.get(k)) is not int for k in ('pc', 'coins'))):
            raise ValueError('UN6: resultado FT3 inválido')
        return f"UN6 FT3 · {self.role.upper()} · {score[0]}–{score[1]} · {receipt['pc']} PC · {receipt['coins']} monedas"


def run_series(config, report, api, session, *, play=run_host, sleep=time.sleep, now=time.monotonic):
    """Keep one netplay worker alive through all fights, including tied rounds."""
    reservation = config['ranked']
    owner = session()
    if not owner or not reservation['ticket']:
        raise ValueError('UN6: sesión requerida')
    stop = Path(config['stop_file'])
    ticket, offer = reservation['ticket'], reservation['offer']
    data = reservation['series']
    last = now()
    worker = match = None
    finished = False
    failure = []

    def game():
        try:
            play(match, report)
        except Exception:
            failure.append('boot')

    with TemporaryDirectory(dir=config['directory'], prefix='ft3-') as path:
        folder = Path(path)
        try:
            series = Series(folder, data)
            while True:
                if stop.exists() or session() != owner:
                    raise InterruptedError('UN6: serie cancelada')
                if data['status'] not in ('preparing', 'playing'):
                    result = series.result(data)
                    finished = True
                    return result
                changed = data['epoch'] != series.epoch
                series.apply(data)
                if changed:
                    report('preparing' if not worker else 'playing',
                           f"UN6 FT3 · {data['score'][0]}–{data['score'][1]}")
                if not worker and (series.role == 'p1' or series.method == 'p2p' or data.get('endpoint')):
                    match = match_config(config, data, folder)
                    worker = Thread(target=game, name='UN6-FT3')
                    worker.start()
                progress = series.progress(match, worker.is_alive()) if worker else {}
                if failure:
                    progress = dict(failure=failure[0])
                try:
                    reply = request(api, owner, 'play', ticket, offer, dict(progress=progress))
                except (AccountError, OSError):
                    if now() - last >= 18:
                        raise RuntimeError('UN6: conexión perdida durante FT3') from None
                    sleep(1)
                    continue
                if (not isinstance(reply, dict) or reply['state'] != 'ready'
                        or reply.get('offer') != offer or not isinstance(reply.get('series'), dict)):
                    raise ValueError('UN6: respuesta de serie incompatible')
                last = now()
                data = reply['series']
                if data.get('status') in ('preparing', 'playing'):
                    sleep(1)
        finally:
            if worker:
                stop.touch()
            if not finished:
                with suppress(Exception):
                    request(api, owner, 'cancel', ticket)
            if worker:
                worker.join()
