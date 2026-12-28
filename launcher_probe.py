"""Bounded two-way UDP measurements for one authenticated Tourney reservation."""
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Address
from math import ceil
import os
import secrets
import select
import socket
import statistics
import struct
import sys
import time

import netlink
import zerotier_networks

ADDR = struct.Struct('!4sH')
PING = struct.Struct('!16scc7s')
METHODS = {b'P': 'p2p', b'Z': 'zerotier'}
COUNT = 20


def summarize(samples):
    # Send order, not arrival order. Reordered replies cannot hide jitter.
    values = [v for v in samples.values() if v is not None]
    if len(values) < COUNT-1:
        return None
    jitter = statistics.mean(abs(a-b) for a, b in zip(values, values[1:]))
    return dict(rtt=max(1, ceil(statistics.median(values))), jitter=ceil(jitter),
                lost=COUNT-len(values), spread=ceil(max(values)-min(values)))


def endpoint(data):
    ip, port = ADDR.unpack(data)
    return socket.inet_ntoa(ip), port


def relay_leg(stopped):
    """Time the normal W address lookup at the game server, without a room."""
    target = netlink.resolve(netlink.DEFAULT_SERVER)
    marker = netlink.MAGIC + b'W'
    pending, results = {}, {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(target)
        start = time.monotonic()
        while not stopped.is_set():
            now = time.monotonic()
            if now-start > 3.4:
                break
            if len(results) < COUNT and now-start >= len(results)*.12:
                tag = secrets.token_bytes(16)
                pending[tag] = now
                results[tag] = None
                sock.send((marker+tag).ljust(64, bytes(1)))
            if not select.select([sock], [], [], .025)[0]:
                continue
            packet = sock.recv(2048)
            tag = packet[5:21]
            if packet.startswith(marker) and tag in pending:
                try:
                    ip, port = packet[21:].split(b' ', 1)[0].rsplit(b':', 1)
                    IPv4Address(ip.decode('ascii'))
                    if not 0 < int(port) <= 65535:
                        continue
                except ValueError:
                    continue
                results[tag] = (time.monotonic()-pending.pop(tag))*1000
                if len(results) == COUNT and not pending:
                    break
    if len(results) == COUNT:
        return summarize(results)


def measure(info, local, stopped):
    samples = {}
    if stopped.is_set():
        return samples
    with ThreadPoolExecutor(max_workers=1) as pool:
        leg = pool.submit(relay_leg, stopped) if 'netplay' in info['methods'] else None
        if set(info['methods']).intersection(METHODS.values()):
            try:
                samples.update(direct(info, local, stopped))
            except (OSError, netlink.ServerError):
                pass
        if leg:
            try:
                sample = leg.result()
                if sample and max(sample.values()) <= 1500:
                    samples['netplay'] = sample
            except (OSError, netlink.ServerError):
                pass
    return samples if not stopped.is_set() else {}


def direct(info, local, stopped):
    with ExitStack() as stack:
        def udp(bind):
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.bind((bind, 0))
            sock.setblocking(False)
            return sock

        broker = socket.gethostbyname(info['host']), int(info['port'])
        main = udp('0.0.0.0')
        sockets = [main]
        zt = None
        zaddr = bytes(6)
        if 'zerotier' in info['methods'] and local and local != '0.0.0.0':
            try:
                # Android exposes the VPN address via bind, without zerotier-cli.
                # via_zerotier also checks the actual route before probing a peer.
                if not (hasattr(sys, 'getandroidapilevel') or 'ANDROID_ARGUMENT' in os.environ):
                    networks, _ = zerotier_networks.discover()
                    if not any(n["address"] == local for n in networks):
                        raise ValueError("inactive ZeroTier interface")
                zt = udp(str(IPv4Address(local)))
                zaddr = ADDR.pack(socket.inet_aton(local), zt.getsockname()[1])
                sockets.append(zt)
            except (ValueError, OSError):
                zt = None
        permit = bytes.fromhex(info['permit'])
        nonce = permit[:16]
        cookie = None
        routes = {}
        sent, results = {}, {}
        echoes = {code: 0 for code in METHODS}
        start = next_register = time.monotonic()
        paired = None
        index = 0

        def send(sock, packet, addr):
            try:
                sock.sendto(packet, addr)
            except OSError:
                pass

        def transmit(code, payload):
            sock, addr = routes[code]
            send(sock, payload, addr)

        while not stopped.is_set():
            now = time.monotonic()
            if now-start > 9 or (paired and now-paired > 3.7):
                break
            # Finish only when both directions have completed on every route.
            # Keep the full grace period if any response is still outstanding.
            if index == COUNT and not sent and all(echoes[c] == COUNT for c in routes):
                break
            if not paired and now >= next_register:
                packet = b'H'+permit if not cookie else b'R'+permit+cookie+zaddr
                send(main, packet.ljust(80, b'\0'), broker)
                next_register = now + .12
            if paired and index < COUNT and now >= paired+.4+index*.10:
                for code in routes:
                    tag = secrets.token_bytes(7)
                    sent[code, tag] = now
                    results[code][tag] = None
                    transmit(code, PING.pack(nonce, code, b'?', tag))
                index += 1
            for sock in select.select(sockets, [], [], .015)[0]:
                try:
                    packet, addr = sock.recvfrom(128)
                except OSError:
                    continue
                if not paired and sock is main and addr == broker:
                    if len(packet) == 33 and packet.startswith(b'C'+nonce):
                        cookie = packet[17:]
                    elif cookie and len(packet) == 29 and packet.startswith(b'A'+nonce):
                        direct, virtual = endpoint(packet[17:23]), endpoint(packet[23:])
                        if 'p2p' in info['methods'] and direct[1] and direct != broker:
                            routes[b'P'] = main, direct
                        if zt and netlink.via_zerotier(local, virtual):
                            routes[b'Z'] = zt, virtual
                        if not routes:
                            return {}
                        paired = time.monotonic()
                        results = {code: {} for code in routes}
                        for code in routes:  # Open both NAT mappings before sampling.
                            transmit(code, PING.pack(nonce, code, b'.', bytes(7)))
                    continue
                if len(packet) != PING.size:
                    continue
                token, code, kind, tag = PING.unpack(packet)
                if token != nonce or routes.get(code) != (sock, addr):
                    continue
                if kind == b'?' and echoes[code] < COUNT:
                    echoes[code] += 1
                    transmit(code, PING.pack(nonce, code, b'!', tag))
                elif kind == b'!' and (code, tag) in sent:
                    results[code][tag] = (time.monotonic()-sent.pop((code, tag)))*1000
        return {METHODS[k]: value for k, row in results.items()
                if len(row) == COUNT and (value := summarize(row)) and value['rtt'] <= 1500
                and value['spread'] <= 1500}
