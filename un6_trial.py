"""Local IPC between the launcher and one UN6 trial. No Discord credentials."""
import json
import os
import time
import threading
from contextlib import contextmanager
from pathlib import Path

import netlink

WINS_REQUIRED = 3


@contextmanager
def keep_route(node):
    """Maintain relay registration while the game thread is busy with PINE."""
    done = threading.Event()

    def pulse():
        while not done.wait(1):
            node._keepalive()

    node._keepalive()
    worker = threading.Thread(target=pulse, daemon=True)
    worker.start()
    try:
        yield
    finally:
        done.set()
        worker.join()


class Recorder:
    def __init__(self, directory, pine, state, symbols):
        import scoreboard
        crc = pine.game_crc()
        if (crc != '688C83D6' or state != netlink.UN6_ORIGINAL_STATE_TAG
                or symbols != netlink.UN6_ORIGINAL_SYMBOLS_TAG):
            raise ValueError('FT3: UN6 CRC, state or symbols mismatch')
        self.path = Path(directory) / 'progress.json'
        self.progress = dict(crc=crc, state_tag=state, symbols=symbols, rounds=[], fights=[])
        profile = scoreboard.profile_config(scoreboard.DEFAULTS, 'SLUS-55606', crc)
        # Catch short result screens without extra character reads on the game thread.
        config = dict(profile['detector'], poll_ms=20, char_offset=None)
        self.detector = scoreboard.HpDetector(config, pine.read, self.record)
        # A35 can pass through 0x12 after a KO. Keep the last HP sample
        # until 0x13/0x14 confirms a result, without changing casual games.
        self.detector.passing.add(0x12)
        self.detector.on_status = self.trace
        self.connected = False
        self.epoch = 0
        self.next_check = 0
        self.saw_exit = False
        self.result_at = None

    def prepared(self, selection, epoch):
        self.epoch = epoch
        self.progress.update(selection=selection, epoch=epoch)
        self.publish()

    def next_fight(self, plan):
        now = time.monotonic()
        if now < self.next_check:
            return None
        self.next_check = now + .1
        path = self.path.with_name(f'fight-{self.epoch+1}.json')
        if not path.exists():
            return None
        fight = json.loads(path.read_text(encoding='ascii'))
        if fight not in plan:
            raise ValueError('UN6: pelea fuera de la serie')
        return fight

    def reload(self, core, pine, tag, fight, configure, stopped, *, android=False):
        from un6_selection import PreparedCore, prepare_fight
        core.put('hold', 1)
        if stopped():
            raise InterruptedError('UN6: serie cancelada')
        pine.load_state(0 if android else 9)
        deadline = time.monotonic() + 15
        while not (core.frozen() and core.get('frame') == 1):
            if stopped() or time.monotonic() >= deadline:
                raise TimeoutError('UN6: no se pudo recargar el estado')
            time.sleep(.05)
        if stopped():
            raise InterruptedError('UN6: serie cancelada')
        if android and (pine.game_crc() != '688C83D6' or pine.read(0xA19A34, 4) != 0x0C07FA84):
            raise ValueError('UN6: estado de ARMSX2 incompatible')
        configure(core)
        selection = prepare_fight(core, pine, tag, fight)
        new = Recorder(self.path.parent, pine, tag, self.progress['symbols'])
        new.progress['rounds'] = self.progress['rounds'].copy()
        new.progress['fights'] = self.progress['fights'].copy()
        new.prepared(selection, self.epoch + 1)
        return new, PreparedCore(core, selection[-1])

    def trace(self, previous, current, hp):
        # A temporary departure from 0x0F (e.g. a transformation) is not
        # evidence of a result. Keep accepting input through intermediate states.
        if self.epoch and current == self.detector.fight:
            self.saw_exit = False
            self.result_at = None
        elif (self.epoch and self.detector.fight_number and self.result_at is None
              and (current in self.detector.results or current == 3)):
            self.result_at = time.monotonic()
        if self.epoch and current == 0x10:
            self.saw_exit = bool(hp and self.detector.decide(hp) == 'draw')
        number = self.epoch or self.detector.fight_number
        print(f'FT3 fight={number} status={current:#x} hp_read={hp is not None}', flush=True)

    def publish(self):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.progress), encoding='ascii')
        os.replace(tmp, self.path)

    @property
    def score(self):
        return tuple(self.progress['rounds'].count(k) for k in ('p1', 'p2'))

    def display_score(self):
        # Never send the shared score back as locally detected victories.
        try:
            values = json.loads(self.path.with_name('score.json').read_text(encoding='ascii'))
            if isinstance(values, list) and len(values) == 2 and all(
                    type(n) is int and 0 <= n <= WINS_REQUIRED for n in values):
                return tuple(values)
        except (OSError, ValueError):
            pass
        return self.score

    def record(self, winner, chars=None):
        if self.connected and max(self.score) < WINS_REQUIRED and len(self.progress['rounds']) < 32:
            number = self.epoch or self.detector.fight_number
            if not number or number in self.progress['fights']:
                return
            self.progress['fights'].append(number)
            self.progress['rounds'].append(winner)
            print(f'FT3 fight={number} winner={winner}', flush=True)
            self.publish()

    def tick(self, started, desync, closed):
        if desync is not None or closed:
            self.progress['source'] = 'session'
            self.progress['failure'] = 'desync' if desync is not None else 'closed'
            self.publish()
        elif started:
            if not self.connected:
                self.connected = True
                self.publish()
            if self.epoch and self.epoch in self.progress['fights']:
                return
            self.detector.tick()
            # UN6 can skip the results screen on a timeout with identical health.
            if self.saw_exit and self.detector.last_status == 3:
                self.record('draw')
