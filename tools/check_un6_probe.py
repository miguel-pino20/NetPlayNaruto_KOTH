"""Run with the launcher and Tourney roots on PYTHONPATH. Loopback only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
import secrets
import socket
import threading
import time
from unittest.mock import patch

import launcher_probe
import un6_probe


def fake_original():
    """Loopback stand-in for W lookups. Fail on requests for any other operation."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('127.0.0.1', 0))
    launcher_probe.netlink.DEFAULT_SERVER = '127.0.0.1:%d' % sock.getsockname()[1]

    def answer():
        while True:
            packet, addr = sock.recvfrom(128)
            assert packet.startswith(launcher_probe.netlink.MAGIC + b'W')
            sock.sendto(packet[:21] + ('%s:%d' % addr).encode(), addr)
    threading.Thread(target=answer, daemon=True).start()


def run(methods):
    with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        sock.bind(('127.0.0.1', 0))
        sock.settimeout(.2)
        broker = un6_probe.Broker()
        nonce = secrets.token_bytes(16)
        expires = int(time.time()) + 16
        stop = threading.Event()

        def relay():
            while not stop.is_set():
                try:
                    packet, source = sock.recvfrom(81)
                except socket.timeout:
                    continue
                response = broker.handle(packet, source, time.time())
                if response:
                    sock.sendto(*response)

        def client(side):
            host, port = sock.getsockname()
            permit = un6_probe.issue(nonce, expires, side, methods)
            info = dict(host=host, port=port, permit=permit, methods=methods)
            return launcher_probe.measure(info, '', stop)

        with ThreadPoolExecutor(max_workers=3) as pool:
            server = pool.submit(relay)
            try:
                results = list(pool.map(client, [0, 1]))
                print(results)
                for result in results:
                    assert set(result) == set(methods) - {'zerotier'}
            finally:
                stop.set()
            server.result()


if __name__ == '__main__':
    with patch.dict(os.environ, UN6_PROBE_KEY=secrets.token_hex(32)):
        fake_original()
        run(['netplay'])
        run(['p2p', 'zerotier'])
        run(['netplay', 'p2p'])
