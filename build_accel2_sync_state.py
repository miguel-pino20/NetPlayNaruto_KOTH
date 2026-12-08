"""Build the ACC2 lockstep test state from the original PCSX2 save."""

import argparse
from pathlib import Path
from struct import pack, pack_into, unpack_from
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from patch_accel2_pad_probe import PAD_CALL, PAD_READER, PROBE_BASE


CRC = 0x76DC0E3B
SIGNATURE = PROBE_BASE + 0x200
MODE = PROBE_BASE + 0x204
HOLD = PROBE_BASE + 0x208
FRAME = PROBE_BASE + 0x20C
AGREED = PROBE_BASE + 0x400
CAPTURED = PROBE_BASE + 0x1400
SIGNATURE_WORD = int.from_bytes(b"NP2G", "little")
RNG_INPUT_CALL = 0x17B7C4
RNG_INPUT_HOOK = PROBE_BASE + 0x3C00
RNG_CONTEXT = 0x3FAF58
ISOLATED_RNG = PROBE_BASE + 0x220
RNG_STORE = 0x17B7E0
RNG_HOOK = PROBE_BASE + 0x300
RNG_TRACE_COUNT = PROBE_BASE + 0x218
RNG_TRACE = PROBE_BASE + 0x1C00
RNG_TRACE_SIZE = 256
CLOCK_CALL = 0x1F11B8
CLOCK_ROUTINE = 0x1EBA80
CLOCK_HOOK = PROBE_BASE + 0x1C0
MEMORY = "eeMemory.bin"


def assemble():
    source = Path(__file__).with_name("accel2_netpad.s")
    with TemporaryDirectory() as folder:
        obj = Path(folder) / "netpad.o"
        text = Path(folder) / "netpad.bin"
        subprocess.run(["clang", "--target=mipsel-none-elf", "-march=mips3", "-mabi=32",
                        "-c", str(source), "-o", str(obj)], check=True)
        subprocess.run(["llvm-objcopy", f"--dump-section=.text={text}", str(obj)], check=True)
        return text.read_bytes()


def build_state(source, destination, payload):
    if not RNG_INPUT_HOOK - PROBE_BASE < len(payload) <= 0x4000:
        raise ValueError("El código de ACC2 supera el espacio reservado.")
    with ZipFile(source) as original:
        internal = original.read("PCSX2 Internal Structures.dat")
        if pack("<I", CRC) not in internal or b"SLPS_258.37" not in internal:
            raise ValueError("El estado debe corresponder a SLPS-25837, CRC 76DC0E3B.")
        memory = bytearray(original.read(MEMORY))
        original_call = pack("<I", 0x0C000000 | (PAD_READER >> 2))
        original_clock = pack("<I", 0x0C000000 | (CLOCK_ROUTINE >> 2))
        if (memory[PAD_CALL:PAD_CALL + 4] != original_call
                or memory[CLOCK_CALL:CLOCK_CALL + 4] != original_clock
                or memory[RNG_STORE:RNG_STORE + 8] != pack("<II", 0xFE0300A8, 0x00441024)
                or memory[RNG_INPUT_CALL:RNG_INPUT_CALL + 8] != pack("<II", 0x0C05BD3C, 0xDE0400A8)
                or any(memory[PROBE_BASE:PROBE_BASE + len(payload)])):
            raise ValueError("El estado contiene un enganche distinto o usa la memoria reservada.")
        rng_context, = unpack_from("<I", memory, RNG_CONTEXT)
        if not 0x100000 <= rng_context < 0x1FFFF50 or rng_context % 8:
            raise ValueError("El estado inicial de ACC2 no tiene un contexto de RNG válido.")
        seed, = unpack_from("<Q", memory, rng_context + 0xA8)
        memory[PROBE_BASE:PROBE_BASE + len(payload)] = payload
        pack_into("<I", memory, PAD_CALL, 0x0C000000 | (PROBE_BASE >> 2))
        pack_into("<I", memory, CLOCK_CALL, 0x0C000000 | (CLOCK_HOOK >> 2))
        pack_into("<II", memory, RNG_INPUT_CALL, 0x08000000 | (RNG_INPUT_HOOK >> 2), 0)
        pack_into("<II", memory, RNG_STORE, 0x08000000 | (RNG_HOOK >> 2), 0)
        pack_into("<Q", memory, ISOLATED_RNG, seed)
        pack_into("<I", memory, SIGNATURE, SIGNATURE_WORD)
        pack_into("<I", memory, HOLD, 1)
        with destination.open("xb") as output:
            try:
                with ZipFile(output, "w") as patched:
                    for entry in original.infolist():
                        patched.writestr(entry, memory if entry.filename == MEMORY else original.read(entry))
            except Exception:
                output.close()
                destination.unlink()
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        build_state(args.source, args.destination, assemble())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
