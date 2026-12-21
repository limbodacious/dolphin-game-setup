"""virtual_pad.py - up to 4 pretend gamepads that Dolphin sees over the local network.

Dolphin has a built-in client for the "DSU" motion-server protocol (DualShockUDPClient.cpp in its source).
This is the server side: it runs on this PC only (127.0.0.1) and lets a script press buttons in a game.
In Dolphin the pads are named DSUClient/<0-3>/<server name>. Standard library only.

    pads = VirtualPads(); pads.plug(0); pads.press(0, "Cross"); pads.tap(0, "Options"); pads.close()
"""
import binascii, math, socket, struct, threading, time

PORT = 26761
# control name in Dolphin -> offset in the packet's 12 analog button bytes
ANALOG = {n: i for i, n in enumerate(("Pad W", "Pad S", "Pad E", "Pad N", "Square", "Cross", "Circle",
                                      "Triangle", "R1", "L1", "R2", "L2"))}
BITS = {"Share": 1, "L3": 2, "R3": 4, "Options": 8}
STICKS = {"Left X": 0, "Left Y": 1, "Right X": 2, "Right Y": 3}


class VirtualPads:
    def __init__(self, port=PORT, every=0.004):
        """every: seconds between state packets (pads.py's player signals change rarely and use 0.05)."""
        self.lock, self.state, self.counter, self.every, self.changed = threading.Lock(), {}, 0, every, False
        self.clients, self.running = {}, True  # address -> (last request time, pad number or None for all)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", port))
        self.sock.settimeout(min(every, 0.01))  # how often a changed level can go out
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def plug(self, i):
        with self.lock:
            self.state[i] = {"down": set(), "stick": [128] * 4, "motion": [0, -1, 0, 0, 0, 0], "level": {}}

    def unplug(self, i):
        with self.lock:
            self.state.pop(i, None)

    def press(self, i, *names):
        with self.lock:
            for n in names:
                if n not in ANALOG and n not in BITS and n != "PS":
                    raise ValueError("unknown button " + n)
            self.state[i]["down"] |= set(names)

    def release(self, i, *names):
        with self.lock:
            self.state[i]["down"] -= set(names)

    def tap(self, i, *names, hold=0.12):
        self.press(i, *names)
        time.sleep(hold)
        self.release(i, *names)

    def level(self, i, name, value):
        """Hold an analog button part-way: value 0..255 (Dolphin reads value / 255)."""
        if name not in ANALOG:
            raise ValueError("unknown analog button " + name)
        with self.lock:
            if self.state[i]["level"].get(name) != value:
                self.state[i]["level"][name] = value
                self.changed = True

    def stick(self, i, name, value):
        """value -1..1; name "Left X", "Left Y", "Right X" or "Right Y" (up and right are positive)."""
        with self.lock:
            self.state[i]["stick"][STICKS[name]] = max(0, min(255, round(128 + 127 * value)))

    def tilt(self, i, pitch):
        """Hold the pad still with its front edge raised by pitch degrees (negative: lowered). 0 = flat."""
        a = math.radians(pitch)
        with self.lock:
            self.state[i]["motion"][:3] = [0, -math.cos(a), math.sin(a)]

    def gyro(self, i, pitch=0, yaw=0, roll=0):
        """Turning speed in degrees per second (DSU order: pitch, yaw, roll)."""
        with self.lock:
            self.state[i]["motion"][3:] = [pitch, yaw, roll]

    def close(self):
        self.running = False
        self.thread.join(1)
        self.sock.close()

    def _send(self, addr, kind, body):
        msg = bytearray(b"DSUS" + struct.pack("<HHIII", 1001, len(body) + 4, 0, 0x444F4C50, kind) + body)
        msg[8:12] = struct.pack("<I", binascii.crc32(bytes(msg)))
        self.sock.sendto(msg, addr)

    def _port(self, i, on):
        if not on:  # all zero, so Dolphin sees no change and does not reload every pad
            return bytes([i]) + bytes(10)
        return struct.pack("<BBBB6sB", i, 2, 2, 1, bytes([2, 0, 0, 0, 0, i + 1]), 5)

    def _loop(self):
        next_send = 0
        while self.running:
            try:
                msg, addr = self.sock.recvfrom(256)
            except (socket.timeout, ConnectionResetError):
                msg = None
            if msg and msg[:4] == b"DSUC" and len(msg) >= 20:
                kind = struct.unpack_from("<I", msg, 16)[0]
                if kind == 0x100002 and len(msg) >= 22:  # "send me this pad"; Dolphin repeats it every second
                    self.clients[addr] = (time.monotonic(), msg[21] if msg[20] & 1 else None)
                if kind == 0x100001:
                    for i in msg[24:24 + min(4, struct.unpack_from("<I", msg, 20)[0])]:
                        with self.lock:
                            on = i in self.state
                        self._send(addr, kind, self._port(i, on) + b"\0")
            if time.monotonic() < next_send and not self.changed:
                continue
            next_send = time.monotonic() + self.every
            with self.lock:
                self.changed = False
                pads = [(i, set(s["down"]), list(s["stick"]), list(s["motion"]), dict(s["level"])) for i, s in self.state.items()]
            for addr, (seen, only) in list(self.clients.items()):
                if time.monotonic() - seen > 5:
                    del self.clients[addr]
                    continue
                for i, down, stick, motion, level in pads:
                    if only is not None and only != i:
                        continue
                    self.counter += 1
                    analog = bytes(255 if n in down else level.get(n, 0) for n in ANALOG)
                    bits = sum(b for n, b in BITS.items() if n in down)
                    body = (self._port(i, True) + b"\1" + struct.pack("<I", self.counter)
                            + bytes([bits, 0, int("PS" in down), 0]) + bytes(stick) + analog
                            + bytes(12) + struct.pack("<Q6f", time.monotonic_ns() // 1000, *motion))
                    self._send(addr, 0x100002, body)
