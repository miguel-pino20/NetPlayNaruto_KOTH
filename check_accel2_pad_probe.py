"""Check the Accel 2 experimental state in PCSX2 and optionally release it."""

import argparse
import time

from patch_accel2_pad_probe import COUNTERS, HOLD, PAD_CALL, PROBE_BASE, SIGNATURE
from pine import Pine, PineError


def check(pine, release):
    if pine.game_id() != "SLPS-25837" or pine.game_crc().upper() != "76DC0E3B":
        raise PineError("Abre Accel 2 SLPS-25837 con CRC 76DC0E3B.")
    signature, call = pine.batch([("r", SIGNATURE, 4), ("r", PAD_CALL, 4)])
    if signature != int.from_bytes(b"NP2T", "little") or call != 0x0C000000 | (PROBE_BASE >> 2):
        raise PineError("Carga el estado experimental accel2-pad-probe-hold.p2s.")

    count_ops = [("r", address, 4) for address in (COUNTERS, COUNTERS + 4)]
    before = pine.batch(count_ops)
    held = pine.read(HOLD, 4) == 1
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
