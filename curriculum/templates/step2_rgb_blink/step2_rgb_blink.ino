// Step 2: Hello World Test with Onboard WS2812B RGB LEDs
#include <Adafruit_NeoPixel.h>

const int RGB_LED_PIN = 16; // Onboard WS2812B RGB LED pin
const int NUM_LEDS = 4;     // Number of onboard RGB LEDs

Adafruit_NeoPixel strip(NUM_LEDS, RGB_LED_PIN, NEO_GRB + NEO_KHZ800);

void setup() {
  Serial.begin(115200); // Start serial data stream at 115200 baud
  strip.begin();
  strip.show(); // Initialize all pixels to 'off'
  Serial.println("Maker-ESP32 System Check: Ready!");
}

void loop() {
  // Set RGB LEDs to Red
  for (int i = 0; i < NUM_LEDS; i++) {
    strip.setPixelColor(i, strip.Color(255, 0, 0));
  }
  strip.show();
  Serial.println("RGB LED Status: RED");
  delay(1000);

  // Set RGB LEDs to Green
  for (int i = 0; i < NUM_LEDS; i++) {
    strip.setPixelColor(i, strip.Color(0, 255, 0));
  }
  strip.show();
  Serial.println("RGB LED Status: GREEN");
  delay(1000);

  // Set RGB LEDs to Blue
  for (int i = 0; i < NUM_LEDS; i++) {
    strip.setPixelColor(i, strip.Color(0, 0, 255));
  }
  strip.show();
  Serial.println("RGB LED Status: BLUE");
  delay(1000);
}
