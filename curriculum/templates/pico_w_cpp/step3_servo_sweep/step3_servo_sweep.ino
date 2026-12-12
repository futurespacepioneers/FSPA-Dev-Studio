// Step 3 (Pico W C++): Dual Servo Sweep (GP14 & GP15)
#include <Servo.h>

const int SERVO_PIN1 = 14;
const int SERVO_PIN2 = 15;
Servo servo1;
Servo servo2;

void setup() {
  Serial.begin(115200);
  servo1.attach(SERVO_PIN1, 500, 2400);
  servo2.attach(SERVO_PIN2, 500, 2400);
  Serial.println("Sweeping servos...");
}

void loop() {
  for (int pos = 0; pos <= 180; pos += 10) {
    servo1.write(pos);
    servo2.write(pos);
    delay(50);
  }
  for (int pos = 180; pos >= 0; pos -= 10) {
    servo1.write(pos);
    servo2.write(pos);
    delay(50);
  }
}
