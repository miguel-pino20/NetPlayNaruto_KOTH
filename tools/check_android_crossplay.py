"""Run a trusted, locally built APK's Python protocol against the PC sources.

Use the same Python minor version as the APK. Both peers run on loopback.
No emulator, real account, or external matchmaking service is used.
"""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import importlib
from pathlib import Path
import sys
import tarfile
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import core_link
import node
import spectator
import wire
from simgame import BASE, SimGame
from test_spectator import MemoryPine

PC = SimpleNamespace(node=node, core_link=core_link, spectator=spectator)
MODULES = ('wire', 'netlink', 'pine', 'core_link', 'node', 'spectator')


def apk_modules(path):
    expected = Path(str(path) + '.sha256').read_text().split()[0]
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('APK checksum mismatch')
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(path) as apk:
        with tarfile.open(fileobj=apk.open('assets/private.tar'), mode='r|*') as files:
            for entry in files:
                name = entry.name.removeprefix('./')
                if entry.isfile() and name in {m + '.pyc' for m in MODULES}:
                    (Path(folder) / name).write_bytes(files.extractfile(entry).read())
        modules = {}
        with patch.dict(sys.modules):
            for name in MODULES:
                file = Path(folder) / (name + '.pyc')
                spec = importlib.util.spec_from_file_location(name, file)
                module = importlib.util.module_from_spec(spec)
                sys.modules[name] = module
                spec.loader.exec_module(module)
                modules[name] = module
        return SimpleNamespace(**modules)


def simulate(players, viewer, tag, symbols, epoch):
    cores, games = [], []
    for i, version in enumerate((*players, viewer)):
        core = version.core_link.PineCore(BASE, pine=MemoryPine(), serial=None)
        core.arm()
        game = SimGame(core.pine, lambda f, s=i: bytes((s + 1, f % 256)) * 12)
        game.step()
        cores.append(core)
        games.append(game)
    with ExitStack() as cleanup:
        peers = []
        for i, version in enumerate(players):
            address = ('127.0.0.1', peers[0].sock.getsockname()[1]) if i else None
            peer = version.node.Node(cores[i], i + 1, i, 0, [0, 1], bind='127.0.0.1',
                                     host=address, first_capture=1, tag=tag, epoch=epoch)
            peers.append(peer)
            cleanup.callback(lambda n=peer: n.close() if n.sock.fileno() >= 0 else None)
        source = epoch - 1
        server = players[source].spectator.ReplayServer(0, 'test', tag, symbols, 3, bind='127.0.0.1')
        cleanup.callback(server.close)
        peers[source].replay = server
        observer = None
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            for peer, game in zip(peers, games):
                peer.pump()
                if peer.started:
                    peer.core.release()
                game.step()
            if observer is None and len(games[0].applied) >= 20:
                client = viewer.spectator.ReplayClient(('127.0.0.1', server.port), 'test', tag, symbols, 3)
                cleanup.callback(client.close)
                observer = viewer.spectator.ReplayPlayer(cores[2], client.records)
            if observer:
                games[2].step()
                observer.step()
            if min(len(game.applied) for game in games) >= 160:
                break
            time.sleep(.0005)
        else:
            raise TimeoutError('Players or observer stalled')
        if any(game.applied[:160] != games[0].applied[:160] for game in games[1:]):
            raise AssertionError('Inputs differ')
        if peers[0].desync is not None or peers[0].checked < 128:
            raise AssertionError('State hashes disagree or insufficient checks')
        peers[source].close()
        other = peers[1 - source]
        deadline = time.monotonic() + 1
        while other.closed_reason is None and time.monotonic() < deadline:
            other.pump()
            time.sleep(.001)
        if other.closed_reason != wire.BYE_DONE or other.closed_member != source + 1:
            raise AssertionError('Missing end of session')
        return peers[0].session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path, help='Trusted local build with adjacent .sha256 file')
    args = parser.parse_args()
    android = apk_modules(args.apk)
    from launcher_core import game_paths
    for game in ('un5', 'un6'):
        tag, symbols = (sha256(path.read_bytes()).hexdigest()[:16] for path in game_paths(game))
        for roles in ('PA', 'AP', 'AA'):
            players = [PC if code == 'P' else android for code in roles]
            sessions = [simulate(players, android, tag, symbols, epoch) for epoch in (1, 2)]
            if sessions[0] == sessions[1]:
                raise AssertionError('Rematch reused session')
            print(game, roles, 'OK: 2 sessions, 160 frames each, late APK spectator')


if __name__ == '__main__':
    main()
