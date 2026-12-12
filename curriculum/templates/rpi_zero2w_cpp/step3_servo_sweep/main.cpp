// Step 3 (Raspberry Pi Zero 2 W C++): Servo PWM Duty Calculation (GPIO 12 & 13)
#include <algorithm>
#include <chrono>
#include <iostream>
#include <thread>

int angleToPulseNs(int angle) {
  int clamped = std::max(0, std::min(180, angle));
  return 500000 + (clamped * 1900000) / 180;
}

int main() {
  std::cout << "Sweeping servos (GPIO 12 & 13)..." << std::endl;
  for (int pos = 0; pos <= 180; pos += 10) {
    std::cout << "Angle: " << pos << " deg -> " << angleToPulseNs(pos) << " ns" << std::endl;
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
  }
  return 0;
}
