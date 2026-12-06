"""Exchange frame-tagged ACC2 controller input over an established ZeroTier TCP socket."""

import math
import select
import socket
from statistics import median
from struct import Struct, unpack
import time

from build_accel2_sync_state import AGREED, CAPTURED, CRC, FRAME, HOLD, MODE, SIGNATURE, SIGNATURE_WORD
from pine import PineError


MIN_DELAY = 10
MAX_DELAY = 24
FRAME_MS = 1000 / 60
PROBE_COUNT = 7
RING_SIZE = 32
PACKET = Struct("!I32s")
NEUTRAL = bytes.fromhex("00 79 ff ff 7f 7f 7f 7f") + bytes(23) + b"\x5a"


def write_pair(pine, frame, p1, p2):
    address = AGREED + (frame % RING_SIZE) * 128
    words = unpack("<16I", p1 + p2)
    writes = [("w", address + 4 + index * 4, word, 4) for index, word in enumerate(words)]
    pine.batch([*writes, ("w", address, frame, 4)])


def read_capture(pine, frame):
    address = CAPTURED + (frame % RING_SIZE) * 64
    words = pine.batch([("r", address + index * 4, 4) for index in range(9)])
    if words[0] != frame:
        raise PineError("ACC2 perdió una captura de mandos. Vuelve a iniciar la prueba.")
    return b"".join(word.to_bytes(4, "little") for word in words[1:])


def select_delay(samples_ms):
    peak = max(samples_ms)
    variation = peak - median(samples_ms)
    # Budget a full RTT plus headroom for scheduling and short bursts.
    frames = math.ceil((peak + variation) / FRAME_MS) + 4
    return max(MIN_DELAY, min(MAX_DELAY, frames))


def negotiate_delay(conn, guest):
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    if guest:
        for _ in range(PROBE_COUNT):
            token = conn.recv(1)
            if token != b"P":
                raise ConnectionError("El anfitrión interrumpió la medición de latencia de ACC2.")
            conn.sendall(token)
        answer = conn.recv(1)
        if not answer or not MIN_DELAY <= answer[0] <= MAX_DELAY:
            raise ValueError("El anfitrión no envió un delay válido para ACC2.")
        conn.sendall(b"R")
        return answer[0]

    samples = []
    for _ in range(PROBE_COUNT):
        start = time.monotonic()
        conn.sendall(b"P")
        if conn.recv(1) != b"P":
            raise ConnectionError("El invitado interrumpió la medición de latencia de ACC2.")
        samples.append((time.monotonic() - start) * 1000)
    delay = select_delay(samples)
    conn.sendall(bytes([delay]))
    if conn.recv(1) != b"R":
        raise ConnectionError("El invitado no confirmó el delay de ACC2.")
    return delay


def play(conn, pine, guest, cancelled, on_connected=None, on_waiting=None):
    delay = negotiate_delay(conn, guest)
    if cancelled.is_set():
        return
    max_lead = delay // 2
    local_inputs, remote_inputs = {}, {}
    local_frame = remote_frame = 0
    incoming = bytearray()
    last_receive = time.monotonic()
    waiting_since = None
    waiting = False

    # Prime only the agreed lead. Further frames are released as the other
    # emulator confirms that it is still advancing.
    published = max_lead
    for frame in range(1, published + 1):
        write_pair(pine, frame, NEUTRAL, NEUTRAL)
    pine.batch([("w", MODE, 1, 4), ("w", HOLD, 0, 4)])
    try:
        if on_connected is not None:
            on_connected(delay)
        while not cancelled.is_set():
            captured = pine.read(FRAME, 4)
            if captured < local_frame or captured - local_frame >= RING_SIZE:
                raise PineError("El estado de ACC2 cambió durante la partida.")
            for frame in range(local_frame + 1, captured + 1):
                controls = read_capture(pine, frame)
                local_inputs[frame] = controls
                conn.sendall(PACKET.pack(frame, controls))
            local_frame = captured

            readable, _, _ = select.select([conn], [], [], 0.002)
            if readable:
                data = conn.recv(PACKET.size * RING_SIZE)
                if not data:
                    raise ConnectionError("El otro PC cerró la conexión de ACC2.")
                incoming.extend(data)
                last_receive = time.monotonic()
                while len(incoming) >= PACKET.size:
                    frame, controls = PACKET.unpack_from(incoming)
                    del incoming[:PACKET.size]
                    if frame != remote_frame + 1 or frame > local_frame + RING_SIZE:
                        raise ValueError("El otro PC envió un cuadro fuera de orden.")
                    remote_inputs[frame] = controls
                    remote_frame = frame
            if time.monotonic() - last_receive > 12:
                raise TimeoutError("Se agotó la espera de entradas del otro PC.")

            available = min(remote_frame + max_lead, min(local_frame, remote_frame) + delay)
            for frame in range(published + 1, available + 1):
                if frame <= delay:
                    p1 = p2 = NEUTRAL
                else:
                    local = local_inputs.pop(frame - delay)
                    remote = remote_inputs.pop(frame - delay)
                    p1, p2 = (remote, local) if guest else (local, remote)
                write_pair(pine, frame, p1, p2)
                published = frame

            now = time.monotonic()
            if captured <= published:
                waiting_since = None
            elif waiting_since is None:
                waiting_since = now
            is_waiting = waiting_since is not None and now - waiting_since >= 0.08
            if on_waiting is not None and is_waiting != waiting:
                on_waiting(is_waiting)
            waiting = is_waiting
    finally:
        try:
            if pine.game_crc().upper() == f"{CRC:08X}" and pine.read(SIGNATURE, 4) == SIGNATURE_WORD:
                if not cancelled.is_set():
                    # A failed link must not silently turn into an offline match.
                    pine.write(HOLD, 1)
                pine.write(MODE, 0)
        except (OSError, PineError):
            pass
