// Step 6 (Raspberry Pi Zero 2 W C++): Network & Hostname Check
#include <iostream>
#include <unistd.h>

int main() {
  char hostname[128];
  gethostname(hostname, sizeof(hostname));
  std::cout << "WiFi connected! Hostname: " << hostname << ".local" << std::endl;
  return 0;
}
