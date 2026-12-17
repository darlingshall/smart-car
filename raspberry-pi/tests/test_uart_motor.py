"""
串口指令测试脚本（树莓派端）
用法: python test_uart_motor.py
指令: F=前进, B=后退, L=左旋转, R=右旋转, S=停止
"""
import serial
import time

ser = serial.Serial('/dev/serial0', 115200, timeout=1)
time.sleep(0.1)
while True:
    cmd = input('cmd> ').strip()
    if cmd == 'q':
        break
    if len(cmd) != 1:
        print('only 1 letter is accept')
        continue
    ser.write(cmd.encode())
    print(f"sent: {cmd}")
    time.sleep(0.05)
