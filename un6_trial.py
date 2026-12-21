"""Local IPC between the launcher and one UN6 trial. No Discord credentials."""
import json
import os
from pathlib import Path

import netlink


class Recorder:
    def __init__(self, directory, pine, state, symbols):
        import scoreboard
        crc = pine.game_crc()
        if (crc != '688C83D6' or state != netlink.UN6_ORIGINAL_STATE_TAG
                or symbols != netlink.UN6_ORIGINAL_SYMBOLS_TAG):
            raise ValueError('FT2: UN6 CRC, state or symbols mismatch')
        self.path = Path(directory) / 'progress.json'
        self.progress = dict(crc=crc, state_tag=state, symbols=symbols, rounds=[])
        profile = scoreboard.profile_config(scoreboard.DEFAULTS, 'SLUS-55606', crc)
        self.detector = scoreboard.HpDetector(profile['detector'], pine.read, self.record)
        self.connected = False

    def publish(self):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.progress), encoding='ascii')
        os.replace(tmp, self.path)

    @property
    def score(self):
        return tuple(self.progress['rounds'].count(k) for k in ('p1', 'p2'))

    def record(self, winner, chars=None):
        if self.connected and max(self.score) < 2 and len(self.progress['rounds']) < 32:
            self.progress['rounds'].append(winner)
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
