// Step 5 (Raspberry Pi Zero 2 W C++): BNO055 I2C Reader (/dev/i2c-1, Address 0x28)
#include <cstdint>
#include <fcntl.h>
#include <iostream>
#include <linux/i2c-dev.h>
#include <sys/ioctl.h>
#include <unistd.h>

int main() {
  int fd = open("/dev/i2c-1", O_RDWR);
  if (fd < 0 || ioctl(fd, I2C_SLAVE, 0x28) < 0) {
    std::cerr << "BNO055 not detected on /dev/i2c-1 (0x28)" << std::endl;
    return 1;
  }
  uint8_t mode[2] = {0x3D, 0x0C}; // NDOF mode
  write(fd, mode, 2);
  usleep(30000);
  std::cout << "BNO055 Sensor Initialized Successfully!" << std::endl;

  uint8_t reg = 0x1A;
  uint8_t buf[6];
  for (int i = 0; i < 20; ++i) {
    write(fd, &reg, 1);
    if (read(fd, buf, 6) == 6) {
      int16_t h = (int16_t)(buf[0] | (buf[1] << 8));
      int16_t r = (int16_t)(buf[2] | (buf[3] << 8));
      int16_t p = (int16_t)(buf[4] | (buf[5] << 8));
      std::cout << "Heading: " << h / 16.0 << " | Roll: " << r / 16.0 << " | Pitch: " << p / 16.0 << std::endl;
    }
    usleep(250000);
  }
  close(fd);
  return 0;
}
