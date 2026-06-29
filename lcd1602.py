import os, sys, json, time, fcntl, threading
import paho.mqtt.client as mqtt

MQTT_BROKER = ""
MQTT_PORT = 1883
MC_ID = 0
I2C_SLAVE = 0x0703


class LCD1602:
    def __init__(self, channel=1, addr=0x27):
        self.fd = -1
        self.lock = threading.Lock()
        try:
            self.fd = open(f"/dev/i2c-{channel}", "rb+", buffering=0)
            fcntl.ioctl(self.fd, I2C_SLAVE, addr)
            self._cmd(0x02); self._cmd(0x28); self._cmd(0x0C); self._cmd(0x06); self._cmd(0x80)
            self._create_wifi_icon()
            self._cmd(0x01); time.sleep(0.01)
            self._show_wifi_icon()
            print("LCD OK")
        except Exception as e:
            print(f"LCD error: {e}")

    def _show_wifi_icon(self):
        self.set_cursor(15, 1)
        self._data(7)

    def _write(self, val):
        if self.fd == -1: return False
        for attempt in range(3):
            try:
                self.fd.write(bytes([val | 0x08]))
                return True
            except:
                time.sleep(0.001)
        return False

    def _pulse(self, val):
        self._write(val | 0x04); time.sleep(0.001)
        self._write(val & ~0x04); time.sleep(0.001)

    def _cmd(self, c):
        if self.fd == -1: return
        h, l = c & 0xF0, (c << 4) & 0xF0
        ok1 = self._write(h); self._pulse(h)
        ok2 = self._write(l); self._pulse(l)
        if not ok1 or not ok2:
            self._reinit()
            return
        time.sleep(0.005)

    def _data(self, d):
        if self.fd == -1: return
        h, l = (d & 0xF0) | 0x01, ((d << 4) & 0xF0) | 0x01
        ok1 = self._write(h); self._pulse(h)
        ok2 = self._write(l); self._pulse(l)
        if not ok1 or not ok2:
            self._reinit()
            return
        time.sleep(0.005)

    def _reinit(self):
        try:
            time.sleep(0.01)
            self._cmd_no_check(0x02)
            self._cmd_no_check(0x28)
            self._cmd_no_check(0x0C)
            self._cmd_no_check(0x06)
            self._cmd_no_check(0x01)
            time.sleep(0.005)
            self._create_wifi_icon()
            print("LCD re-init done")
        except: pass

    def _cmd_no_check(self, c):
        h, l = c & 0xF0, (c << 4) & 0xF0
        self._write(h); self._pulse(h)
        self._write(l); self._pulse(l)
        time.sleep(0.005)

    def _create_wifi_icon(self):
        wifi = [0x00, 0x00, 0x04, 0x02, 0x1F, 0x02, 0x04, 0x00]
        self._cmd(0x78)
        for b in wifi: self._data(b)
        self._cmd(0x80)

    def set_cursor(self, x, y):
        self._cmd(0x80 + x if y == 0 else 0xC0 + x)

    def write_string(self, text):
        for ch in str(text)[:16]: self._data(ord(ch))

    def clear_line(self, y):
        self.set_cursor(0, y)
        self.write_string(" " * 16)

    def display_line(self, y, text):
        with self.lock:
            self.clear_line(y)
            self.set_cursor(0, y)
            self.write_string(str(text)[:16].ljust(16))

    def shutdown(self):
        if self.fd != -1:
            self._cmd(0x08); self.fd.close(); self.fd = -1


class LCDManager:
    def __init__(self, lcd, mc_id, mqtt_host):
        self.lcd = lcd
        self.mc_id = mc_id
        self.mqtt_host = mqtt_host
        self.line1 = ""
        self.line2 = ""
        try: self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except: self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    def on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            topic = f"hytech/machine/{self.mc_id}/display"
            client.subscribe(topic)
            print(f"MQTT Connected, Sub: {topic}")
            try: os.remove("/tmp/lcd_busy")
            except: pass

    def on_message(self, client, userdata, msg, properties=None):
        try:
            payload = json.loads(msg.payload.decode())
            print(f"MQTT [{msg.topic}]: {payload}")

            line = payload.get("line", "")
            message = payload.get("msg", "")

            if line == "L1":
                self.line1 = message
                self.lcd.display_line(0, self.line1)

            elif line == "L2":
                self.line2 = message
                if self.line2 == "[WIFI]":
                    self._blink_wifi()
                else:
                    display = self.line2.replace("[WIFI]", chr(7))
                    self.lcd.set_cursor(0, 1)
                    self.lcd.write_string(" " * 15)
                    self.lcd.set_cursor(0, 1)
                    self.lcd.write_string(display[:15].ljust(15))

            elif line == "L1L2":
                parts = message.split("\n", 1)
                self.line1 = parts[0]
                self.line2 = parts[1] if len(parts) > 1 else ""
                self.lcd.display_line(0, self.line1)
                if self.line2 == "[WIFI]":
                    self._blink_wifi()
                else:
                    display = self.line2.replace("[WIFI]", chr(7))
                    self.lcd.set_cursor(0, 1)
                    self.lcd.write_string(" " * 15)
                    self.lcd.set_cursor(0, 1)
                    self.lcd.write_string(display[:15].ljust(15))

        except Exception as e:
            print(f"MQTT error: {e}")

    def _blink_wifi(self):
        self.lcd.set_cursor(15, 1)
        self.lcd._data(ord(" "))
        def restore():
            self.lcd.set_cursor(15, 1)
            self.lcd._data(7)
        threading.Timer(0.3, restore).start()

    def start(self):
        try:
            self.client.connect(self.mqtt_host, MQTT_PORT, 60)
            self.client.loop_start()
        except Exception as e:
            print(f"MQTT connect error: {e}")

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()


def main():
    global MC_ID, MQTT_BROKER
    mqtt_host, mc_id = "", 0
    i = 1
    while i < len(sys.argv):
        if sys.argv[i] == "--mqtt": mqtt_host = sys.argv[i+1]; i += 2
        elif sys.argv[i] == "--mc_id": mc_id = int(sys.argv[i+1]); i += 2
        else: i += 1

    if not mqtt_host:
        print("Usage: python3 lcd1602.py --mqtt <broker_ip> --mc_id <id>")
        sys.exit(1)

    pid = os.fork()
    if pid > 0:
        sys.exit(0)

    os.setsid()
    os.umask(0)

    MQTT_BROKER = mqtt_host
    if mc_id:
        MC_ID = mc_id
    else:
        try:
            with open("/etc/hytech/mc_id") as f: MC_ID = int(f.read().strip())
        except: MC_ID = 23

    print(f"Broker: {MQTT_BROKER}, MC_ID: {MC_ID}")

    lcd = LCD1602(channel=1, addr=0x27)
    manager = LCDManager(lcd, MC_ID, mqtt_host)
    manager.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        manager.stop()
        lcd.shutdown()
        print("Stopped")


if __name__ == "__main__":
    main()
