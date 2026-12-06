"""Build an isolated controller probe for Accel 2 (SLPS-25837 / 76DC0E3B)."""

import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into, unpack_from


ORIGINAL_SHA256 = "98f6737915aa72778c4c4fe9d43e021db291367f8ccb8e2a628bcac841882ea5"
PAD_READER = 0x1747F0
PAD_CALL = 0x11383C
PROBE_BASE = 0xA10000
SIGNATURE = PROBE_BASE + 0x80
COUNTERS = PROBE_BASE + 0x84
BUFFERS = PROBE_BASE + 0x8C
HOLD = PROBE_BASE + 0x94


def patch_elf(original):
    if sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise ValueError("Se requiere el ELF original de SLPS-25837 con CRC 76DC0E3B.")

    image = bytearray(original)
    first_load = 0x100
    program_headers = unpack_from("<I", image, 28)[0]
    entry_size, entry_count = unpack_from("<HH", image, 42)
    new_header = program_headers + entry_count * entry_size
    if entry_size != 32 or new_header + entry_size > first_load:
        raise ValueError("El ELF no tiene espacio para otro segmento.")
    call_offset = first_load + PAD_CALL - 0x100000
    pack_into("<I", image, call_offset, 0x0C000000 | (PROBE_BASE >> 2))

    # Preserve the pad reader's arguments and return address. Only the
    # application's call site is redirected. The original function still runs.
    instructions = (
        0x2C880002,  # sltiu t0, a0, 2
        0x1100000B,  # beq t0, zero, original
        0x00044080,  # sll t0, a0, 2
        0x3C0900A1,  # lui t1, 0xA1
        0x01284821,  # addu t1, t1, t0
        0x8D2A0084,  # lw t2, 0x84(t1)
        0x254A0001,  # addiu t2, t2, 1
        0xAD2A0084,  # sw t2, 0x84(t1)
        0xAD26008C,  # sw a2, 0x8C(t1)
        0x3C0900A1,  # lui t1, 0xA1
        0x8D2A0094,  # wait: lw t2, 0x94(t1)
        0x1540FFFE,  # bne t2, zero, wait
        0,           # nop
        0x08000000 | (PAD_READER >> 2),  # original: j PAD_READER
        0,           # nop
    )
    segment = pack(f"<{len(instructions)}I", *instructions).ljust(0x80, b"\0")
    segment += b"NP2T" + bytes(20)
    alignment = 0x1000
    offset = (len(image) + alignment - 1) & ~(alignment - 1)
    image.extend(bytes(offset - len(image)))
    image.extend(segment)
    pack_into("<8I", image, new_header, 1, offset, PROBE_BASE, PROBE_BASE,
              len(segment), len(segment), 7, alignment)
    pack_into("<H", image, 44, entry_count + 1)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        patched = patch_elf(args.source.read_bytes())
        with args.output.open("xb") as output:
            output.write(patched)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
