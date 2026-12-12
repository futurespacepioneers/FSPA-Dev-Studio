# Step 7 (Raspberry Pi Zero 2 W Python 3): Standard FSPA Wireless Satellite API + WebSocket Server
# Identical HTTP REST + WebSocket API to the ESP32 and Pico W builds!

import asyncio
import base64
import hashlib
import json
import struct

try:
    from gpiozero import AngularServo, Motor
    servo1 = AngularServo(12, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)
    servo2 = AngularServo(13, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)
    motors = [Motor(17, 27, pwm=True), Motor(22, 23, pwm=True), Motor(24, 25, pwm=True)]
except Exception:
    servo1 = servo2 = None
    motors = [None, None, None]

try:
    from smbus2 import SMBus
    bus = SMBus(1)
    bus.write_byte_data(0x28, 0x3D, 0x0C)
    imu_online = True
except Exception:
    bus = None
    imu_online = False

state = {
    "servo1": 90,
    "servo2": 90,
    "motors": [0, 0, 0],
    "imu": {"connected": imu_online, "heading": 0.0, "roll": 0.0, "pitch": 0.0},
    "config": {"imuIntervalMs": 250, "servoMoveIntervalMs": 25, "ledColor": [0, 173, 181]},
}
ws_clients = set()

def set_servo(sid, angle):
    angle = max(0, min(180, int(angle)))
    if sid == 1:
        state["servo1"] = angle
        if servo1: servo1.angle = angle
    elif sid == 2:
        state["servo2"] = angle
        if servo2: servo2.angle = angle

def drive_motor(idx, speed):
    speed = max(-255, min(255, int(speed)))
    state["motors"][idx] = speed
    m = motors[idx]
    if m is None:
        return
    if speed > 0: m.forward(speed / 255.0)
    elif speed < 0: m.backward(abs(speed) / 255.0)
    else: m.stop()

def estop():
    for i in range(3):
        drive_motor(i, 0)

def handle_ws_cmd(msg):
    if msg == "ESTOP:ALL":
        estop()
        return
    parts = msg.split(":")
    if parts[0] == "SERVO" and len(parts) == 4:
        sid, val, sync = int(parts[1]), int(parts[2]), int(parts[3])
        if sync == 1:
            set_servo(1, val); set_servo(2, val)
        else:
            set_servo(sid, val)
    elif parts[0] in ("M1", "M2", "M3") and len(parts) == 3:
        idx = int(parts[0][1]) - 1
        d, spd = parts[1], int(parts[2])
        drive_motor(idx, spd if d == "FWD" else (-spd if d == "REV" else 0))

async def ws_send(writer, text):
    data = text.encode()
    hdr = bytearray([0x81])
    if len(data) < 126:
        hdr.append(len(data))
    else:
        hdr.append(126)
        hdr.extend(struct.pack(">H", len(data)))
    writer.write(hdr + data)
    await writer.drain()

async def handle_client(reader, writer):
    try:
        req = await reader.read(4096)
        if not req:
            return
        head, _, body = req.partition(b"\r\n\r\n")
        lines = head.decode(errors="ignore").split("\r\n")
        method, path, _ = lines[0].split(" ", 2)
        headers = {k.lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:]) if _}

        if path == "/ws" and "sec-websocket-key" in headers:
            key = headers["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
            accept = base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()
            writer.write(
                f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n".encode()
            )
            await writer.drain()
            ws_clients.add(writer)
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
            resp_body, status = "", "204 No Content"
        elif path == "/api/status":
            resp_body, status = json.dumps({
                "device": "Raspberry Pi Zero 2 W (Python 3)",
                "servos": {"servo1": state["servo1"], "servo2": state["servo2"]},
                "motors": {"M1": state["motors"][0], "M2": state["motors"][1], "M3": state["motors"][2]},
                "imu": state["imu"],
                "config": state["config"],
            }), "200 OK"
        elif path == "/api/estop" and method == "POST":
            estop()
            resp_body, status = '{"estop":true}', "200 OK"
        elif path == "/api/config" and method == "POST":
            cfg = json.loads(body.decode())
            state["config"].update(cfg)
            resp_body, status = json.dumps(state), "200 OK"
        else:
            resp_body, status = '{"status":"online","mode":"Pi Zero 2 W Python Satellite API"}', "200 OK"

        cors = "Access-Control-Allow-Origin: *\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\n"
        writer.write(f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\n{cors}Content-Length: {len(resp_body)}\r\n\r\n{resp_body}".encode())
        await writer.drain()
    except Exception:
        pass
    finally:
        ws_clients.discard(writer)
        writer.close()

async def imu_loop():
    while True:
        if state["imu"]["connected"] and bus:
            raw = bytes(bus.read_i2c_block_data(0x28, 0x1A, 6))
            h, r, p = struct.unpack("<hhh", raw)
            state["imu"]["heading"], state["imu"]["roll"], state["imu"]["pitch"] = h / 16.0, r / 16.0, p / 16.0
            msg = f"IMU:{h/16.0:.1f}:{r/16.0:.1f}:{p/16.0:.1f}"
            for w in list(ws_clients):
                try:
                    await ws_send(w, msg)
                except Exception:
                    ws_clients.discard(w)
        await asyncio.sleep(state["config"]["imuIntervalMs"] / 1000.0)

async def main():
    srv = await asyncio.start_server(handle_client, "0.0.0.0", 80)
    print("Satellite API & WebSocket server online on port 80!")
    async with srv:
        await imu_loop()

asyncio.run(main())
