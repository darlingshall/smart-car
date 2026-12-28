import time
import serial

ser = serial.Serial('/dev/serial0', 115200, timeout=0.2)
time.sleep(0.1)

try:
    while True:
        cmd = input('cmd> ').strip().upper()
        if cmd == 'Q_EXIT':  # 避免和你的倒退左拐指令 Q 冲突
            break
        if len(cmd) != 1:
            print('only 1 letter is accepted')
            continue

        ser.write(cmd.encode())
        ser.flush()
        print(f"sent: {cmd}")

        # 顺便等一小会儿看 Pico 有没有吐回执
        deadline = time.time() + 0.3
        while time.time() < deadline:
            if ser.in_waiting:
                line = ser.readline().decode('utf-8', errors='replace').strip()
                if line:
                    print(f"pico: {line}")
            time.sleep(0.02)
finally:
    ser.close()
