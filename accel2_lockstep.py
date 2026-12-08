"""Exchange frame-tagged ACC2 controller input over an established ZeroTier TCP socket."""

from collections import deque
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import secrets
import select
import socket
from statistics import median
from struct import Struct, unpack
import time
from zlib import crc32

from build_accel2_sync_state import (AGREED, CAPTURED, CRC, FRAME, HOLD, MODE, RNG_TRACE,
                                     RNG_TRACE_COUNT, RNG_TRACE_SIZE, SIGNATURE, SIGNATURE_WORD)
from pine import PineError


MIN_DELAY = 10
MAX_DELAY = 24
FRAME_MS = 1000 / 60
PROBE_COUNT = 7
PROTOCOL_VERSION = 20
RING_SIZE = 32
CHECK_INTERVAL = 30
BATTLE_TRANSITION_LOG_INTERVAL = 120
PACKET = Struct("!I32s4IB")
HEARTBEAT = PACKET.pack(0, bytes(32), 0, 0, 0, 0, 0)
HEARTBEAT_INTERVAL = 0.5
PEER_TIMEOUT = 12
START_INFO = Struct(f"!8sB{PROBE_COUNT}H")
NEUTRAL = bytes.fromhex("00 79 ff ff 7f 7f 7f 7f") + bytes(23) + b"\x5a"
# The Accel 2 rand routine reads this context pointer and the state at +0xa8.
RNG_CONTEXT = 0x3FAF58
CLOCK_REMAINING = 0x6B28D4
CLOCK_ELAPSED = 0x6B28D8
CLOCK_TICK = round((1 << 24) / 60)
OPENING_CLOCK_TICKS = 120


class DesyncError(PineError):
    pass


def receive_exact(conn, size):
    data = bytearray()
    while len(data) < size:
        chunk = conn.recv(size - len(data))
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


class MatchLog:
    def __init__(self, directory, session, role):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"acc2-{session}-{role}.jsonl"
        self.file = self.path.open("x", encoding="utf-8", buffering=1)
        self.started = time.monotonic()
        self.inputs = sha256()
        self.recent = deque(maxlen=120)
        self.rng_trace_end = 0

    def event(self, event, **details):
        entry = {"event": event, "elapsed_ms": round((time.monotonic() - self.started) * 1000), **details}
        self.file.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def pair(self, frame, p1, p2):
        self.inputs.update(frame.to_bytes(4, "big") + p1 + p2)
        self.recent.append((frame, f"{crc32(p1):08x}", f"{crc32(p2):08x}"))

    def snapshot(self, event, pine, captured, remote, published, **details):
        context = pine.read(RNG_CONTEXT, 4)
        if 0x100000 <= context <= 0x1FFFF50 and context % 8 == 0:
            before, rng, after = pine.batch([("r", FRAME, 4), ("r", context + 0xA8, 8), ("r", FRAME, 4)])
            details["rng_sample"] = {"before": before, "after": after, "value": f"{rng:016x}"}
        self.event(event, captured=captured, remote=remote, published=published,
                   input_sha256=self.inputs.hexdigest(), **details)

    def rng_calls(self, pine):
        end = pine.read(RNG_TRACE_COUNT, 4)
        first = max(self.rng_trace_end, end - RNG_TRACE_SIZE)
        for start in range(first, end, 24):
            batch = []
            for index in range(start, min(start + 24, end)):
                addr = RNG_TRACE + (index % RNG_TRACE_SIZE) * 32
                batch.extend(("r", addr + offset, 8) for offset in (0, 8, 16, 24))
            values = iter(pine.batch(batch))
            for index, (frame_caller, rng, clock, tag) in enumerate(zip(values, values, values, values), start):
                if tag & 0xFFFFFFFF != index + 1:
                    continue
                self.event("rng_call", sequence=index + 1, frame=frame_caller & 0xFFFFFFFF,
                           return_address=f"0x{frame_caller >> 32:08x}", rng=f"{rng:016x}",
                           clock_flags=clock & 0xFF, clock_remaining=clock >> 32)
        self.rng_trace_end = end

    def capture_rng_trace(self, pine, reason, frame):
        try:
            self.rng_calls(pine)
        except (OSError, PineError) as error:
            self.event("rng_trace_error", reason=reason, frame=frame, error=str(error))



def write_pair(pine, frame, p1, p2, tick_clock):
    address = AGREED + (frame % RING_SIZE) * 128
    words = unpack("<16I", p1 + p2)
    writes = [("w", address + 4 + index * 4, word, 4) for index, word in enumerate(words)]
    pine.batch([*writes, ("w", address + 68, int(tick_clock), 4), ("w", address, frame, 4)])


def read_capture(pine, frame):
    address = CAPTURED + (frame % RING_SIZE) * 64
    words = pine.batch([("r", address + index * 4, 4) for index in range(14)])
    if words[0] != frame:
        raise PineError("ACC2 perdió una captura de mandos. Vuelve a iniciar la prueba.")
    return b"".join(word.to_bytes(4, "little") for word in words[1:9]), tuple(words[9:13]), words[13]


def state_details(sample):
    remaining, elapsed, rng_lo, rng_hi = sample
    return {"clock_remaining": remaining, "clock_elapsed": elapsed, "rng": f"{rng_hi:08x}{rng_lo:08x}"}


def clock_recovery(local, remote, *, match_rng=True):
    """Reconcile a single 60 Hz clock tick at an otherwise matching barrier."""
    remaining, elapsed = local[:2]
    peer_remaining, peer_elapsed = remote[:2]
    if ((not match_rng or (local[2:] == remote[2:] and any(local[2:])))
            and remaining > 0 and peer_remaining > 0
            and remaining + elapsed == peer_remaining + peer_elapsed
            and abs(abs(elapsed - peer_elapsed) - CLOCK_TICK) <= 1):
        return max(local, remote, key=lambda state: state[1])
    return None


def apply_recovery(pine, target, clock_initializing, sync_rng):
    fields = []
    if not clock_initializing:
        fields.extend(zip((CLOCK_REMAINING, CLOCK_ELAPSED), target[:2], (4, 4)))
    if sync_rng:
        context = pine.read(RNG_CONTEXT, 4)
        if not 0x100000 <= context <= 0x1FFFF50 or context % 8:
            raise PineError("ACC2 no encontró el generador aleatorio para resincronizar.")
        rng = target[2] | (target[3] << 32)
        fields.append((context + 0xA8, rng, 8))
    pine.batch([("w", address, value, size) for address, value, size in fields])
    actual = pine.batch([("r", address, size) for address, _, size in fields])
    if list(actual) != [value for _, value, _ in fields]:
        raise PineError("ACC2 no pudo verificar la resincronización del reloj y del generador aleatorio.")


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
        answer = receive_exact(conn, START_INFO.size)
        if len(answer) != START_INFO.size:
            raise ConnectionError("El anfitrión no completó la configuración de ACC2.")
        session, delay, *samples = START_INFO.unpack(answer)
        if not MIN_DELAY <= delay <= MAX_DELAY:
            raise ValueError("El anfitrión no envió un delay válido para ACC2.")
        conn.sendall(b"R")
        return session.hex(), delay, [sample / 10 for sample in samples]

    samples = []
    for _ in range(PROBE_COUNT):
        start = time.monotonic()
        conn.sendall(b"P")
        if conn.recv(1) != b"P":
            raise ConnectionError("El invitado interrumpió la medición de latencia de ACC2.")
        samples.append((time.monotonic() - start) * 1000)
    delay = select_delay(samples)
    session = secrets.token_bytes(8)
    samples_tenths = [min(65535, round(sample * 10)) for sample in samples]
    conn.sendall(START_INFO.pack(session, delay, *samples_tenths))
    if conn.recv(1) != b"R":
        raise ConnectionError("El invitado no confirmó el delay de ACC2.")
    return session.hex(), delay, [sample / 10 for sample in samples_tenths]


def play(conn, pine, guest, cancelled, on_connected=None, on_waiting=None, *,
         log_dir=None, on_log=None, mark_requested=None):
    session, delay, samples = negotiate_delay(conn, guest)
    if cancelled.is_set():
        return
    role = "guest" if guest else "host"
    log = MatchLog(log_dir, session, role) if log_dir is not None else None
    try:
        if log is not None:
            log.event("start", session=session, role=role, utc=datetime.now(timezone.utc).isoformat(),
                      protocol=PROTOCOL_VERSION, crc=f"{CRC:08X}", delay=delay,
                      max_lead=delay, rtt_ms=samples)
            if on_log is not None:
                on_log(log.path)
        run_session(conn, pine, guest, cancelled, delay, on_connected, on_waiting, log, mark_requested)
    except (OSError, PineError, ValueError) as error:
        if log is not None:
            log.event("error", reason=str(error))
        raise
    finally:
        if log is not None:
            try:
                log.event("end", cancelled=cancelled.is_set())
            finally:
                log.file.close()


def run_session(conn, pine, guest, cancelled, delay, on_connected, on_waiting, log, mark_requested):
    local_inputs, remote_inputs = {}, {}
    local_samples, remote_samples = {}, {}
    battle_started = False
    opening_synced = False
    opening_rng_diverged = False
    battle_start_frame = None
    local_frame = remote_frame = 0
    checkpoint = 1
    local_check = remote_check = latest_remote_sample = None
    recovery = peer_recovery = None
    incoming = bytearray()
    waiting_since = None
    waiting = False
    published = 0
    desynced = False
    try:
        if pine.read(FRAME, 4) != 0 or pine.read(HOLD, 4) != 1:
            raise PineError("ACC2 no está detenido en el estado inicial.")
        pine.write(MODE, 1)
        conn.sendall(b"S")
        if conn.recv(1) != b"S":
            raise ConnectionError("El otro emulador no confirmó el arranque de ACC2.")
        if cancelled.is_set():
            return
        # Frame 1 stays behind the input gate until both checkpoints match.
        pine.write(HOLD, 0)
        last_receive = time.monotonic()
        next_heartbeat = last_receive + HEARTBEAT_INTERVAL
        if on_connected is not None:
            on_connected(delay)
        while not cancelled.is_set():
            now = time.monotonic()
            if now >= next_heartbeat:
                conn.sendall(HEARTBEAT)
                next_heartbeat = now + HEARTBEAT_INTERVAL
            captured = pine.read(FRAME, 4)
            if captured < local_frame or captured - local_frame >= RING_SIZE:
                raise PineError("El estado de ACC2 cambió durante la partida.")
            for frame in range(local_frame + 1, captured + 1):
                controls, state, tick_clock = read_capture(pine, frame)
                local_inputs[frame] = (controls, tick_clock)
                if not battle_started:
                    local_samples[frame] = state
                if frame == checkpoint:
                    local_check = state
                conn.sendall(PACKET.pack(frame, controls, *state, tick_clock))
            local_frame = captured

            readable, _, _ = select.select([conn], [], [], 0.002)
            if readable:
                data = conn.recv(PACKET.size * RING_SIZE)
                if not data:
                    raise ConnectionError("El otro PC cerró la conexión de ACC2.")
                incoming.extend(data)
                while len(incoming) >= PACKET.size:
                    if incoming[:PACKET.size] == HEARTBEAT:
                        del incoming[:PACKET.size]
                        last_receive = time.monotonic()
                        continue
                    frame, controls, *state, tick_clock = PACKET.unpack_from(incoming)
                    del incoming[:PACKET.size]
                    if frame == 0:
                        if controls != checkpoint.to_bytes(32, "big") or peer_recovery is not None:
                            raise ValueError("Confirmación de resincronización fuera de orden en ACC2.")
                        peer_recovery = tuple(state)
                        last_receive = time.monotonic()
                        continue
                    if frame != remote_frame + 1 or frame > local_frame + RING_SIZE or tick_clock not in (0, 1):
                        raise ValueError("El otro PC envió un cuadro fuera de orden.")
                    remote_inputs[frame] = (controls, tick_clock)
                    if not battle_started:
                        remote_samples[frame] = tuple(state)
                    remote_frame = frame
                    latest_remote_sample = tuple(state)
                    last_receive = time.monotonic()
                    if frame == checkpoint:
                        remote_check = tuple(state)
            if time.monotonic() - last_receive > PEER_TIMEOUT:
                raise TimeoutError("Se perdió la conexión con el otro emulador de ACC2.")

            recovery_at_frame = None
            if local_check is not None and remote_check is not None:
                clock_initializing = (
                    not battle_started and bool(local_check[0]) != bool(remote_check[0])
                    and local_check[1] == remote_check[1] == 0
                )
                rng_differs = local_check[2:] != remote_check[2:]
                # This scene can generate its objects at different pad frames.
                # Both emulators must start those calls from their original seed.
                sync_rng = opening_synced and rng_differs
                if log is not None and not opening_synced and rng_differs and not opening_rng_diverged:
                    opening_rng_diverged = True
                    log.event("opening_rng_deferred", frame=checkpoint,
                              local=state_details(local_check), remote=state_details(remote_check))
                    log.capture_rng_trace(pine, "opening_rng_deferred", checkpoint)
                clock_differs = local_check[:2] != remote_check[:2] and not clock_initializing
                if sync_rng or clock_differs:
                    desynced = True
                    if recovery is None:
                        host = remote_check if guest else local_check
                        corrected = clock_recovery(local_check, remote_check, match_rng=opening_synced) or host
                        recovery = (*corrected[:2], *(host[2:] if opening_synced else (0, 0)))
                        if log is not None:
                            log.event("resync_attempt", frame=checkpoint, local=state_details(local_check),
                                      remote=state_details(remote_check), target=state_details(recovery),
                                      rng_copied=sync_rng, clock_initializing=clock_initializing)
                        apply_recovery(pine, recovery, clock_initializing, sync_rng)
                        conn.sendall(PACKET.pack(0, checkpoint.to_bytes(32, "big"), *recovery, 0))
                    if peer_recovery is None:
                        continue
                    if peer_recovery != recovery:
                        raise DesyncError(f"ACC2 no confirmó la resincronización del cuadro {checkpoint}.")
                    if log is not None:
                        log.event("resync_confirmed", frame=checkpoint, **state_details(recovery))
                    corrected_rng = recovery[2:] if sync_rng else local_check[2:]
                    local_check = recovery_at_frame = (*recovery[:2], *corrected_rng)
                    desynced = False
                elif peer_recovery is not None:
                    raise ValueError("Confirmación de resincronización inesperada en ACC2.")
                # The countdown exists before the opening animation finishes.
                # Keep the barrier on each frame until the match clock has run.
                if (not opening_synced and battle_started and not rng_differs
                        and local_check[1] >= OPENING_CLOCK_TICKS * CLOCK_TICK):
                    opening_synced = True
                    if log is not None:
                        log.event("opening_synced", frame=checkpoint, **state_details(local_check))
                        log.capture_rng_trace(pine, "opening_synced", checkpoint)
                if log is not None and not clock_initializing and (checkpoint == 1 or opening_synced
                                                                   or checkpoint % CHECK_INTERVAL == 0):
                    log.event("checkpoint", frame=checkpoint, **state_details(local_check))
                checkpoint = ((checkpoint // CHECK_INTERVAL + 1) * CHECK_INTERVAL
                              if opening_synced else checkpoint + 1)
                local_check = None
                remote_check = latest_remote_sample if remote_frame == checkpoint else None
                recovery = peer_recovery = None

            # The transition itself uses current samples. During combat,
            # use the same buffered frame for pads and clock requests.
            lead = delay if battle_started else 0
            available = min(min(local_frame, remote_frame) + lead, checkpoint - 1)
            for frame in range(published + 1, available + 1):
                tick_clock = False
                if frame <= delay:
                    p1 = p2 = NEUTRAL
                else:
                    local, local_tick = local_inputs.pop(frame - delay)
                    remote, remote_tick = remote_inputs.pop(frame - delay)
                    p1, p2 = (remote, local) if guest else (local, remote)
                    tick_clock = battle_started and bool(local_tick and remote_tick)
                # ACC2 initializes the countdown during its battle transition.
                # Both samples are captured before the emulator applies this frame.
                if not battle_started:
                    local_state = local_samples.pop(frame)
                    remote_state = remote_samples.pop(frame)
                    if local_state[0] or remote_state[0]:
                        if battle_start_frame is None:
                            battle_start_frame = frame
                        if local_state[0] and remote_state[0]:
                            if log is not None:
                                log.event("battle_start", frame=frame, first_ready_frame=battle_start_frame,
                                          **state_details(recovery_at_frame or local_state))
                            battle_started = True
                            local_samples.clear()
                            remote_samples.clear()
                        elif log is not None and (frame - battle_start_frame) % BATTLE_TRANSITION_LOG_INTERVAL == 0:
                            log.event("battle_transition_wait", frame=frame, first_ready_frame=battle_start_frame,
                                      local=state_details(local_state), remote=state_details(remote_state))
                    else:
                        battle_start_frame = None
                write_pair(pine, frame, p1, p2, tick_clock)
                published = frame
                if log is not None:
                    log.pair(frame, p1, p2)
                    if frame % 60 == 0:
                        log.snapshot("progress", pine, captured, remote_frame, published)

            now = time.monotonic()
            if captured <= published:
                waiting_since = None
            elif waiting_since is None:
                waiting_since = now
            is_waiting = waiting_since is not None and now - waiting_since >= 0.08
            if is_waiting != waiting:
                if on_waiting is not None:
                    on_waiting(is_waiting)
                if log is not None:
                    log.event("wait" if is_waiting else "resume", captured=captured,
                              remote=remote_frame, published=published)
            waiting = is_waiting
            if log is not None and mark_requested is not None and mark_requested.is_set():
                mark_requested.clear()
                log.snapshot("desync_marker", pine, captured, remote_frame, published,
                             recent_inputs=list(log.recent))
                log.capture_rng_trace(pine, "desync_marker", captured)
    finally:
        try:
            if pine.game_crc().upper() == f"{CRC:08X}" and pine.read(SIGNATURE, 4) == SIGNATURE_WORD:
                if desynced:
                    # Leave MODE active so the pending checkpoint never applies.
                    pine.write(HOLD, 1)
                    if log is not None:
                        log.rng_calls(pine)
                elif cancelled.is_set():
                    pine.batch([("w", MODE, 0, 4), ("w", HOLD, 0, 4)])
                else:
                    # A failed link must not silently turn into an offline match.
                    pine.write(HOLD, 1)
                    pine.write(MODE, 0)
        except (OSError, PineError):
            pass
        if log is not None:
            log.event("final_progress", captured=local_frame, remote=remote_frame, published=published,
                      input_sha256=log.inputs.hexdigest())
