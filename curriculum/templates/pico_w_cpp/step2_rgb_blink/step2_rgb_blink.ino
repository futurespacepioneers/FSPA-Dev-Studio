// Step 2 (Pico W C++): Onboard LED Blink & Serial Output
void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  delay(1000);
  Serial.println("Pico W System Check: Ready!");
}

void loop() {
  digitalWrite(LED_BUILTIN, HIGH);
  Serial.println("Pico W LED Status: ON");
  delay(1000);

  digitalWrite(LED_BUILTIN, LOW);
  Serial.println("Pico W LED Status: OFF");
  delay(1000);
}
