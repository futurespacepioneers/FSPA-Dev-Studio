// Step 4: Motor Driver Test (Motor 1)
const int M1_A = 27;
const int M1_B = 13;

void driveMotor(int pinA, int pinB, int speed) {
  if (speed > 0) { // Forward
    ledcWrite(pinA, speed);
    ledcWrite(pinB, 0);
  } else if (speed < 0) { // Reverse
    ledcWrite(pinA, 0);
    ledcWrite(pinB, -speed);
  } else { // Stop
    ledcWrite(pinA, 0);
    ledcWrite(pinB, 0);
  }
}

void setup() {
  Serial.begin(115200);

  // Attach PWM channels at 5kHz, 8-bit resolution
  ledcAttach(M1_A, 5000, 8);
  ledcAttach(M1_B, 5000, 8);

  Serial.println("Testing Motor 1 Forward and Reverse...");
}

void loop() {
  Serial.println("M1 Forward 75% Speed");
  driveMotor(M1_A, M1_B, 191);
  delay(2000);

  Serial.println("M1 Stop");
  driveMotor(M1_A, M1_B, 0);
  delay(1000);

  Serial.println("M1 Reverse 75% Speed");
  driveMotor(M1_A, M1_B, -191);
  delay(2000);

  Serial.println("M1 Stop");
  driveMotor(M1_A, M1_B, 0);
  delay(1000);
}
