"""Preparación local para UN6 A35. Usar antes de entregar los mandos a Node."""
import struct
import time

import wire
from netlink import UN6_ORIGINAL_STATE_TAG

LEFT, RIGHT, CROSS = 128, 32, 16384
SUPPORTS = 34  # 0 = Nenhum
# Direcciones de EE válidas únicamente para el estado base comprobado.
CURSORS = (0xCCFD80, 0xCD2950)
FIGHTERS = (0xCCFDC0, 0xCD2990)


def support_move(position):
    if type(position) is not int or not 0 <= position < SUPPORTS:
        raise ValueError('Cursor de apoyo desconocido')
    if position <= SUPPORTS // 2:
        return LEFT, position
    return RIGHT, SUPPORTS - position


def support_inputs(positions):
    moves = [support_move(pos) for pos in positions]
    # Los dos mandos avanzan a la vez. Un pulso cada seis fotogramas.
    return [tuple(key if step < count and frame == 0 else 0
                  for key, count in moves)
            for step in range(max(count for _, count in moves))
            for frame in range(6)]


def pad(button):
    return wire.IDLE_PAD[:2] + struct.pack('<H', 65535 ^ button) + wire.IDLE_PAD[4:]


class LocalSelection:
    def __init__(self, core, pine, state_tag):
        if state_tag != UN6_ORIGINAL_STATE_TAG or pine.game_crc() != '688C83D6':
            raise ValueError('Estado de UN6 incompatible')
        self.core = core
        self.pine = pine

    def _read(self, addresses):
        return tuple(self.pine.read(addr, 4) for addr in addresses)

    def _screen(self, expected):
        address = self.pine.read(0x617EF0 - 0x1D0, 4)
        if not self.core.frozen() or self.pine.read(address, 4) & 255 != expected:
            raise RuntimeError('Pantalla de selección inesperada')

    def _send(self, sequence):
        if not self.core.frozen() or not 0 < len(sequence) < 120:
            raise RuntimeError('NetPad no está listo para la selección local')
        start = self.core.get('frame') - 1
        for slot in (0, 1):
            self.core.publish(slot, {start + i: (pad(keys[slot]), 0)
                                     for i, keys in enumerate(sequence)})
        timeout = time.monotonic() + len(sequence) / 18 + 1
        while self.core.get('frame') < start + len(sequence) + 1:
            if time.monotonic() > timeout:
                raise TimeoutError('NetPad no avanzó')
            time.sleep(.01)

    def _confirm(self, frames):
        self._send([(CROSS, CROSS)] * 2 + [(0, 0)] * (frames - 2))

    def _follow(self, words, frames):
        try:
            self.core.follow_selection(words)
            self._send([(0, 0)] * frames)
        finally:
            self.core.force_off()

    def begin(self):
        self._screen(7)
        self._send([(0, 0)] * 26)

    def characters(self, first, second):
        self._screen(7)
        words = self.core.selection_words()
        columns = [first['columna'], second['columna']]
        rows = [first['fila'], second['fila']]
        if any(col not in range(42) for col in columns) or any(row not in (0, 1) for row in rows):
            raise ValueError('Casilla de personaje inválida')
        words[1:7] = columns + rows + columns
        self._follow(words, 18)
        if self.core.selection_words()[1:7] != words[1:7]:
            raise RuntimeError('Casillas incorrectas')
        self._confirm(24)

    def no_support(self, ids):
        self._screen(7)
        if self._read(FIGHTERS) != ids:
            raise RuntimeError('Personajes incorrectos')
        initial = self._read(CURSORS)
        positions = initial
        for attempt in range(3):
            if positions == (0, 0):
                self._confirm(22)
                return initial
            if attempt == 2:
                break
            self._send(support_inputs(positions))
            self._screen(7)
            positions = self._read(CURSORS)
        raise RuntimeError('No se confirmó Nenhum para ambos jugadores')

    def open_stages(self):
        self._screen(7)
        self._confirm(72)
        self._screen(9)

    def stage(self, stage_id):
        if type(stage_id) is not int or stage_id not in STAGES:
            raise ValueError('Escenario fuera de la rotación de UN6')
        self._screen(9)
        words = self.core.selection_words()
        if words[0] != 7:
            raise RuntimeError('El selector de mapas no está listo')
        words[13] = stage_id
        self._follow(words, 39)
        self._screen(9)
        actual = self.core.selection_words()
        if actual != words:
            raise RuntimeError('El escenario no coincide')


# ID interno de NetPad, una unidad menor que la numeración de la pantalla.
STAGES = {
    10: 'Campo de entrenamiento',
    11: 'Campo de entrenamiento (tarde)',
    19: 'Arena del Examen Chūnin',
    21: 'Campo Soleado',
    24: 'Llanura del cielo azul',
    25: 'Desierto del espejismo',
}


# Row order from the verified base state, independent of nicknames and language.
BASE_ROWS = (
    (57, 92, 65, 66, 68, 82, 78, 80, 59, 61, 71, 64, 108, 110, 112, 114, 84, 91, 90, 115, 105,
     107, 7, 3, 5, 15, 17, 41, 103, 40, 100, 101, 42, 22, 117, 4, 19, 37, 35, 11, 118, 120),
    (58, 70, 67, 69, 81, 86, 79, 87, 60, 77, 72, 76, 63, 109, 111, 113, 62, 83, 85, 89, 93,
     106, 1, 2, 6, 13, 14, 16, 12, 46, 104, 102, 43, 39, 116, 18, 38, 36, 34, 10, 119, 121),
)
POSITIONS = {cid: dict(fila=row, columna=col) for row, ids in enumerate(BASE_ROWS)
             for col, cid in enumerate(ids)}


def validate_plan(plan):
    if not isinstance(plan, list) or len(plan) != 5:
        raise ValueError('UN6: serie incompleta')
    for number, fight in enumerate(plan, 1):
        if (not isinstance(fight, list) or len(fight) != 4 or any(type(n) is not int for n in fight)
                or fight[0] != number or fight[1] not in POSITIONS or fight[2] not in POSITIONS
                or fight[3] not in STAGES):
            raise ValueError('UN6: selección inválida')
    if len({fight[3] for fight in plan}) != 5:
        raise ValueError('UN6: escenario repetido')
    return plan


def prepare_fight(core, pine, tag, fight):
    number, p1, p2, stage = fight
    selector = LocalSelection(core, pine, tag)
    selector.begin()
    selector.characters(POSITIONS[p1], POSITIONS[p2])
    selector.no_support((p1, p2))
    selector.open_stages()
    selector.stage(stage)
    # NetPad increments its frame counter before stalling for input.
    return [number, p1, p2, stage, core.get('frame') - 1]


def without_pause(raw):
    # DualShock 2 buttons are active low. Start has no pressure channel.
    return raw[:2] + bytes([raw[2] | 0x08]) + raw[3:]


class PreparedCore:
    """Expose the frozen map as network frame zero without replaying menu inputs."""
    def __init__(self, core, offset):
        self.core = core
        self.offset = offset
        self.in_battle = False
        self.result_locked = False

    def __getattr__(self, name):
        return getattr(self.core, name)

    def captured(self, first, limit=64):
        data = self.core.captured(first + self.offset, limit)
        # Gate at capture so both peers replay identical input even if one loads slower.
        # The first two scripted pulses must finish before handing control back.
        if data and not self.in_battle and max(data) >= self.offset + 100:
            ptr = self.core.pine.read(0x617EF0 - 0x1D0, 4)
            if 0x100000 <= ptr < 0x2000000 and not ptr & 3:
                self.in_battle = self.core.pine.read(ptr, 4) & 255 == 0x0F
        result = {}
        for frame, (raw, aux) in data.items():
            f = frame - self.offset
            if self.result_locked:
                raw = pad(0)
            elif not self.in_battle or f < 100:
                raw = pad(CROSS if f in (4, 5, 76, 77) else 0)
            result[f] = without_pause(raw), aux
        return result

    def publish(self, slot, frames):
        # Also filter the remote slot before writing to NetPad.
        self.core.publish(slot, {f + self.offset: (without_pause(raw), aux)
                                 for f, (raw, aux) in frames.items()})

    def hashes(self, first, limit=32):
        return {f - self.offset: value for f, value in self.core.hashes(first + self.offset, limit).items()}
