const assert = require('node:assert/strict');
const {parseReport, lineReader} = require('../docs/telemetry.js');

const legacy = parseReport('boot {"ld2450":[["-3",4,2,0.005],[null,1,2],[0," ",1]]}');
assert.deepEqual(legacy.targets, [{x_mm:-3, y_mm:4, speed_cm_s:2}]);
assert.equal(legacy.sensor, 'LD2450');
assert.equal(legacy.state, 'present');
assert.equal(parseReport('{"ld2450":[]}').state, 'clear');
for (const input of ['{}', 'not json', 'null', '{"sensor":"GPIO","ld2450":[]}',
  '{"sensor":"LD2410","state":"bad"}', '{"sensor":"<b>","state":"still"}']) {
  assert.equal(parseReport(input), null);
}
const seen = [];
const read = lineReader(report => seen.push(report));
read('x'.repeat(2048) + '{"ld2450":[]}\n{"sensor":"LD24');
read('10S","state":"present","entries":2,"range_cm":328}\r\n');
read('{"sensor":"LD1125H","state":"unknown","range_cm":42,"zone":true}\n' +
     '{"sensor":"GPIO","state":"present","range_cm":20}\n' +
     '{"sensor":"MR24HPC1","state":"moving"}\n');
assert.equal(seen.length, 4);
assert.equal(seen[0].range, 328);
assert.equal(seen[0].entries, 2);
assert.equal(seen[1].range, null);
assert.equal(seen[1].zone, false);
assert.equal(seen[2].range, null);
for (const report of seen) {
  assert.deepEqual(report.targets, []);
  assert.equal(report.tracking, false);
}
console.log('Scope telemetry tests passed');
