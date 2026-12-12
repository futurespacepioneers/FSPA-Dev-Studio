// Step 2 (Raspberry Pi Zero 2 W C++): Console Telemetry & GPIO Status Check
#include <chrono>
#include <iostream>
#include <thread>

int main() {
  std::cout << "Pi Zero 2 W System Check: Ready!" << std::endl;
  for (int i = 0; i < 6; ++i) {
    std::cout << "Status LED: " << ((i % 2 == 0) ? "ON" : "OFF") << std::endl;
    std::this_thread::sleep_for(std::chrono::seconds(1));
  }
  return 0;
}
