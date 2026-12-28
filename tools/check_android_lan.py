"""LAN transport diagnostics for a connected debug phone. Does not start a game.

ADB controls Android's toybox nc and carries test input/output. The datagrams
and replay stream travel through wlan0. Run only with an idle test device.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import secrets
import select
import socket
import struct
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from launcher_core import game_paths
from mobile.host import file_tag
import spectator
from test_spectator import source
import wire

PACKAGE = 'org.un5.narutonetplay'
PORT = 47400


def packets(member, tag, epoch):
    session = wire.session_id(tag, 3, epoch)
    yield wire.hello(member, session, 1, 1, delay=3, tag=tag, slot=member - 1)
    yield wire.data(member, session, 2, 2, frame=1, hash_ack=0, acks=[0, 0],
                    blocks=[(member - 1, 0, [(wire.IDLE_PAD, 0)])])
    yield wire.bye(member, session, 3, 3, wire.BYE_DONE)


def check_phone(stream, expected):
    data = bytearray()
    while len(data) < len(expected):
        if not select.select([stream], [], [], 3)[0]:
            raise TimeoutError('Android did not receive UDP')
        chunk = os.read(stream.fileno(), len(expected) - len(data))
        if not chunk:
            raise EOFError('Android netcat closed')
        data.extend(chunk)
    if data != expected:
        raise ValueError('Android received unexpected data')


def check_udp(adb, pc, phone, host, tag, epoch):
    with socket.socket(type=socket.SOCK_DGRAM) as sock:
        sock.bind((pc, 0 if host else PORT))
        sock.settimeout(3)
        args = f'-l -s {phone} -p {PORT}' if host else f'{pc} {PORT}'
        command = [*adb, f'timeout 8 toybox nc -4 -u -W 4 -w 3 -q 1 {args}']
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            if host:
                time.sleep(.4)  # Allow the Android listener to bind before HELLO.
            for guest, server in zip(packets(2, tag, epoch), packets(1, tag, epoch)):
                if host:
                    sock.sendto(guest, (phone, PORT))
                    check_phone(proc.stdout, guest)
                proc.stdin.write(server if host else guest)
                proc.stdin.flush()
                data, addr = sock.recvfrom(2048)
                if addr[0] != phone or data != (server if host else guest) or (host and addr[1] != PORT):
                    raise ValueError('PC received unexpected data')
                if not host:
                    sock.sendto(server, addr)
                    check_phone(proc.stdout, server)


def check_replay(adb, pc, tag, symbols):
    key = secrets.token_hex(16)
    server = spectator.ReplayServer(0, key, tag, symbols, 3, bind=pc)
    try:
        server.capture(source(80))
        hello = json.dumps(dict(key=key, tag=tag, symbols=symbols)).encode()
        data = subprocess.check_output(
            [*adb, f'timeout 6 toybox nc -4 -w 3 -W 2 -q 1 {pc} {server.port}'],
            input=struct.pack('<I', len(hello)) + hello, timeout=8)
        offset = 4 + struct.unpack_from('<I', data)[0]
        header = json.loads(data[4:offset])
        if header != dict(version=1, tag=tag, symbols=symbols, delay=3):
            raise ValueError('Replay header mismatch')
        if len(server.history) != 81 or data[offset:] != b''.join(server.history):
            raise ValueError('Incomplete replay')
    finally:
        server.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', help='Test phone from adb devices')
    args = parser.parse_args()
    adb = ['adb', '-s', args.serial, 'shell', '-T']

    def query(cmd):
        return subprocess.check_output([*adb, cmd], timeout=10, text=True)

    if '(nothing)' not in query('dumpsys activity services ' + PACKAGE):
        raise RuntimeError('Check for an active Netplay service before testing')
    wlan = ipaddress.ip_interface(query('ip -o -4 addr show dev wlan0').split()[3])
    phone = str(wlan.ip)
    with socket.socket(type=socket.SOCK_DGRAM) as route:
        route.connect((phone, PORT))
        pc = route.getsockname()[0]
    if ipaddress.ip_address(pc) not in wlan.network:
        raise RuntimeError('Use the same LAN on both devices')
    for game in ('un5', 'un6'):
        tag, symbols = map(file_tag, game_paths(game))
        for name, expected in [('match.p2s', tag), ('symbols.json', symbols)]:
            digest = query(f'run-as {PACKAGE} sha256sum files/host/{game}/{name}').split()[0]
            if digest[:16] != expected:
                raise ValueError(f'{game}: different {name} on Android')
        for epoch in (1, 2):
            for host in (False, True):
                check_udp(adb, pc, phone, host, tag, epoch)
            check_replay(adb, pc, tag, symbols)
            print(game, epoch, 'UDP both directions and TCP replay OK', flush=True)


if __name__ == '__main__':
    main()
