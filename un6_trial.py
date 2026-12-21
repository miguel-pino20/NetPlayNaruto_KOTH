"""Local IPC between the launcher and one UN6 trial. No Discord credentials."""
import json
import os
from pathlib import Path

import netlink

WINS_REQUIRED = 3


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
        self.detector.on_status = self.trace
        self.connected = False

    def trace(self, previous, current, hp):
        print(f'FT3 fight={self.detector.fight_number} status={current:#x} hp_read={hp is not None}', flush=True)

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
            number = self.detector.fight_number
            if not number or number in self.progress['fights']:
                return
            self.progress['fights'].append(number)
            self.progress['rounds'].append(winner)
            print(f'FT3 fight={number} winner={winner}', flush=True)
            self.publish()

    def tick(self, started, desync, closed):
        if desync is not None or closed:
            self.progress['failure'] = 'desync' if desync is not None else 'closed'
            self.publish()
        elif started:
            if not self.connected:
                self.connected = True
                self.publish()
            self.detector.tick()
