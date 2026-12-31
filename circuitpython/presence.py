"""Streaming presence decoders for CircuitPython and host tests. Distances are cm."""

HEADER = b"\xf4\xf3\xf2\xf1"
TAIL = b"\xf8\xf7\xf6\xf5"
QUERY = b"\x53\x59\x80\x82\x00\x01\x0f\xbe\x54\x43"


def _word(data, i):
    return data[i] | (data[i + 1] << 8)


def _text(data):
    if data[:4] not in (b"mov,", b"occ,"):
        return None
    pos = 4
    while pos < len(data) and data[pos] == 32:
        pos += 1
    if data[pos:pos + 4] != b"dis=":
        return None
    cm = digits = 0
    decimals = -1
    for ch in data[pos + 4:]:
        if ch == 46 and digits and decimals < 0:
            decimals = 0
            continue
        if not 48 <= ch <= 57:
            return None
        if decimals < 2:
            cm = cm * 10 + ch - 48
        if cm > 65535:
            return None
        if decimals >= 0:
            decimals += 1
        digits += 1
    if not digits or decimals == 0:
        return None
    if decimals < 0:
        cm *= 100
    elif decimals == 1:
        cm *= 10
    if 0 < cm <= 65535:
        return ("moving" if data[:4] == b"mov," else "still", cm)
    return None


class Presence:
    """Call feed with successive bytes-like chunks and expire even during silence."""

    def __init__(self, name):
        if name not in ("LD2410", "LD2410S", "LD1125H", "MR24HPC1"):
            raise ValueError("Unsupported UART sensor")
        self.name = name
        self.pending = bytearray()
        self.overflow = False
        self.frames = self.rejected = 0
        self.last = self.last_byte = 0
        self.state, self.cm = "unknown", None

    def expire(self, now, timeout):
        if now - self.last > timeout:
            self.state, self.cm = "unknown", None
        if now - self.last_byte > timeout:
            self.overflow = False
            del self.pending[:]

    def _size(self):
        b = self.pending
        if self.name == "LD2410S" and b[0] == 0x6E:
            return 5
        seeed = self.name == "MR24HPC1"
        header = b"\x53\x59" if seeed else HEADER
        n = min(len(b), len(header))
        if b[:n] != header[:n]:
            return 0
        if len(b) < 6:
            return 6
        if seeed:
            return b[5] + 9 if b[4] == 0 and b[5] <= 71 else -1
        lengths = (70,) if self.name == "LD2410S" else (13, 33, 35)
        length = _word(b, 4)
        return length + 10 if length in lengths else -1

    def _decode(self, b):
        if self.name == "MR24HPC1":
            if b[-2:] != b"\x54\x43" or sum(b[:-3]) & 255 != b[-3]:
                return None
            cmd = b[3] & 127
            if b[2] != 128 or cmd not in (1, 2):
                return ()  # unrelated well-formed packet
            if len(b) != 10 or b[6] > cmd:
                return None
            states = ("clear", "present") if cmd == 1 else ("clear", "still", "moving")
            return states[b[6]], None
        if len(b) != 5 and b[-4:] != TAIL:
            return None
        if self.name == "LD2410S":
            short = len(b) == 5
            if (short and b[4] != 0x62) or (not short and b[6] != 1):
                return None
            pos = 1 if short else 7
            if b[pos] > 3:
                return None
            if b[pos] < 2:
                return "clear", None
            return "present", _word(b, pos + 1) or None
        if (b[6] != (2 if len(b) == 23 else 1) or b[7] != 0xAA
                or b[8] > 3 or b[-6:-4] != b"\x55\x00"):
            return None
        if not b[8]:
            return "clear", None
        moving = _word(b, 9) if b[8] & 1 else 0
        still = _word(b, 12) if b[8] & 2 else 0
        fallback = min(moving, still) if moving and still else moving or still
        return ("clear", "moving", "still", "both")[b[8]], _word(b, 15) or fallback or None

    def _accept(self, result, now):
        if result is None:
            self.rejected += 1
        elif result:
            self.frames += 1
            self.state, self.cm = result
            self.last = now

    def feed(self, chunk, now):
        b = self.pending
        self.last_byte = now
        for byte in chunk:
            if self.name == "LD1125H":
                if byte in (10, 13):
                    if b and not self.overflow:
                        self._accept(_text(b), now)
                    del b[:]
                    self.overflow = False
                elif len(b) < 80:
                    b.append(byte)
                elif not self.overflow:
                    self.rejected += 1
                    self.overflow = True
                continue
            b.append(byte)
            while b:
                size = self._size()
                if size > len(b):
                    break
                if size == 0:
                    del b[0]
                    continue
                result = self._decode(b[:size]) if size > 0 else None
                self._accept(result, now)
                del b[:size if result is not None else 1]
