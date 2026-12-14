#pragma once
#include "locker_api.h"

namespace locker::weight {
void start();
void setEnabled(bool on);
bool tare();
bool calibrate(float grams, float& factor);
void tick(bool locked);
void open(Purpose purpose);
void close();
bool warning();
bool ready();
void clear();
void print();
}
