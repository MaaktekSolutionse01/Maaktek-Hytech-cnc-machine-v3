import os, time, sys
sys.path.insert(0, "/usr/sbin/ecoedge")
from lcd1602 import LCD1602

LOCK_FILE = "/tmp/lcd_busy"

def main():
    lcd = LCD1602()
    open(LOCK_FILE, "w").write("1")
    try:
        while os.path.exists(LOCK_FILE):
            lcd.set_cursor(0, 0)
            lcd.write_string("Boot Up         ")
            time.sleep(0.2)
    except: pass
    finally:
        lcd.fd.close()

if __name__ == "__main__":
    main()
