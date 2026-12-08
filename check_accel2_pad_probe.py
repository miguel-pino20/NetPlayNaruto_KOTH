"""Check the Accel 2 experimental state in PCSX2 and optionally release it."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import socket
import tempfile
import time
from urllib.request import HTTPSHandler, Request, build_opener

from discord_auth import NoRedirect, UA, ssl_context
from koth_client import DEFAULT_URL

from accel2_lockstep import PROTOCOL_VERSION, play, receive_exact
from build_accel2_sync_state import CLOCK_CALL, CLOCK_HOOK, FRAME, HOLD, MODE, RNG_INPUT_CALL, RNG_INPUT_HOOK, SIGNATURE, SIGNATURE_WORD
from patch_accel2_pad_probe import PAD_CALL, PROBE_BASE
from pine import Pine, PineError
from rooms import uses_interface


PROBE_PORT = 47408
GREETING = f"ACC2-LOCKSTEP-{PROTOCOL_VERSION} 76DC0E3B\n".encode("ascii")
STATE_NAME = "accel2-rng-site.p2s"
RELOAD_MARKER = PROBE_BASE + 0x214  # Unused and zero in the installed state.
STATE_SIZE = 9835928
STATE_SHA256 = "56009edfe740104568d288799207c6b8abc2842d5b40f486fbe311f70c95e2a5"


def validate_game(pine):
    if pine.game_id() != "SLPS-25837" or pine.game_crc().upper() != "76DC0E3B":
        raise PineError("Abre Accel 2 SLPS-25837 con CRC 76DC0E3B.")


def validate_probe(pine):
    validate_game(pine)
    signature, call, clock_call, rng_call = pine.batch(
        [("r", addr, 4) for addr in (SIGNATURE, PAD_CALL, CLOCK_CALL, RNG_INPUT_CALL)]
    )
    if (signature != SIGNATURE_WORD or call != (0x0C000000 | (PROBE_BASE >> 2))
            or clock_call != (0x0C000000 | (CLOCK_HOOK >> 2))
            or rng_call != (0x08000000 | (RNG_INPUT_HOOK >> 2))):
        raise PineError("Carga el estado experimental accel2-rng-site.p2s.")

    return pine.read(HOLD, 4) == 1


def is_probe_state(path):
    try:
        if path.stat().st_size == STATE_SIZE:
            return hashlib.sha256(path.read_bytes()).hexdigest() == STATE_SHA256
    except FileNotFoundError:
        pass
    return False


def download_probe_state(cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    state = cache_dir / STATE_NAME
    if is_probe_state(state):
        return state
    local_state = Path(__file__).resolve().parent / "saves" / STATE_NAME
    if is_probe_state(local_state):
        return local_state

    request = Request(f"{DEFAULT_URL}/descargas/accel2/traza-rng/", headers={"User-Agent": UA})
    opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl_context()))
    with opener.open(request, timeout=20) as response:
        data = response.read(STATE_SIZE + 1)
    if len(data) != STATE_SIZE or hashlib.sha256(data).hexdigest() != STATE_SHA256:
        raise ValueError("El servidor todavía no entrega accel2-rng-site.p2s. Usa la copia local de la prueba.")

    with tempfile.NamedTemporaryFile(dir=cache_dir, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(data)
            output.close()
            temporary.replace(state)
        finally:
            temporary.unlink(missing_ok=True)
    return state


def install_probe_slot(state, directory, preferred_slot):
    slots = [preferred_slot, *(slot for slot in range(1, 11) if slot != preferred_slot)]
    destinations = [(slot, directory / f"SLPS-25837 (76DC0E3B).{slot:02d}.p2s") for slot in slots]
    for slot, target in destinations:
        if is_probe_state(target):
            return slot

    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as output:
        temporary = Path(output.name)
        try:
            with state.open("rb") as source:
                shutil.copyfileobj(source, output)
            output.close()
            for slot, target in destinations:
                try:
                    # Publish the complete file without replacing a user's state.
                    os.link(temporary, target)
                except FileExistsError:
                    continue
                return slot
        finally:
            temporary.unlink(missing_ok=True)
    raise ValueError("No quedan ranuras libres para instalar el estado de ACC2.")


def prepare_probe(state_dir, cache_dir, pine_slot, preferred_slot, cancelled):
    pine = Pine(slot=pine_slot, timeout=3)
    try:
        pine.connect()
        validate_game(pine)
        state = download_probe_state(Path(cache_dir))
        if cancelled.is_set():
            return
        validate_game(pine)
        slot = install_probe_slot(state, Path(state_dir), preferred_slot)
        if cancelled.is_set():
            return
        pine.load_state(slot)
        # PCSX2 loads asynchronously. Allow it to apply the slot before checking.
        if cancelled.wait(1):
            return
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if cancelled.is_set():
                return
            try:
                if validate_probe(pine):
                    return slot
            except PineError:
                pass
            cancelled.wait(0.25)
        raise PineError("PCSX2 no confirmó la carga del estado de prueba de ACC2.")
    finally:
        pine.close()


def check(pine, release):
    held = validate_probe(pine)
    before = pine.read(FRAME, 4)
    print(f"Estado validado. Espera activa: {'sí' if held else 'no'}. Último cuadro sincronizado: {before}.")
    if release and held:
        pine.batch([("w", MODE, 0, 4), ("w", HOLD, 0, 4)])
        print("Espera liberada para jugar en local.")


def connect_peer(address, peer, slot, cancelled, on_connected=None, on_waiting=None, *,
                 state_slot, log_dir=None, on_log=None, mark_requested=None, pine_transport=None):
    """Release a held probe only after the other PC confirms its own held probe."""
    pine = Pine(slot=slot, timeout=3, transport=pine_transport)
    try:
        pine.connect()
        if not validate_probe(pine):
            raise PineError("Vuelve a cargar el estado de prueba para activar la espera.")
        if peer:
            if not uses_interface(peer, address):
                raise ValueError("La IP del anfitrión no usa la interfaz ZeroTier seleccionada.")
            with socket.create_connection((peer, PROBE_PORT), timeout=3, source_address=(address, 0)) as conn:
                if exchange(conn, pine, state_slot, cancelled, guest=True):
                    play(conn, pine, True, cancelled, on_connected, on_waiting,
                         log_dir=log_dir, on_log=on_log, mark_requested=mark_requested)
                elif not cancelled.is_set():
                    raise PineError("El anfitrión no confirmó el estado de sincronización de ACC2.")
        else:
            with socket.create_server((address, PROBE_PORT)) as listener:
                listener.settimeout(0.25)
                while not cancelled.is_set():
                    try:
                        conn, (remote_address, _port) = listener.accept()
                    except TimeoutError:
                        continue
                    with conn:
                        if not uses_interface(remote_address, address):
                            continue
                        try:
                            ready = exchange(conn, pine, state_slot, cancelled, guest=False)
                        except OSError:
                            continue
                        if ready:
                            play(conn, pine, False, cancelled, on_connected, on_waiting,
                                 log_dir=log_dir, on_log=on_log, mark_requested=mark_requested)
                            return
    finally:
        pine.close()


def exchange(conn, pine, state_slot, cancelled, *, guest):
    conn.settimeout(3)
    # Both sides already validated their emulator before sending the greeting.
    conn.sendall(GREETING)
    received = receive_exact(conn, len(GREETING))
    if received != GREETING or cancelled.is_set():
        return False
    if not validate_probe(pine):
        raise PineError("El estado de prueba ya no está detenido.")
    pine.write(RELOAD_MARKER, 1)
    # Prepare both emulators first, then offset the host command by the
    # estimated one-way latency so neither side depends on greeting timing.
    conn.sendall(b"A")
    if receive_exact(conn, 1) != b"A":
        return False
    if guest:
        if receive_exact(conn, 1) != b"P":
            return False
        conn.sendall(b"P")
        if receive_exact(conn, 1) != b"G":
            return False
    else:
        start = time.monotonic()
        conn.sendall(b"P")
        if receive_exact(conn, 1) != b"P" or cancelled.is_set():
            return False
        lead = (time.monotonic() - start) / 2
        conn.sendall(b"G")
        time.sleep(lead)
    if cancelled.is_set():
        return False
    pine.load_state(state_slot)
    deadline = time.monotonic() + 12
    while not cancelled.is_set() and time.monotonic() < deadline:
        if pine.read(RELOAD_MARKER, 4) == 0 and pine.read(FRAME, 4) == 0 and validate_probe(pine):
            conn.settimeout(15)
            conn.sendall(b"L")
            ready = receive_exact(conn, 1) == b"L"
            conn.settimeout(3)
            return ready and not cancelled.is_set()
        time.sleep(0.1)
    if cancelled.is_set():
        return False
    raise PineError("El emulador no confirmó la recarga del estado inicial de ACC2.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pine-slot", type=int, default=28011)
    parser.add_argument("--release", action="store_true", help="Quita la espera del estado de prueba.")
    args = parser.parse_args()
    pine = Pine(slot=args.pine_slot, timeout=3)
    try:
        pine.connect()
        check(pine, args.release)
    except (OSError, PineError) as error:
        parser.exit(1, f"{error}\n")
    finally:
        pine.close()


if __name__ == "__main__":
    main()
