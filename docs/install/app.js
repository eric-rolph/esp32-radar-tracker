import { chooseDevice, connection, install, supported } from './device.js';

const $ = id => document.getElementById(id);
const dialog = document.querySelector('dialog');
const release = 'https://github.com/eric-rolph/esp32-radar-tracker/releases/download/';
const fields = ['board', 'sensor', 'display'];
const connect = {
  esp: 'Close the live scope and serial monitors. Connect USB and select the board port. If it fails, hold BOOT, tap RESET, release BOOT and retry.',
  avr: 'Connect USB and close serial monitors. Choose the Arduino port. The installer resets the board and checks its chip signature.',
  pico: 'Hold BOOTSEL while connecting USB, then release it. Choose the RPI-RP2 drive itself. Check that you have an original RP2040 Pico.',
  m0: 'Double-tap RESET. Choose the Feather boot drive containing INFO_UF2.TXT. If it does not appear, use the BOSSA option in the PDF.',
  nrf: 'Double-tap RESET. Choose the Feather boot drive. The installer checks INFO_UF2.TXT for the board and S140 6.1.1 before copying.',
  stm: 'Connect the ST-LINK USB port. Choose the board drive if it supports drag-and-drop programming. Otherwise use STM32CubeProgrammer.',
  teensy: 'Close Teensy Loader. Connect an unlocked Teensy 4.1, briefly press Program, then select the HalfKay USB device.',
};
const fallback = {
  esp: 'Use esptool 5 to write the merged BIN at 0x0. Follow the PDF for the chip and port command. Skip devices with flash encryption or secure boot.',
  avr: 'Use Arduino CLI to upload the HEX file. The installation sheet includes the board type, port lookup and verification command.',
  pico: 'Copy the UF2 file to RPI-RP2. The drive disappears when the board restarts.',
  m0: 'Copy the UF2 to the boot drive or use BOSSA 1.9.x with the BIN at offset 0x2000. Use one method only.',
  nrf: 'Confirm S140 6.1.1 in INFO_UF2.TXT before copying the UF2 to the boot drive. Stop if the version differs or is unknown.',
  stm: 'Use STM32CubeProgrammer with ST-LINK and SWD. Write the BIN at 0x08000000 and enable verification.',
  teensy: 'Open the HEX in PJRC Teensy Loader. Enable Auto and briefly press Program on the unlocked Teensy 4.1.',
};

function element(tag, text) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
}

function moduleDiagram({part, bus, rows}) {
  const group = element('div');
  group.className = 'module';
  const title = element('h3', part);
  title.append(element('small', bus));
  const table = element('table');
  table.setAttribute('aria-label', part + ' wiring');
  const heading = table.createTHead().insertRow();
  heading.append(element('th', part === 'USB demo' ? 'Host' : 'Board / supply'),
    element('th'), element('th', part === 'USB demo' ? 'Board' : 'Module'));
  const body = table.createTBody();
  for (const [from, to, direction, label] of rows) {
    const row = body.insertRow();
    row.insertCell().textContent = from;
    const line = element('div');
    line.className = 'wire ' + direction;
    const flow = { in: 'to board', out: 'to module', power: 'supply to module',
      ground: 'shared', both: 'bidirectional' };
    row.insertCell().append(line);
    line.append(element('span', label));
    line.setAttribute('role', 'img');
    line.setAttribute('aria-label', label + ', ' + flow[direction]);
    row.insertCell().textContent = to;
  }
  group.append(title, table);
  return group;
}

function render(board, build, version) {
  const path = 'assets/' + board.id + '/';
  const method = connection(board.method);
  const drive = method === 'USB drive';
  const available = supported(board.method);
  for (const field of fields) $(field).value = board[field];
  $('selected').textContent = board.board + (board.flash ? ' · ' + board.flash + ' flash' : '');
  $('diagram').replaceChildren(...board.connections.map(moduleDiagram));
  const caution = board.id === 'demo' ? '' :
    'Disconnect power before wiring. Use regulated supplies, share ground and keep separate positive rails apart. ';
  $('safety').textContent = caution + board.warning;
  $('sheet').href = path + 'Install.pdf';
  $('svg').href = path + 'Wiring.svg';
  $('svg').download = board.id + '-wiring.svg';
  $('zip').href = release + version + '/' + build.archive;
  $('method').textContent = method;
  $('note').textContent = board.note;
  $('connect').textContent = connect[board.method];
  $('unsupported').hidden = available;
  $('review').textContent = drive ? 'Copy to USB drive' : 'Flash firmware';
  $('review').disabled = !available;
  $('manual').open = !available;
  $('fallback').textContent = fallback[board.method];
  $('downloads').replaceChildren(...build.firmware.map(file => {
    const a = element('a', file.name + ' ↓');
    a.download = file.name;
    a.href = path + file.name;
    return a;
  }));
  $('test').textContent = board.check;
  $('summary').textContent = [$('selected').textContent, board.sensor, board.display, version].join('\n');
  $('reminder').textContent = board.method === 'esp'
    ? 'Use only a standard board without secure boot or flash encryption.' : connect[board.method];
  $('start').textContent = drive ? 'Select drive and copy' :
    board.method === 'teensy' ? 'Select Teensy and flash' : 'Select port and flash';
  $('result').hidden = true;
  $('share').textContent = 'Copy setup link';
  history.replaceState(null, '', '?preset=' + board.id);
}

function progress(text, percent, error = false) {
  $('result').hidden = false;
  $('result').classList.toggle('error', error);
  const bar = document.querySelector('progress');
  bar.hidden = error || percent === null;
  bar.value = percent || 0;
  $('status').textContent = text + (percent > 0 && percent < 100 ? ' · ' + Math.round(percent) + '%' : '');
}

function warnOnLeave(event) {
  event.preventDefault();
  event.returnValue = true;
}

async function run(board, build) {
  dialog.close();
  $('selectors').disabled = $('review').disabled = true;
  window.addEventListener('beforeunload', warnOnLeave);
  try {
    progress('Waiting for device selection…', null);
    const device = await chooseDevice(board.method);
    if (!device) return progress('Selection cancelled.', null);
    const file = build.binary || build.firmware.find(f => f.name.endsWith('.uf2')) || build.firmware[0];
    progress(await install(device, board, file, progress), 100);
  } catch (e) {
    if (['AbortError', 'NotFoundError'].includes(e.name)) {
      progress('Selection cancelled or device disconnected. Check the board before retrying.', null);
    } else {
      progress((e.message || 'Installation interrupted.') + ' See the manual steps below.', null, true);
      $('manual').open = true;
    }
  } finally {
    window.removeEventListener('beforeunload', warnOnLeave);
    $('selectors').disabled = $('review').disabled = false;
  }
}

async function init() {
  const [boards, manifest] = await Promise.all(['boards.json', 'assets/manifest.json'].map(async path => {
    const response = await fetch(path);
    if (!response.ok) throw new Error(path);
    return response.json();
  }));
  const builds = new Map(manifest.configurations.map(b => [b.preset, b]));
  if (manifest.version !== 'v3.0.0' || boards.some(b => !builds.has(b.id))) throw new Error('Release mismatch');
  const id = new URLSearchParams(location.search).get('preset');
  let current = boards.find(b => b.id === id) || boards[0];
  function refresh() {
    render(current, builds.get(current.id), manifest.version);
  }
  for (const field of fields) {
    const select = $(field);
    const values = new Set(boards.map(b => b[field]));
    for (const value of values) select.add(new Option(value, value));
    select.onchange = () => {
      const matches = boards.filter(b => b[field] === select.value);
      // Preserve the physical board first, then keep the sensor or display.
      current = fields.reduce((pool, key) => {
        const same = pool.filter(b => b[key] === current[key]);
        return same.length ? same : pool;
      }, matches)[0];
      refresh();
    };
  }
  $('share').onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      $('share').textContent = 'Link copied';
    } catch { $('share').textContent = 'Copy URL from address bar'; }
  };
  $('review').onclick = () => { dialog.showModal(); $('cancel').focus(); };
  $('cancel').onclick = () => dialog.close();
  $('start').onclick = () => run(current, builds.get(current.id));
  refresh();
  $('installer').hidden = false;
  $('loading').hidden = true;
}

init().catch(() => {
  $('loading').textContent = 'Could not load the installer. Refresh or use the release link above for the ZIP and wiring guide.';
});
