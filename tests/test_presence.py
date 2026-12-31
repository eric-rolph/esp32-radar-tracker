"""Protocol fixtures and one simulated firmware iteration per input."""
import json
import os
import random
import subprocess
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

CP = Path(__file__).resolve().parents[1] / "circuitpython"
sys.path.insert(0, str(CP))
from presence import Presence, QUERY

SAMPLES = [
    ("LD2410", bytes.fromhex("f4 f3 f2 f1 0d 00 02 aa 03 96 00 54 47 00 32 00 00 55 00 f8 f7 f6 f5"), "both", 71),
    ("LD2410S", b"\x6e\x02\x23\x01\x62", "present", 291),
    ("LD1125H", b"mov, dis=1.20\r\n", "moving", 120),
    ("MR24HPC1", bytes.fromhex("53 59 80 82 00 01 01 b0 54 43"), "still", None),
]


@pytest.mark.parametrize("sensor,data,state,cm", SAMPLES)
def test_split_and_stale(sensor, data, state, cm):
    for i in range(len(data) + 1):
        decoder = Presence(sensor)
        decoder.feed(b"x" * 600 + b"\r\n" + data[:i], 10)
        decoder.feed(data[i:], 10)
        assert decoder.frames == 1
        assert (decoder.state, decoder.cm) == (state, cm)
        assert len(decoder.pending) <= 80
        decoder.expire(14, 3)
        assert (decoder.state, decoder.cm) == ("unknown", None)


def test_bad_length_and_resync():
    d = Presence("LD2410")
    report = SAMPLES[0][1]
    d.feed(report[:4] + b"\xff\xff" + report[:9] + report, 5)
    assert d.frames == 1 and d.rejected == 2
    clear = bytearray(report)
    clear[8] = 0
    d.feed(clear, 5)
    assert d.cm is None and d.state == "clear"
    engineering = report[:4] + b"\x23\x00\x01" + report[7:17] + bytes(22) + report[-6:]
    d.feed(engineering, 6)
    assert d.frames == 3 and d.cm == 71


def test_full_and_minimal():
    d = Presence("LD2410S")
    d.feed(bytes.fromhex("f4 f3 f2 f1 46 00 01 03 7b 00") + bytes(66) + bytes.fromhex("f8 f7 f6 f5"), 5)
    assert d.cm == 123
    d.feed(b"\x6e\x02\xff\xff\x60\x6e\x01\x11\x11\x62", 6)
    assert d.cm is None and d.state == "clear" and d.rejected == 1


def test_bad_checksum_and_text():
    assert sum(QUERY[:7]) & 255 == QUERY[7]
    d = Presence("MR24HPC1")
    d.feed(bytes.fromhex("53 59 80 02 00 01 01 31 54 43"), 1)
    assert d.frames == 0 and d.rejected == 1
    d = Presence("LD1125H")
    for value in (b"NaN", b"1.", b".2", b"-1", b"1e3", b"0", b"1.2.3", b"1234", b"1" * 150):
        d.feed(b"mov,dis=" + value + b"\n", 1)
    assert d.frames == 0 and d.rejected == 9
    d.feed(b"occ,dis=0.427\r", 2)
    assert d.state == "still" and d.cm == 42


@pytest.mark.parametrize("sensor,data,state,cm", SAMPLES + [
    ("GPIO", b"", "present", None),
    ("LD2450", bytes.fromhex("aa ff 03 00 2c 01 90 81") + bytes(20) + b"\x55\xcc", "present", 50),
])
def test_firmware_headless(sensor, data, state, cm, monkeypatch, capsys):
    class StopLoop(Exception):
        pass

    def stop(_):
        raise StopLoop

    writes = []
    port = SimpleNamespace(in_waiting=len(data), read=lambda n: data[:n], write=writes.append)
    pin = SimpleNamespace(value=True, switch_to_input=lambda: None)
    monkeypatch.setitem(sys.modules, "board", SimpleNamespace(TX=1, RX=2, D5=5))
    monkeypatch.setitem(sys.modules, "busio", SimpleNamespace(UART=lambda *args, **kw: port))
    monkeypatch.setitem(sys.modules, "digitalio", SimpleNamespace(DigitalInOut=lambda p: pin))
    monkeypatch.setitem(sys.modules, "time", SimpleNamespace(monotonic=lambda: 4, sleep=stop))
    monkeypatch.setitem(sys.modules, "adafruit_ssd1306", None)
    code = (CP / "code.py").read_text(encoding="utf-8").replace('SENSOR = "LD2450"', f'SENSOR = "{sensor}"')
    with pytest.raises(StopLoop):
        exec(compile(code, "code.py", "exec"), {})
    payload = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert payload["sensor"] == sensor and payload["state"] == state
    assert payload["range_cm"] == cm
    assert payload["zone"] == (cm is None or cm <= 120)
    assert ("ld2450" in payload) == (sensor == "LD2450")
    assert writes == ([QUERY] if sensor == "MR24HPC1" else [])

@pytest.mark.skipif(not os.getenv("RADAR_TEST_EXE"), reason="Set RADAR_TEST_EXE to the C++ test executable")
def test_cross_language_streams():
    rng = random.Random(2450)
    inputs, expected = [], []
    for sensor, data, _, _ in SAMPLES:
        for _ in range(250):
            # Truncated headers, altered bytes, unrelated noise and valid packets.
            damaged = bytearray(data)
            damaged[rng.randrange(len(data))] ^= 1 << rng.randrange(8)
            chunks = [rng.randbytes(rng.randrange(128)), data[:rng.randrange(len(data))],
                      bytes(damaged), data, b"\n", rng.randbytes(rng.randrange(30))]
            rng.shuffle(chunks)
            stream = b"".join(chunks)
            decoder = Presence(sensor)
            for chunk in chunks:
                decoder.feed(chunk, 1)
                assert len(decoder.pending) <= 80
            inputs.append(sensor + " " + " ".join(map(str, stream)) + " -1")
            expected.append(f"{decoder.frames} {decoder.rejected} {decoder.state} {decoder.cm or 0}")
    result = subprocess.run([os.environ["RADAR_TEST_EXE"], "--replay"],
                            input="\n".join(inputs), text=True, capture_output=True,
                            timeout=30, check=True)
    assert result.stdout.splitlines() == expected
