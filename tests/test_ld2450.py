"""Unit tests for the pure-Python HLK-LD2450 radar protocol parser."""
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "circuitpython"))

from ld2450 import HEADER, TAIL, decode_signed16, extract_latest_targets, parse_frame


def _enc_sm16(val: int) -> bytes:
    """Encode signed int into HLK-LD2450 sign-magnitude 16-bit LE."""
    if val >= 0:
        raw = 0x8000 | val
    else:
        raw = abs(val)
    return struct.pack("<H", raw)


def _build_frame(targets):
    body = bytearray()
    for i in range(3):
        if i < len(targets):
            x, y, spd, res = targets[i]
        else:
            x = y = spd = res = 0
        body.extend(_enc_sm16(x))
        body.extend(_enc_sm16(y))
        body.extend(_enc_sm16(spd))
        body.extend(struct.pack("<H", res))
    return HEADER + bytes(body) + TAIL


def test_decode_signed16_sign_magnitude():
    assert decode_signed16(0x00, 0x00) == 0
    assert decode_signed16(0x8000 & 0xFF, 0x80) == 0  # +0 (0x8000)
    assert decode_signed16(0x01, 0x80) == 1
    assert decode_signed16(0x01, 0x00) == -1
    assert decode_signed16(0xE8, 0x83) == 1000   # +1000 mm (0x83E8)
    assert decode_signed16(0xE8, 0x03) == -1000  # -1000 mm (0x03E8)
    assert decode_signed16(0x32, 0x80) == 50     # +50 cm/s
    assert decode_signed16(0x32, 0x00) == -50    # -50 cm/s
    assert decode_signed16(0xFF, 0xFF) == 32767
    assert decode_signed16(0xFF, 0x7F) == -32767


def test_parse_frame_validation_and_empty_targets():
    assert parse_frame(b"") is None
    assert parse_frame(b"\x00" * 29) is None
    assert parse_frame(b"\x00" * 31) is None

    valid = bytearray(_build_frame([(100, 200, 0, 360)]))
    bad_hdr = bytearray(valid)
    bad_hdr[0] = 0xAB
    assert parse_frame(bytes(bad_hdr)) is None

    bad_tail = bytearray(valid)
    bad_tail[-1] = 0xCD
    assert parse_frame(bytes(bad_tail)) is None

    empty_frame = _build_frame([])
    assert parse_frame(empty_frame) == []


def test_parse_multi_target_frame():
    frame = _build_frame([
        (-1200, 1600, -45, 360),
        (2000, 3000, 25, 360),
        (0, 500, 0, 180),
    ])
    targets = parse_frame(frame)
    assert targets is not None
    assert len(targets) == 3

    t1, t2, t3 = targets
    assert t1["id"] == 1
    assert t1["x_mm"] == -1200
    assert t1["y_mm"] == 1600
    assert t1["speed_cm_s"] == -45
    assert math.isclose(t1["distance_m"], 2.0, rel_tol=1e-4)
    assert t1["angle_deg"] < 0

    assert t2["id"] == 2
    assert t2["x_mm"] == 2000
    assert t2["y_mm"] == 3000
    assert t2["speed_cm_s"] == 25
    assert math.isclose(t2["distance_m"], math.sqrt(2.0**2 + 3.0**2), rel_tol=1e-4)

    assert t3["id"] == 3
    assert math.isclose(t3["distance_m"], 0.5, rel_tol=1e-4)
    assert math.isclose(t3["angle_deg"], 0.0, abs_tol=1e-4)


def test_extract_latest_targets_resyncs_over_noise():
    f1 = _build_frame([(500, 1000, 10, 360)])
    f2 = _build_frame([(-300, 2400, -20, 360)])
    buf = bytearray(b"\x00\x99\xAA\x01" + f1 + b"\xDE\xAD" + f2 + b"\xAA\xFF")
    found, latest = extract_latest_targets(buf)
    assert found is True
    assert len(latest) == 1
    assert latest[0]["x_mm"] == -300
    assert latest[0]["y_mm"] == 2400
    # Trailing partial header retained cleanly for next read
    assert bytes(buf) == b"\xAA\xFF"


def test_extract_latest_targets_resyncs_after_false_header_inside_window():
    # False header followed by 6 garbage bytes, then real frame starts at offset 10
    real_frame = _build_frame([(600, 800, 15, 360)])
    buf = bytearray(HEADER + b"\x11\x22\x33\x44\x55\x66" + real_frame)
    found, latest = extract_latest_targets(buf)
    assert found is True
    assert len(latest) == 1
    assert latest[0]["x_mm"] == 600
    assert latest[0]["y_mm"] == 800
    assert len(buf) == 0


def test_extract_latest_targets_handles_split_header_at_bad_tail():
    # False header + 23 garbage bytes + first 3 bytes of real header at bytes 27..29
    real_frame = _build_frame([(-400, 1200, -10, 360)])
    bad_window = HEADER + (b"\x01" * 23) + HEADER[:3]
    assert len(bad_window) == 30
    buf = bytearray(bad_window)
    found, _ = extract_latest_targets(buf)
    assert found is False
    # Add rest of real frame (starting with 0x00, 4th header byte)
    buf.extend(real_frame[3:])
    found, latest = extract_latest_targets(buf)
    assert found is True
    assert len(latest) == 1
    assert latest[0]["x_mm"] == -400
    assert latest[0]["y_mm"] == 1200
    assert len(buf) == 0


def test_extract_latest_targets_returns_empty_list_on_zero_target_frame():
    buf = bytearray(_build_frame([]))
    found, latest = extract_latest_targets(buf)
    assert found is True
    assert latest == []
    assert len(buf) == 0
