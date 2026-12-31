"""Stage the verified v3 release on the Pages origin. Pass an optional local ZIP."""
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "docs/install"
ASSETS = SITE / "assets"
VERSION = "v3.0.0"
RELEASE = f"https://github.com/eric-rolph/esp32-radar-tracker/releases/download/{VERSION}/"
SHA256 = "f927366b1279afe40c1e307a24e3a10f785b31383a1be7ae2acdbf0090ac64b5"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def flash_binary(data, key):
    """Accept only the release's contiguous AVR or Teensy 4.1 HEX layout."""
    lines = data.decode("ascii").strip().splitlines()
    require(lines.pop() == ":00000001FF", "Missing HEX terminator")
    limit = 32256 if key == "uno" else 253952
    if key == "teensy41":
        require(lines.pop(0) == ":0200000460009A" and lines.pop() == ":040000056000100087",
                "Unexpected Teensy FlexSPI base or entry point")
        limit = 65536  # One contiguous 64 KiB window at 0x60000000 in v3.
    image = bytearray()
    for line in lines:
        row = bytes.fromhex(line[1:])
        address = int.from_bytes(row[1:3], "big")
        require(line.startswith(":") and row[3] == 0 and len(row) == row[0] + 5
                and sum(row) % 256 == 0 and address == len(image), "Unexpected HEX record")
        image.extend(row[4:-1])
    require(0 < len(image) <= limit, "Application outside expected range")
    return image


def stage(data):
    require(hashlib.sha256(data).hexdigest() == SHA256, "Unexpected release digest")
    boards = json.loads((SITE / "boards.json").read_text())
    ASSETS.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        builds = {c["preset"]: c for c in manifest["configurations"]}
        require(manifest["version"] == VERSION and len(builds) == len(boards)
                and set(builds) == {b["id"] for b in boards}, "Configuration mismatch")
        for board in boards:
            key = board["id"]
            build = builds[key]
            require((build["display"] or "No display") == board["display"] and
                    board["sensor"].startswith(build["sensor"]) and
                    (key in ("demo", "mega-seeed") or board["board"] == build["board"]), key)
            folder = ASSETS / key
            folder.mkdir(exist_ok=True)
            for name in ["Install.pdf", "Wiring.svg"]:
                (folder / name).write_bytes(archive.read(f"{key}/{name}"))
            for fw in build["firmware"]:
                name = fw["name"]
                raw = archive.read(f"{key}/{name}")
                require(hashlib.sha256(raw).hexdigest() == fw["sha256"], name)
                (folder / name).write_bytes(raw)
                if board["method"] in ("avr", "teensy"):
                    image = flash_binary(raw, key)
                    (folder / "flash.bin").write_bytes(image)
                    build["binary"] = dict(name="flash.bin", bytes=len(image),
                                           sha256=hashlib.sha256(image).hexdigest())
    licenses = ["@espressif/esptool-js/LICENSE", "esp-flasher-stub/LICENSE-APACHE",
                "esp-flasher-stub/LICENSE-MIT", "pako/LICENSE", "atob-lite/LICENSE.md"]
    modules = Path(__file__).parent / "node_modules"
    (ASSETS / "licenses.txt").write_text("\n\n".join(
        name + "\n" + (modules / name).read_text(encoding="utf-8") for name in licenses
    ), encoding="utf-8")
    (ASSETS / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"Staged {len(builds)} verified {VERSION} configurations")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        stage(Path(sys.argv[1]).read_bytes())
    else:
        with urllib.request.urlopen(RELEASE + f"Radar-Tracker-{VERSION}-All-13.zip", timeout=60) as response:
            stage(response.read(10_000_000))
