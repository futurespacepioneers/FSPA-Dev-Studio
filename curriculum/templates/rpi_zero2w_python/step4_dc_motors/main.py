# Step 4 (Raspberry Pi Zero 2 W Python 3): DC Motor H-Bridge PWM (GPIO 17 & 27)
import time
from gpiozero import Motor

m1 = Motor(forward=17, backward=27, pwm=True)
print("Testing Motor 1 Forward and Reverse...")

while True:
    print("M1 Forward 75% Speed")
    m1.forward(0.75)
    time.sleep(2)
    print("M1 Stop")
    m1.stop()
    time.sleep(1)
    print("M1 Reverse 75% Speed")
    m1.backward(0.75)
    time.sleep(2)
    print("M1 Stop")
    m1.stop()
    time.sleep(1)
