"""FT3 trials use the regular PCSX2 lifecycle and one connection per series."""
import json
import tempfile
from pathlib import Path
from time import monotonic
from uuid import UUID

import launcher_core as core
import netlink
from i18n import tr


def command(cfg, series, offer, folder):
    method = series['method']
    host = series['role'] == 'p1'
    cfg = dict(cfg, transport=method, auto_load=True, fetch_state=False, ignore_desync=False)
    epoch = UUID(offer).hex
    if method == 'p2p':
        cfg.update(transport='challenge', test_code=epoch[:12])
    elif method == 'zerotier':
        if not host:
            ip = series['endpoint']
            if not netlink.via_zerotier(cfg['zerotier_address'], (ip, int(core.HOST_PORT))):
                raise ValueError(tr('zt.invalid_ip'))
            cfg['zerotier_host'] = ip
    elif method == 'netplay':
        if not host:
            cfg['room_id'] = series['endpoint']
    else:
        raise ValueError(method)
    args = core.make_args(cfg, 'host' if host else 'guest', cfg['state_file'])
    if method != 'p2p':
        args.extend(['--session-epoch', epoch])
    if method == 'netplay':
        args.append('--relay-only')
        if host:
            args.extend(['--room-file', str(folder/'room.json')])
    return args


class Trial:
    def __init__(self, queue, series):
        self.queue = queue
        self.app = queue.app
        self.series = series
        self.files = tempfile.TemporaryDirectory(prefix='un6-ft2-')
        self.folder = Path(self.files.name)
        self.sent_score = None
        self.plan = None
        self.epoch = 0
        self.confirmed = 0
        self.failure = self.process = self.emulator = None
        self.prepared = False
        self.last = monotonic()
        self.progress = {}
        self.detail = ''

    def active(self):
        return self.queue.trial is self and self.queue.session == self.app.backend.session and not self.failure

    def fail(self, detail=''):
        self.detail = detail
        self.failure = 'boot'

    def start(self):
        app = self.app
        if app.backend.running or app._after_sync or app._boot_cancel or app._after_allow:
            return self.fail(tr('queue.busy'))
        cfg = app.raw()
        auto = app.v['auto_pcsx2'].get()
        if auto:
            self.emulator = core.EmulatorSession()

        def boot():
            if auto:
                return core.ensure_pcsx2(cfg, 'un6', self.emulator.cancelled, session=self.emulator)
            return core.detect_game(core.FIXED['pine_slot'])[0]

        def ready(game, error):
            if not self.active():
                return
            if game != 'un6':
                return self.fail(error or tr('ft2.game'))
            app.game = game
            app._sync_for_match(self.synced, sync=lambda: app.backend.sync_default('un6'))

        app._window_task(app, boot, ready)

    def synced(self):
        if self.active():
            self.prepared = True
            self.launch()

    def launch(self):
        series = self.series
        from un6_selection import validate_plan
        try:
            plan = validate_plan(series.get('plan'))
            score = series.get('score')
            if (not isinstance(score, list) or len(score) != 2
                    or any(type(n) is not int or not 0 <= n <= 2 for n in score)
                    or series.get('fight') != plan[sum(score)]):
                return self.fail(tr('ft2.mismatch'))
            if self.plan is None:
                self.plan = plan
                (self.folder / 'plan.json').write_text(json.dumps(plan), encoding='ascii')
            if self.plan != plan:
                return self.fail(tr('ft2.mismatch'))
            epoch = series.get('epoch')
            if (type(epoch) is not int or not 1 <= epoch <= 32
                    or epoch not in (self.epoch, self.epoch + 1)
                    or epoch <= sum(score)):
                return self.fail(tr('ft2.mismatch'))
            if epoch != self.epoch:
                tmp = self.folder / 'next.tmp'
                tmp.write_text(json.dumps(series['fight']), encoding='ascii')
                tmp.replace(self.folder / f'fight-{epoch}.json')
                self.epoch = epoch
            if series.get('confirmed') is True and self.confirmed != epoch:
                (self.folder / f'confirmed-{epoch}').touch()
                self.confirmed = epoch
        except (OSError, ValueError):
            return self.fail(tr('ft2.mismatch'))
        score = series.get('score')
        if score is not None and score != self.sent_score:
            tmp = self.folder / 'score.tmp'
            try:
                tmp.write_text(json.dumps(score), encoding='ascii')
                tmp.replace(self.folder / 'score.json')
                self.sent_score = score
            except OSError:
                pass  # Retry at the next poll.
        if not self.prepared or self.process or not self.active():
            return
        if series['role'] == 'p2' and series['method'] != 'p2p' and not series.get('endpoint'):
            return
        app = self.app
        cfg = core.full_config(app.raw(), False, 'un6')
        cfg['nick'] = core.account_game_nick(app.backend.account)
        cfg['zerotier_address'] = self.queue.local
        try:
            args = command(cfg, series, self.queue.offer, self.folder)
            app.backend.spawn(cfg, args, session_env={'UN6_TRIAL_DIR': str(self.folder)})
        except (OSError, ValueError, RuntimeError) as exc:
            return self.fail(str(exc))
        self.process = app.backend.proc
        app._set_buttons(True)
        if self.emulator:
            app._emulator = self.emulator
            app.after(250, app._watch_emulator, self.emulator)

    def payload(self):
        if self.failure:
            return dict(failure=self.failure)
        if not self.process:
            return {}
        try:
            self.progress = json.loads((self.folder/'progress.json').read_text(encoding='ascii'))
        except (OSError, ValueError):
            pass
        if self.process.poll() is not None:
            return dict(failure=self.progress.get('failure', 'closed'), source=self.progress.get('source', 'process'))
        if self.series['role'] == 'p1':
            if self.series['method'] == 'zerotier':
                self.progress['endpoint'] = self.queue.local
            elif self.series['method'] == 'netplay':
                try:
                    room = json.loads((self.folder/'room.json').read_text(encoding='utf8'))
                    self.progress['endpoint'] = str(room['room_id'])
                except (OSError, KeyError, ValueError):
                    pass
        return self.progress.copy()

    def close(self):
        if self.process and self.process is self.app.backend.proc and self.process.poll() is None:
            self.app.stop()
        if self.emulator:
            self.emulator.close()
        self.files.cleanup()
