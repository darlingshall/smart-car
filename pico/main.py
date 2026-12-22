from machine import UART, Pin, PWM
import time


# 1. 初始化 PWM 调速 (GP2~GP5)
pwm_a = PWM(Pin(2)) # 右前
pwm_b = PWM(Pin(3)) # 左后
pwm_c = PWM(Pin(4)) # 右后
pwm_d = PWM(Pin(5)) # 左前

pwms = [pwm_a, pwm_b, pwm_c, pwm_d]
for pwm in pwms:
    pwm.freq(1000)
    pwm.duty_u16(0)

# 2. 初始化方向引脚 (GP6~GP13)
# 0:A_IN1, 1:A_IN2, 2:B_IN1, 3:B_IN2, 4:C_IN1, 5:C_IN2, 6:D_IN1, 7:D_IN2
dirs = [Pin(i, Pin.OUT) for i in range(6, 14)]
for d in dirs:
    d.value(0)

# 3. 初始化总开关 (GP0)
stby = Pin(0, Pin.OUT)
stby.value(1)

# ==========================================
# 核心控制函数
# ==========================================

def set_motor(motor_id, speed, direction):
    """底层单电机控制"""
    if direction == 1: # 正转
        dirs[motor_id * 2].value(0)
        dirs[motor_id * 2 + 1].value(1)
    else: # 反转
        dirs[motor_id * 2].value(1)
        dirs[motor_id * 2 + 1].value(0)
    pwms[motor_id].duty_u16(speed)

def drive(left_speed, right_speed):
    """
    差速驱动核心函数
    left_speed: 左侧速度 (-65535 ~ 65535)，负数表示反转
    right_speed: 右侧速度 (-65535 ~ 65535)
    """
    # 限制速度范围
    left_speed = max(-65535, min(65535, left_speed))
    right_speed = max(-65535, min(65535, right_speed))
    
    # 控制右侧 (电机 A 和 C)
    left_dir = 1 if left_speed >= 0 else 0
    left_pwm = abs(left_speed)
    set_motor(0, left_pwm, left_dir) # 电机 A
    set_motor(2, left_pwm, left_dir) # 电机 C
    
    # 控制左侧 (电机 B 和 D)
    right_dir = 1 if right_speed >= 0 else 0
    right_pwm = abs(right_speed)
    set_motor(1, right_pwm, right_dir) # 电机 B
    set_motor(3, right_pwm, right_dir) # 电机 D

def brake_all():
    """全车短接制动"""
    for d in dirs:
        d.value(1)
    for pwm in pwms:
        pwm.duty_u16(0)

def stop_all():
    """全车滑行停止"""
    for d in dirs:
        d.value(0)
    for pwm in pwms:
        pwm.duty_u16(0)


# 基础速度 (可根据实际电机调整)
BASE_SPEED = 30000

def forward():
    drive(BASE_SPEED, BASE_SPEED)
    
def backward():
    drive(-BASE_SPEED, -BASE_SPEED)

def turn_left():
    drive(BASE_SPEED, -BASE_SPEED)
    
def turn_right():
    drive(-BASE_SPEED, BASE_SPEED)
    
def arc_left():
    drive(BASE_SPEED, int(BASE_SPEED * 0.5))
    
def arc_right():
    drive(int(BASE_SPEED * 0.5), BASE_SPEED)
    
def back_left():
    drive(-BASE_SPEED, -int(BASE_SPEED * 0.5))
    
def back_right():
    drive(-int(BASE_SPEED * 0.5), -BASE_SPEED)


led = Pin(25, Pin.OUT)
led_counter = 0
uart = UART(0, baudrate=115200, tx=Pin(16), rx=Pin(17))
last_cmd = time.ticks_ms()

VALID_COMMANDS = {
    b'F': forward,
    b'B': backward,
    b'L': turn_left,
    b'R': turn_right,
    b'A': arc_left,
    b'D': arc_right,
    b'Q': back_left,
    b'E': back_right,
    b'S': stop_all,
}

TIMEOUT_MS = 2000
timed_out = False
last_led_toggle = time.ticks_ms()

try:
    while True:
        if uart.any():
            cmd = uart.read(1)

            # 只有已知命令才刷新看门狗计时
            action = VALID_COMMANDS.get(cmd)
            if action is not None:
                action()
                last_cmd = time.ticks_ms()
                timed_out = False

        if not timed_out and time.ticks_diff(time.ticks_ms(), last_cmd) > TIMEOUT_MS:
            brake_all()
            timed_out = True

        now = time.ticks_ms()
        if time.ticks_diff(now, last_led_toggle) >= 500:
            led.toggle()
            last_led_toggle = now

        time.sleep_ms(10)

except KeyboardInterrupt:
    print("收到中断，正在停止")

finally:
    stop_all()
    stby.value(0)

    for pwm in pwms:
        pwm.deinit()

    uart.deinit()