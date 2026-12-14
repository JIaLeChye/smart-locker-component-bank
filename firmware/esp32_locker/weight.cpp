#include "weight.h"
#include "config.h"
#include <HX711.h>
#include <Preferences.h>

namespace locker::weight {
namespace {
HX711 sensor;
Preferences store;
struct Inventory { uint8_t count; float grams[MAX_WEIGHT_ITEMS]; } items{};
float baseline = NAN, cycleBaseline = NAN, anchor = NAN;
uint32_t stableSince, closedAt, lastSample;
bool settling, alarm;
// Runtime switch driven by the server; ENABLE_WEIGHT_CHECK is only the boot default.
bool enabled = ENABLE_WEIGHT_CHECK;
// NVS-backed calibration: raw counts at zero load, and counts per gram.
float zeroCounts = 0, factor = CAL_FACTOR;
Purpose cyclePurpose;

void save() {
  if (store.putBytes("items", &items, sizeof(items)) != sizeof(items)) alarm = true;
}
void verify(float delta) {
  if (!isfinite(delta)) { alarm = true; return; }
  if (cyclePurpose == Purpose::None) {
    if (delta <= -WEIGHT_MIN_CHANGE_GRAMS) alarm = true;
  } else if (cyclePurpose == Purpose::Load) {
    if (delta < WEIGHT_MIN_CHANGE_GRAMS || items.count == MAX_WEIGHT_ITEMS) alarm = true;
    else { items.grams[items.count++] = delta; save(); }
  } else {
    // The API grants collection/clearance of the entire assigned order.
    float expected = 0;
    for (uint8_t i = 0; i < items.count; ++i) expected += items.grams[i];
    if (!items.count || delta > -WEIGHT_MIN_CHANGE_GRAMS || fabsf(delta + expected) > WEIGHT_TOLERANCE_GRAMS) alarm = true;
    else { items = {}; save(); }
  }
}
}
void start() {
  if (!enabled) return;
  // HX711 0.6.4's default reset waits for a conversion. Reset the chip
  // without reading it; tick() only samples after DOUT signals ready.
  sensor.begin(HX711_DAT_PIN, HX711_CLK_PIN, false, false);
  sensor.power_down();
  sensor.power_up();
  if (!store.begin("bench-weight", false)) { alarm = true; return; }
  zeroCounts = store.getFloat("zero", 0);
  factor = store.getFloat("cal", CAL_FACTOR);
  if (!(factor > 0)) factor = CAL_FACTOR;
  if (store.isKey("items") && (store.getBytes("items", &items, sizeof(items)) != sizeof(items) || items.count > MAX_WEIGHT_ITEMS)) {
    items = {}; alarm = true;
  }
}
void open(Purpose purpose) {
  if (!enabled) return;
  if (settling) alarm = true;
  cyclePurpose = purpose; cycleBaseline = baseline; settling = false; anchor = NAN;
}
void close() {
  if (!enabled) return;
  settling = true; closedAt = millis(); anchor = NAN;
}
void tick(bool locked) {
  if (!enabled) return;
  uint32_t now = millis();
  if (settling && now - closedAt >= WEIGHT_TIMEOUT_MS) { alarm = true; settling = false; }
  if (!sensor.is_ready()) return;
  float grams = (sensor.read() - zeroCounts) / factor; // Only differences matter; no boot tare of a loaded locker.
  if (!locked || (settling && now - closedAt < WEIGHT_SETTLE_MS)) return;
  if (now - lastSample > WEIGHT_STABLE_MS) anchor = NAN;
  lastSample = now;
  if (!isfinite(anchor) || fabsf(grams - anchor) > WEIGHT_STABLE_GRAMS) {
    anchor = grams; stableSince = now; return;
  }
  if (now - stableSince < WEIGHT_STABLE_MS) return;
  if (settling) { verify(grams - cycleBaseline); settling = false; }
  else if (isfinite(baseline) && baseline - grams >= WEIGHT_MIN_CHANGE_GRAMS) alarm = true;
  baseline = grams;
}
// Called from the status reply: the portal owns this switch per bay.
void setEnabled(bool on) {
  if (on == enabled) return;
  enabled = on;
  settling = false;
  alarm = false;
  baseline = anchor = NAN;
  Serial.printf("weight check %s\n", on ? "enabled" : "disabled");
}

// Portal-driven calibration. Both calls persist into the same NVS namespace.
bool tare() {
  store.begin("bench-weight", false);
  if (!sensor.is_ready()) return false;
  zeroCounts = sensor.read_average(10);
  store.putFloat("zero", zeroCounts);
  baseline = anchor = NAN;
  settling = false;
  alarm = false;
  return true;
}

bool calibrate(float grams, float& out) {
  if (!(grams > 0)) return false;
  store.begin("bench-weight", false);
  if (!sensor.is_ready()) return false;
  float raw = sensor.read_average(10);
  if (fabsf(raw - zeroCounts) < 1.0f) return false;
  factor = (raw - zeroCounts) / grams;
  if (!(factor > 0)) return false;
  store.putFloat("cal", factor);
  baseline = anchor = NAN;
  settling = false;
  alarm = false;
  out = factor;
  return true;
}

bool warning() { return enabled && alarm; }
bool ready() { return !enabled || (!settling && !alarm && isfinite(baseline) && millis() - lastSample < WEIGHT_STABLE_MS); }
void clear() { if (enabled) { items = {}; alarm = false; save(); } }
void print() { Serial.printf("weightEnabled=%d baseline=%.1f cycleBaseline=%.1f batches=%u warning=%d\n", (int)enabled, baseline, cycleBaseline, items.count, alarm); }
}
