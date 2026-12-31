import { flashAvr } from './avr.js';

const halfKay = { vendorId: 0x16c0, productId: 0x0478, usagePage: 0xff9c, usage: 0x25 };

export function connection(method) {
  if (method === 'esp' || method === 'avr') return 'Web Serial';
  if (method === 'teensy') return 'WebHID';
  return 'USB drive';
}

export function supported(method) {
  if (!window.isSecureContext || !crypto.subtle) return false;
  switch (connection(method)) {
    case 'Web Serial': return !!navigator.serial?.requestPort;
    case 'WebHID': return !!navigator.hid?.requestDevice;
    default: return !!window.showDirectoryPicker;
  }
}

export function chooseDevice(method) {
  switch (connection(method)) {
    case 'Web Serial': return navigator.serial.requestPort();
    case 'WebHID': return navigator.hid.requestDevice({ filters: [halfKay] }).then(([device]) => device);
    default: return window.showDirectoryPicker({ mode: 'readwrite' });
  }
}

async function flashTeensy(device, image, progress) {
  // PJRC HalfKay 3, Teensy 4.1 only. Do not accept other 0x0478 bootloaders.
  if (device.vendorId !== halfKay.vendorId || device.productId !== halfKay.productId ||
      !device.collections.some(c => c.usagePage === halfKay.usagePage && c.usage === halfKay.usage) ||
      !image.length || image.length > 8126464) {
    throw new Error('Select an unlocked Teensy 4.1 in programming mode.');
  }
  await device.open();
  try {
    for (let offset = 0; offset < image.length; offset += 1024) {
      const block = new Uint8Array(1088);
      new DataView(block.buffer).setUint32(0, offset, true);
      block.fill(255, 64);
      block.set(image.subarray(offset, offset + 1024), 64);
      await device.sendReport(0, block);
      progress('Sending firmware', Math.min(99, (offset + 1024) / image.length * 100));
    }
    const reboot = new Uint8Array(1088);
    reboot.fill(255, 0, 3);
    await device.sendReport(0, reboot);
    return 'Sent to Teensy. Check the live scope after reboot. HalfKay has no read-back verification.';
  } finally {
    if (device.opened) await device.close();
  }
}

async function readMarker(dir, name) {
  try {
    const handle = await dir.getFileHandle(name);
    const file = await handle.getFile();
    return file.size < 16384 ? await file.text() : '';
  } catch (error) {
    if (error.name === 'NotFoundError') return '';
    throw error;
  }
}

async function matchVolume(dir, method) {
  if (method === 'stm') {
    // Legacy ST-LINK/V2-1 MSD. Require the F411RE board prefix, never just a drive name.
    const details = await readMarker(dir, 'DETAILS.TXT');
    const htm = await readMarker(dir, 'MBED.HTM');
    return /^Unique ID:\s*0740[\da-f]+/im.test(details) || /[?&]code=0740[\da-f]+/i.test(htm);
  }
  const info = await readMarker(dir, 'INFO_UF2.TXT');
  const id = info.match(/^Board-ID:[ \t]*(.+)$/im)?.[1].trim();
  if (method === 'pico') return id === 'RPI-RP2';
  if (method === 'm0') return id === 'SAMD21G18A-Feather-v0';
  if (method === 'nrf') {
    return id === 'nRF52840-Feather-revE' && /^SoftDevice:[ \t]*S140 6\.1\.1[ \t]*$/im.test(info);
  }
  return false;
}

async function copyToBoard(dir, method, image, progress) {
  if (!await matchVolume(dir, method)) {
    throw new Error('Cannot confirm the boot drive or version. Check the installation sheet. Nothing was copied.');
  }
  progress('Copying to the board', 45);
  const file = await dir.getFileHandle(method === 'stm' ? 'RADAR.BIN' : 'RADAR.UF2', { create: true });
  const stream = await file.createWritable();
  try {
    await stream.write(image);
    await stream.close();
  } catch {
    await stream.abort().catch(() => {});
    throw new Error('The drive may have restarted during transfer. Check the live scope. If needed, follow the manual copy steps.');
  }
  return 'File copied. Check the live scope after reboot to confirm installation.';
}

export async function install(device, board, file, progress) {
  progress('Checking firmware', 0);
  const response = await fetch('assets/' + board.id + '/' + file.name);
  if (!response.ok) throw new Error('Firmware unavailable. Reload and try again.');
  const image = new Uint8Array(await response.arrayBuffer());
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', image));
  const digest = Array.from(hash, b => b.toString(16).padStart(2, '0')).join('');
  if (image.length !== file.bytes || digest !== file.sha256) {
    throw new Error('Firmware integrity check failed. Nothing was written. Reload the page.');
  }
  if (board.method === 'esp') {
    const { flashEsp } = await import('./assets/esp.js');
    return flashEsp(device, board, image, progress);
  }
  if (board.method === 'avr') return flashAvr(device, board, image, progress);
  if (board.method === 'teensy') return flashTeensy(device, image, progress);
  return copyToBoard(device, board.method, image, progress);
}
