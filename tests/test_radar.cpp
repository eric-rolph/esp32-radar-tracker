#include <cassert>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <vector>
#define F(x) x
#include "Telemetry.h"

using namespace radar_tracker;
using Bytes = std::vector<uint8_t>;

static void feed(Decoder &d, const Bytes &bytes, uint32_t now = 100) {
  for (auto b : bytes) d.feed(b, now);
}

static void line(Decoder &d, const std::string &text) {
  for (auto c : text) d.feed(c, 100);
}

struct Output {
  std::ostringstream s;
  template <typename T> void print(T value) { s << value; }
  void print(float value, int precision) { s << std::fixed << std::setprecision(precision) << value; }
  void println(char value) { s << value << '\n'; }
};

// Replay the same noisy byte streams as the companion Python parser.
static int replay() {
  std::string name;
  while (std::cin >> name) {
    Source kind = name == "LD2410" ? Source::Presence :
                  name == "LD2410S" ? Source::LowPower :
                  name == "LD1125H" ? Source::Text : Source::Seeed;
    Decoder sensor(kind);
    assert(name == sourceName(kind));
    int value;
    while (std::cin >> value && value >= 0) sensor.feed(uint8_t(value), 1);
    std::cout << sensor.frames << ' ' << sensor.rejected << ' '
              << stateName(sensor) << ' ' << sensor.reading.cm << '\n';
  }
  return 0;
}

int main(int argc, char **argv) {
  if (argc == 2 && std::string(argv[1]) == "--replay") return replay();
  Decoder presence(Source::Presence);
  Bytes report = {0xf4,0xf3,0xf2,0xf1,13,0,2,0xaa,3,150,0,84,71,0,50,0,0,
                  0x55,0,0xf8,0xf7,0xf6,0xf5};
  feed(presence, {0xf4,0xf3,0xf2,0xf1,0xff,0xff}); // impossible length
  assert(presence.rejected == 1 && !presence.fresh);
  auto bad = report;
  bad[7] = 4;
  feed(presence, bad);
  assert(!presence.fresh);
  feed(presence, {0xf4,0xf3,0xf2,0xf1,13,0,2,0xaa}); // truncated, next header is inside it
  feed(presence, report);
  assert(presence.frames == 1 && presence.reading.state == State::Both);
  assert(presence.reading.cm == 71 && !presence.reading.count);
  report[15] = 120;
  report[16] = 1;
  report[8] = 1;
  feed(presence, report);
  assert(presence.reading.cm == 376 && presence.reading.state == State::Moving);
  report[8] = 0;
  feed(presence, report);
  assert(!presence.reading.cm && presence.reading.state == State::Clear);
  report[4] = 35;
  report[6] = 1;
  report[8] = 2;
  report.insert(report.begin() + 17, 22, 0);
  feed(presence, report);
  assert(presence.reading.state == State::Still && presence.reading.cm == 376);
  report.back() = 0;
  feed(presence, report, 500);
  presence.expire(601, 500);
  assert(!presence.fresh && !presence.reading.cm);

  Decoder low(Source::LowPower);
  feed(low, {0x6e,4,0,0,0x62,0x6e,3,0,0,0x61});
  assert(!low.fresh && low.rejected == 2);
  feed(low, {0x6e,2,35,1,0x62}, 0xfffffff0);
  assert(low.reading.cm == 291 && low.reading.state == State::Present);
  low.expire(30, 50);
  assert(low.fresh);
  low.expire(36, 50);
  assert(!low.fresh);
  feed(low, {0x6e,1,42,0,0x62});
  assert(low.fresh && !low.reading.cm && low.reading.state == State::Clear);
  Bytes full = {0xf4,0xf3,0xf2,0xf1,70,0,1,3,123,0};
  full.resize(76, 0);
  full.insert(full.end(), {0xf8,0xf7,0xf6,0xf5});
  feed(low, full);
  assert(low.reading.cm == 123);
  feed(low, {0x6e,3});
  low.expire(700, 500);
  feed(low, {12,0,0x62}, 701);
  assert(!low.fresh);

  Decoder text(Source::Text);
  line(text, "mov, dis=1.20\r\n");
  assert(text.reading.cm == 120 && text.reading.state == State::Moving);
  Proximity zone;
  zone.update(text, 120, 20);
  assert(zone.active && zone.entries == 1);
  line(text, "occ,dis=1.4\n");
  assert(text.reading.state == State::Still && text.reading.cm == 140);
  zone.update(text, 120, 20);
  assert(zone.active && zone.entries == 1);
  line(text, "mov,dis=1.41\n");
  zone.update(text, 120, 20);
  assert(!zone.active);
  line(text, "occ,dis=bad\nmov,dis=12.\nmov,dis=-1\nmov,dis=1.2.3\nmov,dis=999999\n");
  line(text, std::string(200, 'x') + "mov,dis=1\n");
  assert(text.rejected == 6 && text.reading.cm == 141);
  line(text, "occ,dis=1\n");
  zone.update(text, 120, 20);
  assert(zone.entries == 2 && zone.active && text.reading.cm == 100);
  text.expire(4000, 3000);
  zone.update(text, 120, 20);
  assert(!zone.active);
  Output out;
  telemetry(out, text, zone);
  assert(out.s.str() == "{\"sensor\":\"LD1125H\",\"state\":\"unknown\",\"range_cm\":null,"
                        "\"zone\":false,\"entries\":2,\"frames\":4,\"rejected\":6}\n");

  Decoder seeed(Source::Seeed);
  uint8_t checksum = 0;
  for (int i = 0; i < 7; ++i) checksum += motionQuery[i];
  assert(checksum == motionQuery[7]);
  feed(seeed, {0x53,0x59,0x80,2,0,1,2,0x31,0x54,0x43});
  assert(seeed.fresh && seeed.reading.state == State::Moving);
  feed(seeed, {0x53,0x59,0x80,2,0,1,1,0x31,0x54,0x43}); // bad sum
  assert(seeed.rejected == 1 && seeed.frames == 1);
  feed(seeed, {0x53,0x59,0x80,0x82,0,1,1,0xb0,0x54,0x43});
  assert(seeed.reading.state == State::Still);
  feed(seeed, {0x53,0x59,0x80,1,0,1,0,0x2e,0x54,0x43});
  assert(seeed.reading.state == State::Clear);

  Decoder pin(Source::Digital);
  Reading high = {};
  high.state = State::Present;
  pin.publish(high, 0);
  zone.update(pin, 120, 20);
  assert(zone.active && !pin.reading.cm);
  pin.publish({}, 1);
  zone.update(pin, 120, 20);
  assert(!zone.active);

  Decoder tracking(Source::Tracking);
  Reading xy = {};
  xy.add(0, 0, 2300, -30, 0);
  xy.add(2, -300, 400, 10, 0);
  tracking.publish(xy, 5);
  assert(tracking.reading.cm == 50 && tracking.reading.count == 2);
  Output legacy;
  telemetry(legacy, tracking, zone);
  assert(legacy.s.str().find("\"ld2450\":[[0,2300,-30,2.30],[-300,400,10,0.50]]") != std::string::npos);
  std::cout << "Radar decoder, zone and telemetry tests passed\n";
}
