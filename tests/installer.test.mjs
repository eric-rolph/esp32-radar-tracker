// Run after utils/installer/prepare.py and npm run build. No physical USB access.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { programAvr } from '../docs/install/avr.js';
import { checkTarget } from '../docs/install/assets/esp.js';
import { install } from '../docs/install/device.js';

const read = path => readFileSync(new URL('../docs/install/' + path, import.meta.url));
const boards = JSON.parse(read('boards.json'));
const builds = JSON.parse(read('assets/manifest.json')).configurations;
const noop = () => {};
const xor = bytes => bytes.reduce((x, y) => x ^ y, 0);
globalThis.fetch = async path => new Response(read(path));

test('every hardware triple has exactly one release image and matching documents', () => {
  const choices = new Set(boards.map(b => [b.board, b.sensor, b.display].join('/')));
  assert.equal(choices.size, 13);
  assert.equal(builds.length, 13);
  for (const { id } of boards) {
    const b = builds.find(x => x.preset === id);
    const folder = 'assets/' + id + '/';
    assert.ok(read(folder + 'Wiring.svg').includes('<svg'));
    assert.ok(read(folder + 'Install.pdf').includes('%PDF'));
    for (const f of b.firmware.concat(b.binary || [])) {
      const data = read(folder + f.name);
      assert.equal(data.length, f.bytes);
      assert.equal(createHash('sha256').update(data).digest('hex'), f.sha256);
    }
  }
});

test('bad digest stops before opening a device', async () => {
  const board = boards.find(b => b.id === 'uno');
  const image = builds.find(b => b.preset === board.id).binary;
  await assert.rejects(install(null, board, { ...image, sha256: '' }, noop), /integrity/);
});

test('ESP family, capacity and security checks fail closed', async () => {
  for (const board of boards.filter(b => b.method === 'esp')) {
    let security = 0;
    const loader = {
      chip: { CHIP_NAME: board.chip, readEfuse: async () => security },
      getSecurityInfo: async () => ({ flashCryptCnt: security, parsedFlags: { SECURE_BOOT_EN: false } }),
      detectFlashSize: async () => board.flash,
    };
    await checkTarget(loader, board);
    await assert.rejects(checkTarget(loader, { ...board, chip: 'ESP8266' }), /Detected/);
    await assert.rejects(checkTarget(loader, { ...board, flash: '1MB' }), /Expected/);
    security = 1 << 20;
    await assert.rejects(checkTarget(loader, board), /Protected/);
    security = 0x10;
    await assert.rejects(checkTarget(loader, board), /Protected/);
  }
});

function emulate(id, badChip = false, corrupt = false) {
  const uno = id === 'uno';
  const signature = uno ? [0x1e, 0x95, 0x0f] : [0x1e, 0x98, 1];
  if (badChip) signature[2] = 0;
  const memory = new Uint8Array(32768);
  let pos = 0, writes = 0;
  function write(bytes) {
    assert.equal(bytes.length, uno ? 128 : 256);
    assert.equal(pos, writes * bytes.length);
    memory.set(bytes, pos);
    ++writes;
  }
  function readPage(size) {
    const data = memory.slice(pos, pos + size);
    if (corrupt) data[0] ^= 1;
    return data;
  }
  function exchange(packet, len) {
    const cmd = uno ? packet : packet.slice(5, -1);
    let reply = [];
    if (uno) {
      assert.equal(cmd.at(-1), 0x20);
      switch (cmd[0]) {
        case 0x30: case 0x50: case 0x51: break;
        case 0x75: reply = signature; break;
        case 0x55: pos = (cmd[1] + cmd[2] * 256) * 2; break;
        case 0x64: write(cmd.slice(4, -1)); break;
        case 0x74: reply = readPage(cmd[1] * 256 + cmd[2]); break;
        default: assert.fail('Unknown Optiboot command');
      }
      reply = [0x14, ...reply, 0x10];
    } else {
      assert.equal(packet[0], 0x1b);
      assert.equal(xor(packet), 0);
      assert.equal(cmd.length, packet[2] * 256 + packet[3]);
      switch (cmd[0]) {
        case 1: reply = [8, ...Buffer.from('AVRISP_2')]; break;
        case 0x10: case 0x11: break;
        case 0x1b: reply = [signature[cmd[4]], 0]; break;
        case 0x06: pos = Buffer.from(cmd).readUInt32BE(1) * 2; break;
        case 0x13: write(cmd.slice(10)); break;
        case 0x14: reply = [...readPage(cmd[1] * 256 + cmd[2]), 0]; break;
        default: assert.fail('Unknown STK500v2 command');
      }
      const count = reply.length + 2;
      reply = [0x1b, packet[1], count >> 8, count & 255, 14, cmd[0], 0, ...reply];
      reply.push(xor(reply));
    }
    assert.equal(len, reply.length);
    return Uint8Array.from(reply);
  }
  return { exchange, memory, writes: () => writes };
}

for (const { id } of boards.filter(b => b.method === 'avr')) {
  test(id + ' writes, reads back, rejects a wrong chip and detects corruption', async () => {
    const data = read('assets/' + id + '/flash.bin');
    const target = emulate(id);
    await programAvr(id, data, target.exchange, noop);
    assert.deepEqual(Buffer.from(target.memory.slice(0, data.length)), data);
    const wrong = emulate(id, true);
    await assert.rejects(programAvr(id, data, wrong.exchange, noop), /different chip/);
    assert.equal(wrong.writes(), 0);
    await assert.rejects(programAvr(id, data, emulate(id, false, true).exchange, noop), /Verification/);
  });
}

test('Teensy HalfKay accepts only model 0x25 and sends addressed blocks before reboot', async () => {
  const board = boards.find(b => b.method === 'teensy');
  const file = builds.find(b => b.preset === board.id).binary;
  const reports = [];
  const device = {
    vendorId: 0x16c0, productId: 0x0478, collections: [{ usagePage: 0xff9c, usage: 0x24 }],
    open() { this.opened = true; }, close() { this.opened = false; },
    sendReport(id, bytes) { assert.equal(id, 0); reports.push(Buffer.from(bytes)); },
  };
  await assert.rejects(install(device, board, file, noop), /Teensy/);
  assert.equal(reports.length, 0);
  device.collections[0].usage = 0x25;
  await install(device, board, file, noop);
  assert.equal(device.opened, false);
  assert.equal(reports.pop().readUIntLE(0, 3), 0xffffff);
  reports.forEach((r, i) => assert.equal(r.readUIntLE(0, 3), i * 1024));
  assert.deepEqual(Buffer.concat(reports.map(r => r.subarray(64))).subarray(0, file.bytes),
    read('assets/teensy41/flash.bin'));
});

const markers = {
  pico: 'Board-ID: RPI-RP2\r\n',
  m0: 'Board-ID: SAMD21G18A-Feather-v0\r\n',
  nrf: 'Board-ID: nRF52840-Feather-revE\r\nSoftDevice: S140 6.1.1\r\n',
  stm: 'Unique ID: 07401234abcd\r\n',
};
for (const board of boards.filter(b => markers[b.method])) {
  test(board.id + ' copies only to an identified boot drive', async () => {
    const build = builds.find(b => b.preset === board.id);
    const file = build.firmware.find(f => f.name.endsWith('.uf2')) || build.firmware[0];
    let stored, marker = markers.nrf.replace('6.1.1', '7.3.0');
    const dir = {
      getFileHandle(name, opts) {
        if (!opts?.create) return { getFile: () => new Blob([marker]) };
        return { createWritable: () => ({ write: bytes => { stored = bytes; }, close: noop }) };
      },
    };
    await assert.rejects(install(dir, board, file, noop), /Cannot confirm/);
    assert.equal(stored, undefined);
    marker = markers[board.method];
    await install(dir, board, file, noop);
    assert.deepEqual(Buffer.from(stored), read('assets/' + board.id + '/' + file.name));
  });
}
