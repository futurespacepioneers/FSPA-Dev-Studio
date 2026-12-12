# Step 7 (Pico W MicroPython): Standard FSPA Wireless Satellite API + WebSocket Server
# Identical HTTP REST + WebSocket API to the ESP32 firmware!

import uasyncio as asyncio
import ubinascii
import uhashlib
import ujson
import network
import struct
from machine import Pin, PWM, I2C

WIFI_SSID = "YOUR_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

led = Pin("LED", Pin.OUT)
servo1 = PWM(Pin(14)); servo1.freq(50)
servo2 = PWM(Pin(15)); servo2.freq(50)
motors = [
    (PWM(Pin(18)), PWM(Pin(19))),
    (PWM(Pin(20)), PWM(Pin(21))),
    (PWM(Pin(6)),  PWM(Pin(7))),
]
for pa, pb in motors:
    pa.freq(5000); pb.freq(5000)

state = {
    "servo1": 90,
    "servo2": 90,
    "motors": [0, 0, 0],
    "imu": {"connected": False, "heading": 0.0, "roll": 0.0, "pitch": 0.0},
    "config": {"imuIntervalMs": 250, "servoMoveIntervalMs": 25, "ledColor": [0, 173, 181]},
}
ws_clients = []

def set_servo(pwm, angle):
    angle = max(0, min(180, int(angle)))
    us = 500 + (angle / 180.0) * 1900
    pwm.duty_ns(int(us * 1000))
    return angle

def drive_motor(idx, speed):
    speed = max(-255, min(255, int(speed)))
    state["motors"][idx] = speed
    pa, pb = motors[idx]
    duty = int(abs(speed) / 255 * 65535)
    if speed > 0:
        pa.duty_u16(duty); pb.duty_u16(0)
    elif speed < 0:
        pa.duty_u16(0); pb.duty_u16(duty)
    else:
        pa.duty_u16(0); pb.duty_u16(0)

def estop():
    for i in range(3):
        drive_motor(i, 0)
    led.value(0)

i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=400000)
if 0x28 in i2c.scan():
    i2c.writeto_mem(0x28, 0x3D, b"\x0C")
    state["imu"]["connected"] = True

def handle_ws_cmd(msg):
    if msg == "ESTOP:ALL":
        estop()
        return
    parts = msg.split(":")
    if parts[0] == "SERVO" and len(parts) == 4:
        sid, val, sync = int(parts[1]), int(parts[2]), int(parts[3])
        if sync == 1:
            state["servo1"] = set_servo(servo1, val)
            state["servo2"] = set_servo(servo2, val)
        elif sid == 1:
            state["servo1"] = set_servo(servo1, val)
        elif sid == 2:
            state["servo2"] = set_servo(servo2, val)
    elif parts[0] in ("M1", "M2", "M3") and len(parts) == 3:
        idx = int(parts[0][1]) - 1
        d, spd = parts[1], int(parts[2])
        drive_motor(idx, spd if d == "FWD" else (-spd if d == "REV" else 0))

async def ws_send(writer, text):
    data = text.encode()
    header = bytearray([0x81])
    if len(data) < 126:
        header.append(len(data))
    else:
        header.append(126)
        header.extend(struct.pack(">H", len(data)))
    writer.write(header + data)
    await writer.drain()

async def broadcast(text):
    for w in list(ws_clients):
        try:
            await ws_send(w, text)
        except Exception:
            if w in ws_clients:
                ws_clients.remove(w)

async def handle_client(reader, writer):
    try:
        req = await reader.read(2048)
        if not req:
            return
        head, _, body = req.partition(b"\r\n\r\n")
        lines = head.decode(errors="ignore").split("\r\n")
        method, path, _ = lines[0].split(" ", 2)
        headers = {k.lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:]) if _}

        if path == "/ws" and "sec-websocket-key" in headers:
            key = headers["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
            accept = ubinascii.b2a_base64(uhashlib.sha1(key.encode()).digest()).decode().strip()
            writer.write(
                f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n".encode()
            )
            await writer.drain()
            ws_clients.append(writer)
            await ws_send(writer, f"SERVO:{state['servo1']}:{state['servo2']}")
            while True:
                hdr = await reader.readexactly(2)
                length = hdr[1] & 0x7F
                if length == 126:
                    length = struct.unpack(">H", await reader.readexactly(2))[0]
                mask = await reader.readexactly(4) if (hdr[1] & 0x80) else b""
                payload = bytearray(await reader.readexactly(length))
                if mask:
                    for i in range(length):
                        payload[i] ^= mask[i % 4]
                if (hdr[0] & 0x0F) == 8:
                    break
                handle_ws_cmd(payload.decode(errors="ignore"))
            return

        if method == "OPTIONS":
            resp_body, code = "", "204 No Content"
        elif path == "/api/status":
            resp_body, code = ujson.dumps({
                "device": "Raspberry Pi Pico W (MicroPython)",
                "servos": {"servo1": state["servo1"], "servo2": state["servo2"]},
                "motors": {"M1": state["motors"][0], "M2": state["motors"][1], "M3": state["motors"][2]},
                "imu": state["imu"],
                "config": state["config"],
            }), "200 OK"
        elif path == "/api/estop" and method == "POST":
            estop()
            resp_body, code = '{"estop":true}', "200 OK"
        elif path == "/api/config" and method == "POST":
            cfg = ujson.loads(body.decode())
            state["config"].update(cfg)
            resp_body, code = ujson.dumps(state), "200 OK"
        else:
            resp_body, code = '{"status":"online","mode":"Pico W MicroPython Satellite API"}', "200 OK"

        cors = "Access-Control-Allow-Origin: *\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\n"
        writer.write(f"HTTP/1.1 {code}\r\nContent-Type: application/json\r\n{cors}Content-Length: {len(resp_body)}\r\n\r\n{resp_body}".encode())
        await writer.drain()
    except Exception:
        pass
    finally:
        if writer in ws_clients:
            ws_clients.remove(writer)
        writer.close()

async def imu_loop():
    while True:
        if state["imu"]["connected"]:
            h, r, p = struct.unpack("<hhh", i2c.readfrom_mem(0x28, 0x1A, 6))
            state["imu"]["heading"], state["imu"]["roll"], state["imu"]["pitch"] = h / 16.0, r / 16.0, p / 16.0
            await broadcast(f"IMU:{h/16.0:.1f}:{r/16.0:.1f}:{p/16.0:.1f}")
        await asyncio.sleep_ms(state["config"]["imuIntervalMs"])

async def main():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(WIFI_SSID, WIFI_PASSWORD)
    while not wlan.isconnected():
        await asyncio.sleep(0.5)
    led.value(1)
    print("IP Address:", wlan.ifconfig()[0])
    print("Satellite API & WebSocket server online!")
    await asyncio.start_server(handle_client, "0.0.0.0", 80)
    await imu_loop()

asyncio.run(main())
