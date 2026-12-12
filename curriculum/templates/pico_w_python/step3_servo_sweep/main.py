# Step 3 (Pico W MicroPython): Dual Servo Sweep (GP14 & GP15)
import time
from machine import Pin, PWM

servo1 = PWM(Pin(14))
servo2 = PWM(Pin(15))
servo1.freq(50)
servo2.freq(50)

def set_angle(pwm, angle):
    angle = max(0, min(180, angle))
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
