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

from patch_accel2_pad_probe import COUNTERS, HOLD, PAD_CALL, PROBE_BASE, SIGNATURE
from pine import Pine, PineError
from rooms import uses_interface


PROBE_PORT = 47408
GREETING = b"ACC2-PAD-PROBE 76DC0E3B\n"
STATE_NAME = "accel2-pad-probe-hold.p2s"
STATE_SIZE = 9835425
STATE_SHA256 = "a878dfd2eb8bc4ec43187d1dc47469b121a5fa2e960cf36ecafb43df1db5bdd3"


def validate_game(pine):
    if pine.game_id() != "SLPS-25837" or pine.game_crc().upper() != "76DC0E3B":
        raise PineError("Abre Accel 2 SLPS-25837 con CRC 76DC0E3B.")


def validate_probe(pine):
    validate_game(pine)
    signature, call = pine.batch([("r", SIGNATURE, 4), ("r", PAD_CALL, 4)])
    if signature != int.from_bytes(b"NP2T", "little") or call != 0x0C000000 | (PROBE_BASE >> 2):
        raise PineError("Carga el estado experimental accel2-pad-probe-hold.p2s.")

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

    request = Request(f"{DEFAULT_URL}/descargas/accel2/prueba/", headers={"User-Agent": UA})
    opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl_context()))
    with opener.open(request, timeout=20) as response:
        data = response.read(STATE_SIZE + 1)
    if len(data) != STATE_SIZE or hashlib.sha256(data).hexdigest() != STATE_SHA256:
        raise ValueError("El estado de ACC2 descargado no coincide con el estado de prueba publicado.")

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
                    return
            except PineError:
                pass
            cancelled.wait(0.25)
        raise PineError("PCSX2 no confirmó la carga del estado de prueba de ACC2.")
    finally:
        pine.close()


def check(pine, release):
    held = validate_probe(pine)
    count_ops = [("r", address, 4) for address in (COUNTERS, COUNTERS + 4)]
    before = pine.batch(count_ops)
    print(f"Estado validado. Espera activa: {'sí' if held else 'no'}. Lecturas P1/P2: {before}.")
    if not release:
        return
    if held:
        pine.write(HOLD, 0)
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        time.sleep(0.05)
        current = pine.batch(count_ops)
        if all(old != new for old, new in zip(before, current)):
            print(f"Se reanudó la lectura de los dos mandos. Lecturas P1/P2: {current}.")
            return
    raise PineError("No se observó actividad en ambos mandos. Comprueba que PCSX2 siga en ejecución.")


def connect_peer(address, peer, slot, cancelled):
    """Release a held probe only after the other PC confirms its own held probe."""
    pine = Pine(slot=slot, timeout=3)
    try:
        pine.connect()
        if not validate_probe(pine):
            raise PineError("Vuelve a cargar el estado de prueba para activar la espera.")
        if peer:
            if not uses_interface(peer, address):
                raise ValueError("La IP del anfitrión no usa la interfaz ZeroTier seleccionada.")
            with socket.create_connection((peer, PROBE_PORT), timeout=3, source_address=(address, 0)) as conn:
                exchange(conn, pine, cancelled)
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
                            if exchange(conn, pine, cancelled):
                                break
                        except OSError:
                            if cancelled.is_set():
                                break
                            continue
        if not cancelled.is_set() and pine.read(HOLD, 4) != 0:
            raise PineError("El otro PC no confirmó el estado de prueba de ACC2.")
    finally:
        pine.close()


def exchange(conn, pine, cancelled):
    conn.settimeout(3)
    # Both sides already validated their emulator before sending the greeting.
    conn.sendall(GREETING)
    with conn.makefile("rb") as reader:
        received = reader.read(len(GREETING))
    if received != GREETING or cancelled.is_set():
        return False
    if not validate_probe(pine):
        raise PineError("El estado de prueba ya no está detenido.")
    pine.write(HOLD, 0)
    return True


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
