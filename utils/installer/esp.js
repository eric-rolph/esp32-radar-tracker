import { ESPLoader, Transport } from '@espressif/esptool-js';

export async function flashEsp(port, board, image, progress) {
  const transport = new Transport(port);
  const loader = new ESPLoader({
    transport, baudrate: 115200, romBaudrate: 115200,
    terminal: { clean() {}, write() {}, writeLine() {} },
  });
  try {
    progress('Connecting to the ESP bootloader', 0);
    await loader.main();
    await checkTarget(loader, board);
    await loader.writeFlash({
      fileArray: [{ address: 0, data: image }],
      flashMode: 'keep', flashSize: 'keep', flashFreq: 'keep',
      eraseAll: false, compress: true,
      reportProgress: (_, written, size) => {
        progress(written === size ? 'Verifying flash' : 'Writing firmware', written / size * 96);
      },
    });
    // A native USB port can disappear before the hard reset completes.
    try { await loader.after('hard_reset'); } catch { return 'Verified. Press RESET to start the board.'; }
    return 'Flash verified. Wait for the board to restart.';
  } finally {
    await transport.disconnect();
  }
}

export async function checkTarget(loader, board) {
  const chip = loader.chip;
  if (chip.CHIP_NAME !== board.chip) {
    throw new Error('Detected ' + chip.CHIP_NAME + '. Select the matching board.');
  }
  // The original ESP32 has no GET_SECURITY_INFO command. Use its documented
  // FLASH_CRYPT_CNT and ABS_DONE_0/1 fields (esptool targets/esp32.py).
  let protectedDevice = loader.secureDownloadMode;
  if (board.chip === 'ESP32') {
    protectedDevice ||= (await chip.readEfuse(loader, 0)) & (0x7f << 20);
    protectedDevice ||= (await chip.readEfuse(loader, 6)) & 0x30;
  } else {
    const info = await loader.getSecurityInfo();
    protectedDevice ||= info.parsedFlags.SECURE_BOOT_EN || info.flashCryptCnt !== 0;
  }
  if (protectedDevice) throw new Error('Protected ESP devices are unsupported. No flash write started.');
  const size = await loader.detectFlashSize();
  if (size !== board.flash) {
    throw new Error('Expected ' + board.flash + ' flash. Detected ' + (size || 'unknown capacity') + '.');
  }
}
