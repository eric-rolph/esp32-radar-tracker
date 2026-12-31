// Wire formats accepted by the scope. Only UART tracking reports have bearings.
function parseReport(line) {
  let j;
  try { j = JSON.parse(line.slice(line.indexOf('{'))); } catch { return null; }
  if (!j || typeof j !== 'object') return null;
  const tracking = Array.isArray(j.ld2450);
  const sensor = j.sensor ?? (tracking ? 'LD2450' : null);
  if (!['LD2450', 'DEMO', 'GPIO', 'MR24HPC1', 'LD1125H', 'LD2410', 'LD2410S'].includes(sensor)) return null;
  if (tracking !== (sensor === 'LD2450' || sensor === 'DEMO')) return null;
  const targets = [];
  if (tracking) {
    for (const row of j.ld2450) {
      if (!Array.isArray(row) || row.length < 3) continue;
      const coords = row.slice(0, 3).map(v =>
        typeof v === 'string' && v.trim() ? Number(v) : v);
      if (!coords.every(n => Number.isFinite(n) && Math.abs(n) <= 32767)) continue;
      const [x_mm, y_mm, speed_cm_s] = coords;
      targets.push({x_mm, y_mm, speed_cm_s});
      if (targets.length === 3) break;
    }
  }
  const state = j.state ?? (tracking ? (targets.length ? 'present' : 'clear') : null);
  if (!['unknown', 'clear', 'present', 'moving', 'still', 'both'].includes(state)) return null;
  const counter = n => Number.isSafeInteger(n) && n >= 0 ? n : null;
  const active = !['unknown', 'clear'].includes(state);
  const range = active && !['GPIO', 'MR24HPC1'].includes(sensor) && j.range_cm > 0 ? counter(j.range_cm) : null;
  return {sensor, state, tracking, targets: active ? targets : [], range,
    zone: typeof j.zone === 'boolean' ? active && j.zone : null,
    entries: counter(j.entries), frames: counter(j.frames), rejected: counter(j.rejected)};
}

// Bound the pending buffer even on a binary port with no line breaks.
function lineReader(accept) {
  let partial = '';
  let skipping = false;
  return chunk => {
    for (const c of chunk) {
      if (c === '\n') {
        const report = !skipping && parseReport(partial);
        if (report) accept(report);
        partial = '';
        skipping = false;
      } else if (partial.length >= 1024) {
        skipping = true;
      } else if (!skipping) {
        partial += c;
      }
    }
  };
}

if (typeof module !== 'undefined') module.exports = {parseReport, lineReader};
