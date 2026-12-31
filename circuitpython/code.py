"""CircuitPython radar tracker. Copy code.py, ld2450.py and presence.py.

Use diagnostic for USB only. 128x64 SSD1306 supports alien, sweep and minimal.
128x32 uses compact text. Presence reports never receive artificial positions.
"""

import json
import math
import time
import board
import busio

SENSOR = "LD2450"  # LD2450 | LD2410 | LD2410S | LD1125H | MR24HPC1 | GPIO
DISPLAY_MODE = "alien"  # alien | sweep | minimal | diagnostic
OLED_HEIGHT = 64
MAX_RANGE_MM = 6000
ZONE_CM = 120
HYSTERESIS_CM = 20
STALE_TIMEOUT_S = 0.5 if SENSOR in ("LD2450", "LD2410") else 3.0
STREAM_JSON_SERIAL = True
UART_BAUD = 256000 if SENSOR in ("LD2450", "LD2410") else (9600 if SENSOR == "MR24HPC1" else 115200)

# Set these explicitly on boards without TX/RX aliases, e.g. GP0/GP1 on Pico.
UART_TX = getattr(board, "IO43", getattr(board, "TX", None))
UART_RX = getattr(board, "IO44", getattr(board, "RX", None))
PRESENCE_PIN = getattr(board, "D5", None)
PRESENCE_ACTIVE_HIGH = True

if OLED_HEIGHT not in (32, 64):
    raise ValueError("OLED_HEIGHT must be 32 or 64")
if SENSOR == "LD2450":
    from ld2450 import extract_latest_targets
elif SENSOR == "GPIO":
    import digitalio
    if PRESENCE_PIN is None:
        raise ValueError("Set PRESENCE_PIN to your sensor output pin")
    pin = digitalio.DigitalInOut(PRESENCE_PIN)
    pin.switch_to_input()
else:
    from presence import Presence, QUERY
    decoder = Presence(SENSOR)

# Optional onboard NeoPixel proximity indicator
try:
    import neopixel
    pixel = neopixel.NeoPixel(board.NEOPIXEL, 1, brightness=0.25)
    pixel.fill((0, 12, 4))
except Exception:
    pixel = None

# Initialize OLED with automatic 0x3D -> 0x3C address fallback
oled = None
if DISPLAY_MODE != "diagnostic":
    try:
        import adafruit_ssd1306
        i2c = board.STEMMA_I2C() if hasattr(board, "STEMMA_I2C") else board.I2C()
        for addr in (0x3D, 0x3C):
            try:
                oled = adafruit_ssd1306.SSD1306_I2C(128, OLED_HEIGHT, i2c, addr=addr)
                break
            except (OSError, ValueError):
                continue
    except (ImportError, AttributeError, OSError, ValueError, RuntimeError) as exc:
        print("OLED unavailable:", exc)
    if oled is None:
        print("Continuing in serial-only mode.")

uart = None
if SENSOR != "GPIO":
    if UART_RX is None or (SENSOR == "MR24HPC1" and UART_TX is None):
        raise ValueError("Set UART_RX and UART_TX for your board")
    uart = busio.UART(UART_TX, UART_RX, baudrate=UART_BAUD, receiver_buffer_size=1024, timeout=0)

CX, CY = 64, 60
R_MAX = 50
buf = bytearray()
targets = []
last_frame_t = None
sweep_deg = -60
last_draw = time.monotonic()
last_serial = last_query = 0.0
state, range_cm = "unknown", None
in_zone = False
entries = 0


def _draw_arc(radius, step_deg=6):
    for deg in range(-60, 61, step_deg):
        rad = math.radians(deg)
        x = int(CX + radius * math.sin(rad))
        y = int(CY - radius * math.cos(rad))
        if 0 <= x < 128 and 0 <= y < 64:
            oled.pixel(x, y, 1)


def _draw_line(x0, y0, x1, y1):
    steps = max(abs(x1 - x0), abs(y1 - y0), 1)
    for s in range(steps + 1):
        x = int(x0 + (x1 - x0) * s / steps)
        y = int(y0 + (y1 - y0) * s / steps)
        if 0 <= x < 128 and 0 <= y < 64:
            oled.pixel(x, y, 1)


def _plot_target(t, idx):
    scale = R_MAX / float(MAX_RANGE_MM)
    px = int(CX + t["x_mm"] * scale)
    py = int(CY - t["y_mm"] * scale)
    if not (2 <= px < 126 and 10 <= py < 62):
        return
    if idx == 0:
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                if dx * dx + dy * dy <= 4:
                    oled.pixel(px + dx, py + dy, 1)
    elif idx == 1:
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, -1), (-1, 1), (1, 1)):
            oled.pixel(px + dx, py + dy, 1)
    else:
        for d in range(-2, 3):
            oled.pixel(px + d, py, 1)
            oled.pixel(px, py + d, 1)


def render_oled():
    global sweep_deg
    if oled is None:
        return
    oled.fill(0)

    if SENSOR != "LD2450" or OLED_HEIGHT == 32:
        oled.text(SENSOR + " " + state, 0, 0, 1)
        distance = "{} cm".format(range_cm) if range_cm else "--"
        oled.text(distance + ("  ALERT" if in_zone else ""), 0, 11, 1)
        label = "Targets {}".format(len(targets)) if SENSOR == "LD2450" else "Entries {}".format(entries)
        oled.text(label, 0, 22, 1)
        oled.show()
        return

    if DISPLAY_MODE == "minimal":
        oled.text("LD2450 TARGETS: {}".format(len(targets)), 0, 0, 1)
        for i, t in enumerate(targets[:3]):
            line = "T{}:{:.2f}m {:+d}cm/s".format(t["id"], t["distance_m"], t["speed_cm_s"])
            oled.text(line[:21], 0, 16 + i * 14, 1)
        if not targets:
            oled.text("Scanning +/-60 deg...", 0, 28, 1)
        oled.show()
        return

    # Cone edges (+/- 60 deg) and 2m / 4m / 6m range arcs
    for deg in (-60, 60):
        rad = math.radians(deg)
        _draw_line(CX, CY, int(CX + R_MAX * math.sin(rad)), int(CY - R_MAX * math.cos(rad)))
    for r in (R_MAX // 3, (2 * R_MAX) // 3, R_MAX):
        _draw_arc(r, step_deg=6 if DISPLAY_MODE == "alien" else 3)

    if DISPLAY_MODE == "sweep":
        rad = math.radians(sweep_deg)
        _draw_line(CX, CY, int(CX + R_MAX * math.sin(rad)), int(CY - R_MAX * math.cos(rad)))
        sweep_deg += 8
        if sweep_deg > 60:
            sweep_deg = -60

    for i, t in enumerate(targets):
        _plot_target(t, i)

    if targets:
        nearest = min(targets, key=lambda item: item["distance_m"])
        oled.text("{:.2f}m".format(nearest["distance_m"]), 0, 0, 1)
        oled.text("N={}".format(len(targets)), 104, 0, 1)
    else:
        oled.text("CLEAR", 0, 0, 1)
    oled.show()


print("{} ready (mode={})".format(SENSOR, DISPLAY_MODE))

while True:
    now = time.monotonic()
    if SENSOR == "GPIO":
        state = "present" if pin.value == PRESENCE_ACTIVE_HIGH else "clear"
    else:
        if SENSOR == "LD2450":
            if last_frame_t is not None and now - last_frame_t > STALE_TIMEOUT_S:
                targets = []
                last_frame_t = None
                del buf[:]
        else:
            decoder.expire(now, STALE_TIMEOUT_S)
            if SENSOR == "MR24HPC1" and now - last_query >= 1:
                uart.write(QUERY)
                last_query = now
        chunk = uart.read(min(256, uart.in_waiting)) if uart.in_waiting else None
        if SENSOR == "LD2450":
            if chunk:
                buf.extend(chunk)
                found, latest = extract_latest_targets(buf)
                if found:
                    targets = latest
                    last_frame_t = now
            state = "unknown" if last_frame_t is None else ("present" if targets else "clear")
            range_cm = int(min(t["distance_m"] for t in targets) * 100 + 0.5) if targets else None
        else:
            if chunk:
                decoder.feed(chunk, now)
            state, range_cm = decoder.state, decoder.cm

    threshold = ZONE_CM + (HYSTERESIS_CM if in_zone else 0)
    if SENSOR in ("GPIO", "MR24HPC1"):
        inside = state not in ("clear", "unknown")
    else:
        inside = range_cm is not None and range_cm <= threshold
    if inside and not in_zone:
        entries += 1
    in_zone = inside

    if pixel is not None:
        if in_zone:
            pixel.fill((35, 0, 0))
        elif range_cm and range_cm < 280:
            pixel.fill((28, 16, 0))
        elif state not in ("unknown", "clear"):
            pixel.fill((0, 25, 10))
        else:
            pixel.fill((0, 6, 3))

    if STREAM_JSON_SERIAL and now - last_serial >= 0.1:
        last_serial = now
        payload = {"sensor": SENSOR, "state": state, "range_cm": range_cm,
                   "zone": in_zone, "entries": entries}
        if SENSOR == "LD2450":
            payload["ld2450"] = [[t["x_mm"], t["y_mm"], t["speed_cm_s"],
                                  round(t["distance_m"], 2)] for t in targets]
        elif SENSOR != "GPIO":
            payload["frames"] = decoder.frames
            payload["rejected"] = decoder.rejected
        print(json.dumps(payload))

    if now - last_draw >= 0.1:
        last_draw = now
        try:
            render_oled()
        except (OSError, RuntimeError) as exc:
            print("OLED disabled. Check wiring and font5x8.bin.", exc)
            oled = None
    time.sleep(0.01)
