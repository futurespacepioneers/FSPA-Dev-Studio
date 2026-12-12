// Step 4 (Pico W C++): DC Motor H-Bridge PWM (GP18 & GP19)
const int M1_A = 18;
const int M1_B = 19;

void driveMotor(int pinA, int pinB, int speed) {
  if (speed > 0) {
    analogWrite(pinA, speed);
    analogWrite(pinB, 0);
  } else if (speed < 0) {
    analogWrite(pinA, 0);
    analogWrite(pinB, -speed);
  } else {
    analogWrite(pinA, 0);
    analogWrite(pinB, 0);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(M1_A, OUTPUT);
  pinMode(M1_B, OUTPUT);
  Serial.println("Testing Motor 1 Forward and Reverse...");
}

void loop() {
  Serial.println("M1 Forward 75% Speed");
  driveMotor(M1_A, M1_B, 191);
  delay(2000);
  driveMotor(M1_A, M1_B, 0);
  delay(1000);
  Serial.println("M1 Reverse 75% Speed");
  driveMotor(M1_A, M1_B, -191);
  delay(2000);
  driveMotor(M1_A, M1_B, 0);
  delay(1000);
}
