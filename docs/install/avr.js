// ArduinoCore-avr bootloaders/optiboot and bootloaders/stk500v2.
// Only program sequential, page-aligned application images. No chip erase,
// EEPROM, fuse, bootloader or arbitrary command interface.
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const checksum = bytes => bytes.reduce((a, b) => a ^ b, 0);

function verify(ok) {
  if (!ok) throw new Error('Unexpected bootloader response. Check your board, USB port and bootloader.');
}

function optiboot(exchange) {
  async function command(bytes, count = 0) {
    const reply = await exchange([...bytes, 0x20], count + 2);
    verify(reply[0] === 0x14 && reply.at(-1) === 0x10);
    return reply.slice(1, -1);
  }
  return {
    size: 128, limit: 32256, signature: [0x1e, 0x95, 0x0f],
    async identify() {
      await command([0x30]);
      return command([0x75], 3);
    },
    enter: () => command([0x50]),
    seek: word => command([0x55, word & 255, word >> 8]),
    write: page => command([0x64, 0, 128, 0x46, ...page]),
    read: () => command([0x74, 0, 128, 0x46], 128),
    leave: () => command([0x51]),
  };
}

function stk500v2(exchange) {
  let sequence = 0;
  async function command(body, count = 0) {
    sequence = (sequence + 1) & 255;
    const packet = [0x1b, sequence, body.length >> 8, body.length & 255, 0x0e, ...body];
    const reply = await exchange([...packet, checksum(packet)], count + 8);
    verify(reply[0] === 0x1b && reply[1] === sequence && reply[4] === 0x0e &&
      reply[2] * 256 + reply[3] === count + 2 && checksum(reply) === 0 &&
      reply[5] === body[0] && reply[6] === 0);
    return reply.slice(7, -1);
  }
  return {
    size: 256, limit: 253952, signature: [0x1e, 0x98, 0x01],
    async identify() {
      await command([0x01], 9);
      const bytes = [];
      for (let i = 0; i < 3; ++i) {
        const result = await command([0x1b, 4, 0x30, 0, i, 0], 2);
        verify(result[1] === 0);
        bytes.push(result[0]);
      }
      return bytes;
    },
    enter: () => command([0x10, 200, 100, 25, 32, 0, 0x53, 3, 0xac, 0x53, 0, 0]),
    seek: word => command([0x06, 0, word >> 16, (word >> 8) & 255, word & 255]),
    write: page => command([0x13, 1, 0, 0xc1, 10, 0x40, 0x4c, 0x20, 0, 0, ...page]),
    async read() {
      const result = await command([0x14, 1, 0, 0x20], 257);
      verify(result[256] === 0);
      return result.slice(0, 256);
    },
    leave: () => command([0x11, 1, 1]),
  };
}

export async function programAvr(id, image, exchange, progress) {
  const boot = id === 'uno' ? optiboot(exchange) : stk500v2(exchange);
  if (!['uno', 'mega2560', 'mega-seeed'].includes(id) || !image.length || image.length > boot.limit) {
    throw new Error('Invalid AVR firmware selection.');
  }
  const data = new Uint8Array(Math.ceil(image.length / boot.size) * boot.size).fill(255);
  data.set(image);
  const signature = await boot.identify();
  if (!boot.signature.every((byte, i) => signature[i] === byte)) {
    throw new Error('This Arduino has a different chip. No flash write started.');
  }
  await boot.enter();
  for (const checking of [false, true]) {
    for (let pos = 0; pos < data.length; pos += boot.size) {
      await boot.seek(pos / 2);
      const page = data.subarray(pos, pos + boot.size);
      if (checking) {
        const actual = await boot.read();
        if (!page.every((b, i) => actual[i] === b)) {
          throw new Error('Verification failed at page ' + pos / boot.size + '. Reconnect and flash again.');
        }
      } else {
        await boot.write(page);
      }
      progress(checking ? 'Verifying flash' : 'Writing firmware',
        (checking ? 50 : 0) + 50 * (pos + boot.size) / data.length);
    }
  }
  await boot.leave();
  return 'Flash verified. Wait for the board to restart.';
}

export async function flashAvr(port, board, image, progress) {
  progress('Connecting to Arduino', 0);
  await port.open({ baudRate: 115200 });
  let reader, writer;
  try {
    await port.setSignals({ dataTerminalReady: false, requestToSend: false });
    await wait(100);
    await port.setSignals({ dataTerminalReady: true, requestToSend: true });
    await wait(200);
    reader = port.readable.getReader();
    writer = port.writable.getWriter();
    async function transact(bytes, length) {
      await writer.write(Uint8Array.from(bytes));
      const buffer = new Uint8Array(length);
      let pos = 0;
      while (pos < length) {
        const { done, value } = await reader.read();
        verify(!done && value.length <= length - pos);
        buffer.set(value, pos);
        pos += value.length;
      }
      return buffer;
    }
    async function exchange(bytes, length) {
      let timer;
      const timeout = new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('Arduino timed out. Reconnect USB and try again.')), 2000);
      });
      try { return await Promise.race([transact(bytes, length), timeout]); }
      finally { clearTimeout(timer); }
    }
    return await programAvr(board.id, image, exchange, progress);
  } finally {
    await reader?.cancel().catch(() => {});
    reader?.releaseLock();
    writer?.releaseLock();
    await port.close();
  }
}
