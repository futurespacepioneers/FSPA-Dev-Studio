# Step 4 (ESP32 MicroPython): DC Motor H-Bridge PWM
import time
from machine import Pin, PWM

m1_a = PWM(Pin(27), freq=5000)
m1_b = PWM(Pin(13), freq=5000)

def drive_motor(pwm_a, pwm_b, speed):
    # speed in -255..255
    speed = max(-255, min(255, int(speed)))
    duty = int(abs(speed) / 255 * 65535)
    if speed > 0:
        pwm_a.duty_u16(duty)
        pwm_b.duty_u16(0)
    elif speed < 0:
        pwm_a.duty_u16(0)
        pwm_b.duty_u16(duty)
    else:
        pwm_a.duty_u16(0)
        pwm_b.duty_u16(0)

print("Testing Motor 1 Forward and Reverse...")

while True:
    print("M1 Forward 75% Speed")
    drive_motor(m1_a, m1_b, 191)
    time.sleep(2)

    print("M1 Stop")
    drive_motor(m1_a, m1_b, 0)
    time.sleep(1)

    print("M1 Reverse 75% Speed")
    drive_motor(m1_a, m1_b, -191)
    time.sleep(2)

    print("M1 Stop")
    drive_motor(m1_a, m1_b, 0)
    time.sleep(1)
