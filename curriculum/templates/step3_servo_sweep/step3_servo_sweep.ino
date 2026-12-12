// Step 3: Dual Servo Sweep Test
#include <ESP32Servo.h>

const int SERVO_PIN1 = 26;
const int SERVO_PIN2 = 33;

Servo servo1;
Servo servo2;

void setup() {
  Serial.begin(115200);

  // Allocate hardware PWM timers
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);

  servo1.setPeriodHertz(50);
  servo2.setPeriodHertz(50);

  servo1.attach(SERVO_PIN1, 500, 2400);
  servo2.attach(SERVO_PIN2, 500, 2400);

  Serial.println("Sweeping servos...");
}

void loop() {
  // Move from 0 to 180 degrees
  for (int pos = 0; pos <= 180; pos += 10) {
    servo1.write(pos);
    servo2.write(pos);
    delay(50);
  }
  // Move back from 180 to 0 degrees
  for (int pos = 180; pos >= 0; pos -= 10) {
    servo1.write(pos);
    servo2.write(pos);
    delay(50);
  }
}
