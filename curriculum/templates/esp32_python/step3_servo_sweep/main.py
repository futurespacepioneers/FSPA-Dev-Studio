# Step 3 (ESP32 MicroPython): Dual Servo Sweep
import time
from machine import Pin, PWM

servo1 = PWM(Pin(26), freq=50)
servo2 = PWM(Pin(33), freq=50)

def set_angle(pwm, angle):
    angle = max(0, min(180, angle))
    # Map 0..180 deg to 500..2400 microseconds at 50Hz (20000 us period)
    us = 500 + (angle / 180.0) * 1900
    pwm.duty_ns(int(us * 1000))

print("Sweeping servos...")

while True:
    for pos in range(0, 181, 10):
        set_angle(servo1, pos)
        set_angle(servo2, pos)
        time.sleep_ms(50)
    for pos in range(180, -1, -10):
        set_angle(servo1, pos)
        set_angle(servo2, pos)
        time.sleep_ms(50)
