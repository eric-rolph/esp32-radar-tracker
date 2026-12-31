#pragma once

// Hardware-independent, stream parsers. Time is always unsigned milliseconds.
#include <stdint.h>
#include <math.h>
#include <string.h>

struct Target {
  bool valid;
  int16_t x_mm, y_mm;
  float distance_m, angle_deg;
  int16_t speed_cm_s;
  uint16_t resolution;
};

namespace radar_tracker {
enum class Source { Tracking, Presence, LowPower, Text, Seeed, Digital, Demo };
// MR24HPC1 normally sends changes only. Poll motion for a current snapshot.
constexpr uint8_t motionQuery[] = {0x53, 0x59, 0x80, 0x82, 0, 1, 0x0f, 0xbe, 0x54, 0x43};
enum class State { Clear, Moving, Still, Both, Present };

struct Reading {
  Target targets[3];
  State state;
  uint16_t cm;  // zero means distance unavailable
  uint8_t count;

  void add(uint8_t slot, int16_t x, int16_t y, int16_t speed, uint16_t resolution) {
    if (!x && !y) return;
    float fx = x, fy = y;
    float mm = sqrtf(fx * fx + fy * fy);
    targets[slot] = {true, x, y, mm / 1000, atan2f(fx, fy) * 57.29578f, speed, resolution};
    uint16_t range = uint16_t(mm / 10 + 0.5f);
    if (!count || range < cm) cm = range;
    ++count;
    state = State::Present;
  }
};

// Sliding window keeps partial headers, including ones inside a rejected frame.
class Decoder {
 public:
  explicit Decoder(Source kind) : source(kind) {}
  const Source source;
  Reading reading = {};
  uint32_t frames = 0, rejected = 0;
  bool fresh = false;

  void publish(const Reading &next, uint32_t now) {
    reading = next;
    fresh = true;
    last = now;
    ++frames;
  }

  void expire(uint32_t now, uint32_t timeout) {
    if (fresh && uint32_t(now - last) > timeout) {
      reading = {};
      fresh = false;
    }
    if ((used || overflow) && uint32_t(now - lastByte) > timeout) reset();
  }

  void feed(uint8_t b, uint32_t now) {
    lastByte = now;
    if (source == Source::Text) {
      textByte(b, now);
      return;
    }
    if (source == Source::Demo || source == Source::Digital) return;
    data[used++] = b;
    while (used) {
      int size = frameSize();
      if (size > used) return;
      if (size > 0 && decode(size, now)) {
        drop(size);
      } else {
        if (size != 0) ++rejected;
        drop(1);
      }
    }
  }

 private:
  uint8_t data[80], used = 0;
  bool overflow = false;
  uint32_t last = 0, lastByte = 0;

  void reset() { used = 0; overflow = false; }
  void drop(uint8_t n) {
    used -= n;
    memmove(data, data + n, used);
  }

  static uint16_t wordAt(const uint8_t *p) {
    return uint16_t(p[0]) | (uint16_t(p[1]) << 8);
  }
  static int16_t signedAt(const uint8_t *p) {
    uint16_t raw = wordAt(p);
    return (raw & 0x8000u) ? int16_t(raw & 0x7fff) : -int16_t(raw);
  }

  // 0 = noise, -1 = malformed length, positive = bytes needed (never > 80).
  int frameSize() const {
    if (source == Source::Seeed) {
      if (data[0] != 0x53 || (used >= 2 && data[1] != 0x59)) return 0;
      if (used < 6) return 6;
      if (data[4] || data[5] > sizeof(data) - 9) return -1;
      return 9 + data[5];
    }
    if (source == Source::LowPower && data[0] == 0x6e) return 5;
    const bool xy = source == Source::Tracking;
    const char *header = xy ? "\xaa\xff\x03\x00" : "\xf4\xf3\xf2\xf1";
    if (memcmp(data, header, used < 4 ? used : 4)) return 0;
    if (xy) return 30;
    if (used < 6) return 6;
    uint16_t n = wordAt(data + 4);
    if (source == Source::LowPower) return n == 70 ? 80 : -1;
    return (n == 13 || n == 35 || n == 33) ? int(n + 10) : -1;
  }

  bool decode(int size, uint32_t now) {
    Reading next = {};
    if (source == Source::Seeed) {
      uint8_t sum = 0;
      for (int i = 0; i < size - 3; ++i) sum += data[i];
      if (data[size - 3] != sum || data[size - 2] != 0x54 || data[size - 1] != 0x43)
        return false;
      // Ignore unrelated, correctly framed heartbeat and parameter reports.
      uint8_t cmd = data[3] & 0x7f;
      if (data[2] != 0x80 || (cmd != 1 && cmd != 2)) return true;
      if (size != 10 || data[6] > cmd) return false;
      if (data[6]) {
        next.state = cmd == 1 ? State::Present :
                     (data[6] == 1 ? State::Still : State::Moving);
      }
    } else if (source == Source::Tracking) {
      if (data[28] != 0x55 || data[29] != 0xcc) return false;
      for (int i = 0; i < 3; ++i) {
        const uint8_t *p = data + 4 + 8 * i;
        next.add(i, signedAt(p), signedAt(p + 2), signedAt(p + 4), wordAt(p + 6));
      }
    } else {
      if (size != 5 && memcmp(data + size - 4, "\xf8\xf7\xf6\xf5", 4)) return false;
      if (source == Source::LowPower) {
        if (size == 5 ? data[4] != 0x62 : data[6] != 1) return false;
        const uint8_t *p = data + (size == 5 ? 1 : 7);
        if (p[0] > 3) return false;
        if (p[0] >= 2) {
          next.state = State::Present;
          next.cm = wordAt(p + 1);
        }
      } else {
        if (data[6] != (size == 23 ? 2 : 1) || data[7] != 0xaa ||
            data[8] > 3 || data[size - 6] != 0x55 || data[size - 5] != 0) return false;
        next.state = static_cast<State>(data[8]);
        if (data[8]) {
          next.cm = wordAt(data + 15);
          if (!next.cm) {
            uint16_t moving = (data[8] & 1) ? wordAt(data + 9) : 0;
            uint16_t still = (data[8] & 2) ? wordAt(data + 12) : 0;
            next.cm = still && (!moving || still < moving) ? still : moving;
          }
        }
      }
    }
    publish(next, now);
    return true;
  }

  void textByte(uint8_t b, uint32_t now) {
    if (b == '\r' || b == '\n') {
      if (used && !overflow && !parseLine(now)) ++rejected;
      reset();
    } else if (used < sizeof data) {
      data[used++] = b;
    } else if (!overflow) {
      overflow = true;
      ++rejected;
    }
  }

  // LD1125H reports metres as ASCII. Reject partial numbers and debug output.
  bool parseLine(uint32_t now) {
    if (used < 9) return false;
    Reading next = {};
    if (!memcmp(data, "mov,", 4)) next.state = State::Moving;
    else if (!memcmp(data, "occ,", 4)) next.state = State::Still;
    else return false;
    int i = 4;
    while (i < used && data[i] == ' ') ++i;
    if (i + 4 >= used || memcmp(data + i, "dis=", 4)) return false;
    i += 4;
    uint32_t cm = 0;
    int digits = 0, decimals = -1;
    for (; i < used; ++i) {
      if (data[i] == '.' && decimals < 0 && digits) {
        decimals = 0;
        continue;
      }
      if (data[i] < '0' || data[i] > '9') return false;
      if (decimals < 2) cm = cm * 10 + data[i] - '0';
      if (cm > 65535) return false;
      if (decimals >= 0) ++decimals;
      ++digits;
    }
    if (!digits || decimals == 0) return false;
    if (decimals < 0) cm *= 100;
    if (decimals == 1) cm *= 10;
    if (!cm || cm > 65535) return false;
    next.cm = uint16_t(cm);
    publish(next, now);
    return true;
  }
};

class Proximity {
 public:
  bool active = false;
  uint32_t entries = 0;

  // An output-only module has no distance. Any asserted output counts.
  void update(const Decoder &sensor, uint16_t limit, uint16_t hysteresis) {
    const Reading &r = sensor.reading;
    bool inside = sensor.fresh && r.state != State::Clear &&
        (sensor.source == Source::Digital || sensor.source == Source::Seeed ||
         (r.cm && r.cm <= uint32_t(limit) + (active ? hysteresis : 0)));
    if (inside && !active) ++entries;
    active = inside;
  }
};
}  // namespace radar_tracker
