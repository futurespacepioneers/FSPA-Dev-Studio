// Step 5 (Pico W C++): BNO055 9-DOF IMU Telemetry (I2C0 GP4/GP5)
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BNO055.h>

Adafruit_BNO055 bno = Adafruit_BNO055(55, 0x28, &Wire);

void setup() {
  Serial.begin(115200);
  Wire.setSDA(4);
  Wire.setSCL(5);
  Wire.begin();

  if (!bno.begin()) {
    Serial.println("BNO055 not detected! Check GP4/GP5 wiring.");
    while (1);
  }
  bno.setExtCrystalUse(true);
  Serial.println("BNO055 Sensor Initialized Successfully!");
}

void loop() {
  sensors_event_t event;
  bno.getEvent(&event, Adafruit_BNO055::VECTOR_EULER);
  Serial.print("Heading: "); Serial.print(event.orientation.x, 1);
  Serial.print(" | Roll: "); Serial.print(event.orientation.y, 1);
  Serial.print(" | Pitch: "); Serial.println(event.orientation.z, 1);
  delay(250);
}
