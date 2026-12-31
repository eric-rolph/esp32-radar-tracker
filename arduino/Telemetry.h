#pragma once
#include "RadarCore.h"

namespace radar_tracker {
inline const char *sourceName(Source kind) {
  switch (kind) {
    case Source::Tracking: return "LD2450";
    case Source::Presence: return "LD2410";
    case Source::LowPower: return "LD2410S";
    case Source::Text: return "LD1125H";
    case Source::Seeed: return "MR24HPC1";
    case Source::Digital: return "GPIO";
    default: return "DEMO";
  }
}

inline const char *stateName(const Decoder &sensor) {
  if (!sensor.fresh) return "unknown";
  switch (sensor.reading.state) {
    case State::Moving: return "moving";
    case State::Still: return "still";
    case State::Both: return "both";
    case State::Present: return "present";
    default: return "clear";
  }
}

// Print incrementally, without a String heap allocation or printf dependency.
template <class Output>
void telemetry(Output &out, const Decoder &sensor, const Proximity &zone) {
  const Reading &r = sensor.reading;
  out.print(F("{\"sensor\":\""));
  out.print(sourceName(sensor.source));
  out.print(F("\",\"state\":\""));
  out.print(stateName(sensor));
  out.print(F("\",\"range_cm\":"));
  if (r.cm) out.print(r.cm);
  else out.print(F("null"));
  out.print(F(",\"zone\":"));
  out.print(zone.active ? F("true") : F("false"));
  out.print(F(",\"entries\":"));
  out.print(zone.entries);
  out.print(F(",\"frames\":"));
  out.print(sensor.frames);
  out.print(F(",\"rejected\":"));
  out.print(sensor.rejected);
  if (sensor.source == Source::Tracking || sensor.source == Source::Demo) {
    out.print(F(",\"ld2450\":["));
    bool first = true;
    for (const auto &t : r.targets) {
      if (!t.valid) continue;
      if (!first) out.print(',');
      first = false;
      out.print('[');
      out.print(t.x_mm);
      out.print(',');
      out.print(t.y_mm);
      out.print(',');
      out.print(t.speed_cm_s);
      out.print(',');
      out.print(t.distance_m, 2);
      out.print(']');
    }
    out.print(']');
  }
  out.println('}');
}
}  // namespace radar_tracker
