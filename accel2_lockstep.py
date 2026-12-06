"""Exchange frame-tagged ACC2 controller input over an established ZeroTier TCP socket."""

import select
import socket
from struct import Struct, unpack
import time

from build_accel2_sync_state import AGREED, CAPTURED, CRC, FRAME, HOLD, MODE, SIGNATURE, SIGNATURE_WORD
from pine import PineError


FRAME_DELAY = 8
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


def play(conn, pine, guest, cancelled, connected=None):
    local_inputs, remote_inputs = {}, {}
    local_frame = remote_frame = paired_frame = 0
    incoming = bytearray()
    last_receive = time.monotonic()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    for frame in range(1, FRAME_DELAY + 1):
        write_pair(pine, frame, NEUTRAL, NEUTRAL)
    pine.batch([("w", MODE, 1, 4), ("w", HOLD, 0, 4)])
    try:
        if connected is not None:
            connected.set()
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

            for frame in range(paired_frame + 1, min(local_frame, remote_frame) + 1):
                local = local_inputs.pop(frame)
                remote = remote_inputs.pop(frame)
                p1, p2 = (remote, local) if guest else (local, remote)
                write_pair(pine, frame + FRAME_DELAY, p1, p2)
                paired_frame = frame
    finally:
        try:
            if pine.game_crc().upper() == f"{CRC:08X}" and pine.read(SIGNATURE, 4) == SIGNATURE_WORD:
                pine.write(MODE, 0)
        except (OSError, PineError):
            pass
