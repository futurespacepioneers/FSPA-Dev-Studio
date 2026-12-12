// Step 4 (Raspberry Pi Zero 2 W C++): DC Motor H-Bridge Control Logic
#include <algorithm>
#include <iostream>

void driveMotor(int motorId, int speed) {
  int clamped = std::max(-255, std::min(255, speed));
  if (clamped > 0) std::cout << "M" << motorId << " Forward speed=" << clamped << std::endl;
  else if (clamped < 0) std::cout << "M" << motorId << " Reverse speed=" << -clamped << std::endl;
  else std::cout << "M" << motorId << " Stop" << std::endl;
}

int main() {
  std::cout << "Testing Motor 1 Forward and Reverse..." << std::endl;
  driveMotor(1, 191);
  driveMotor(1, 0);
  driveMotor(1, -191);
  driveMotor(1, 0);
  return 0;
}
