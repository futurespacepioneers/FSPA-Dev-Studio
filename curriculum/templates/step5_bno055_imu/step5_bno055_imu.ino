// Step 5: BNO055 IMU Sensor Test
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BNO055.h>

Adafruit_BNO055 bno = Adafruit_BNO055(55, 0x28, &Wire);

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22); // Maker-ESP32 I2C Pins

  if (!bno.begin()) {
    Serial.println("BNO055 not detected! Check wiring.");
    while (1);
  }

  bno.setExtCrystalUse(true);
  Serial.println("BNO055 Sensor Initialized Successfully!");
}

void loop() {
  sensors_event_t event;
  bno.getEvent(&event, Adafruit_BNO055::VECTOR_EULER);

  Serial.print("Heading: "); Serial.print(event.orientation.x, 1);
  Serial.print("° | Roll: "); Serial.print(event.orientation.y, 1);
  Serial.print("° | Pitch: "); Serial.print(event.orientation.z, 1);
  Serial.println("°");

  delay(250);
}
