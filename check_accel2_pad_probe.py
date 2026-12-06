"""Check the Accel 2 experimental state in PCSX2 and optionally release it."""

import argparse
import socket
import time

from patch_accel2_pad_probe import COUNTERS, HOLD, PAD_CALL, PROBE_BASE, SIGNATURE
from pine import Pine, PineError
from rooms import uses_interface


PROBE_PORT = 47408
GREETING = b"ACC2-PAD-PROBE 76DC0E3B\n"


def validate_probe(pine):
    if pine.game_id() != "SLPS-25837" or pine.game_crc().upper() != "76DC0E3B":
        raise PineError("Abre Accel 2 SLPS-25837 con CRC 76DC0E3B.")
    signature, call = pine.batch([("r", SIGNATURE, 4), ("r", PAD_CALL, 4)])
    if signature != int.from_bytes(b"NP2T", "little") or call != 0x0C000000 | (PROBE_BASE >> 2):
        raise PineError("Carga el estado experimental accel2-pad-probe-hold.p2s.")

    return pine.read(HOLD, 4) == 1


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
