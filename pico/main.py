# ============================================================
# 导入所需库
# ============================================================
from machine import UART, Pin, PWM
import time


# ============================================================
# 1. 初始化 PWM 调速 (GP2~GP5)
# 四个电机分别对应四路 PWM 输出，用于调节转速
# ============================================================
pwm_a = PWM(Pin(2)) # 右前
pwm_b = PWM(Pin(3)) # 左后
pwm_c = PWM(Pin(4)) # 右后
pwm_d = PWM(Pin(5)) # 左前

pwms = [pwm_a, pwm_b, pwm_c, pwm_d]
for pwm in pwms:
    pwm.freq(1000)      # PWM 频率设为 1000Hz
    pwm.duty_u16(0)     # 初始占空比为 0（电机不转）

# ============================================================
# 2. 初始化方向引脚 (GP6~GP13)
# 每个电机由两个方向引脚控制正反转（H 桥逻辑）
# 0:A_IN1, 1:A_IN2, 2:B_IN1, 3:B_IN2, 4:C_IN1, 5:C_IN2, 6:D_IN1, 7:D_IN2
# ============================================================
dirs = [Pin(i, Pin.OUT) for i in range(6, 14)]
for d in dirs:
    d.value(0)      # 初始方向引脚全部置 0

# ============================================================
# 3. 初始化总开关 (GP0)
# STBY 引脚：高电平使能电机驱动芯片，低电平待机
# ============================================================
stby = Pin(0, Pin.OUT)
stby.value(1)       # 使能电机驱动

# ==========================================
# 核心控制函数
# ==========================================

def set_motor(motor_id, speed, direction):
    """底层单电机控制
    motor_id: 电机编号 0~3 (对应 A/B/C/D)
    speed: PWM 占空比 (0~65535)
    direction: 1 正转, 0 反转
    """
    if direction == 1: # 正转
        dirs[motor_id * 2].value(0)         # IN1 = 0
        dirs[motor_id * 2 + 1].value(1)     # IN2 = 1
    else: # 反转
        dirs[motor_id * 2].value(1)         # IN1 = 1
        dirs[motor_id * 2 + 1].value(0)     # IN2 = 0
    pwms[motor_id].duty_u16(speed)          # 设置该电机 PWM 占空比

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
    right_dir = 0 if right_speed >= 0 else 1      # 根据符号确定正反转
    right_pwm = abs(right_speed)                  # 取绝对值作为 PWM 占空比
    set_motor(0, right_pwm, right_dir) # 电机 A
    set_motor(2, right_pwm, right_dir) # 电机 C
    
    # 控制左侧 (电机 B 和 D)
    left_dir = 0 if left_speed >= 0 else 1
    left_pwm = abs(left_speed)
    set_motor(1, left_pwm, left_dir) # 电机 B
    set_motor(3, left_pwm, left_dir) # 电机 D

def brake_all():
    """全车短接制动
    方向引脚全部置 1 使 H 桥短接电机两端，实现快速制动
    """
    uart.write(b"RX cmd=H act=brake_all\n")
    for d in dirs:
        d.value(1)
    for pwm in pwms:
        pwm.duty_u16(0)

def stop_all():
    """全车滑行停止
    方向引脚全部置 0，PWM 占空比归零，电机自由滑行
    """
    uart.write(b"RX cmd=S act=stop_all\n")
    for d in dirs:
        d.value(0)
    for pwm in pwms:
        pwm.duty_u16(0)


# ============================================================
# 基础速度 (可根据实际电机调整)
# ============================================================
BASE_SPEED = 30000

BASE_SPEED = 30000

def forward():
    """直行：左右轮同速正转"""
    uart.write(b"RX cmd=F act=forward\n")
    drive(BASE_SPEED, BASE_SPEED)
    
def backward():
    """后退：左右轮同速反转"""
    uart.write(b"RX cmd=B act=backward\n")
    drive(-BASE_SPEED, -BASE_SPEED)

def turn_left():
    """原地左转：左轮反转，右轮正转（差速转向）"""
    uart.write(b"RX cmd=L act=turn_left\n")
    drive(BASE_SPEED, -BASE_SPEED)
    
def turn_right():
    """原地右转：左轮正转，右轮反转（差速转向）"""
    uart.write(b"RX cmd=R act=turn_right\n")
    drive(-BASE_SPEED, BASE_SPEED)
    
def arc_left():
    """左弧线：右轮半速，实现大半径左转"""
    uart.write(b"RX cmd=A act=arc_left\n")
    drive(BASE_SPEED, int(BASE_SPEED * 0.5))
    
def arc_right():
    """右弧线：左轮半速，实现大半径右转"""
    uart.write(b"RX cmd=D act=arc_right\n")
    drive(int(BASE_SPEED * 0.5), BASE_SPEED)
    
def back_left():
    """左后弧线：右轮半速反转，实现大半径左后转"""
    uart.write(b"RX cmd=Q act=back_left\n")
    drive(-BASE_SPEED, -int(BASE_SPEED * 0.5))
    
def back_right():
    """右后弧线：左轮半速反转，实现大半径右后转"""
    uart.write(b"RX cmd=E act=back_right\n")
    drive(-int(BASE_SPEED * 0.5), -BASE_SPEED)

# ============================================================
# 初始化 LED 与串口
# ============================================================
led = Pin(25, Pin.OUT)          # 板载 LED（GP25）
led_counter = 0                 # LED 计数器（未使用）
uart = UART(0, baudrate=115200, tx=Pin(16), rx=Pin(17))     # 串口0，115200波特率
last_cmd = time.ticks_ms()      # 记录上一次收到有效指令的时间戳

# ============================================================
# 指令映射表：串口单字节命令 -> 对应动作函数
# ============================================================
VALID_COMMANDS = {
    b'F': forward,          # 直行
    b'B': backward,         # 后退
    b'L': turn_left,        # 原地左转
    b'R': turn_right,       # 原地右转
    b'A': arc_left,         # 左弧线
    b'D': arc_right,        # 右弧线
    b'Q': back_left,        # 左后弧线
    b'E': back_right,       # 右后弧线
    b'S': stop_all,         # 停止
}

# ============================================================
# 看门狗与 LED 闪烁参数
# ============================================================
TIMEOUT_MS = 2000           # 指令超时时间 2000ms（超过则自动刹车）
timed_out = False           # 是否已超时标志
last_led_toggle = time.ticks_ms()       # 上一次 LED 翻转的时间戳

# ============================================================
# 主循环
# ============================================================
try:
    while True:
        # ---------- 串口指令处理 ----------
        if uart.any():          # 如果串口缓冲区有数据
            cmd = uart.read(1)  # 读取 1 字节命令

            # 只有已知命令才刷新看门狗计时
            action = VALID_COMMANDS.get(cmd)
            if action is not None:
                action()                    # 执行对应动作
                last_cmd = time.ticks_ms()  # 刷新看门狗时间戳
                timed_out = False           # 清除超时标志

        # ---------- 看门狗：超时自动刹车 ----------
        if not timed_out and time.ticks_diff(time.ticks_ms(), last_cmd) > TIMEOUT_MS:
            brake_all()                     # 超时后全车短接制动
            timed_out = True                # 标记已超时，避免重复刹车

        # ---------- LED 心跳闪烁 ----------
        now = time.ticks_ms()
        if time.ticks_diff(now, last_led_toggle) >= 500:
            led.toggle()                    # 每 500ms 翻转一次 LED
            last_led_toggle = now

        time.sleep_ms(10)                   # 主循环延时 10ms，降低 CPU 占用

# ============================================================
# 异常处理与资源释放
# ============================================================
except KeyboardInterrupt:
    print("收到中断，正在停止")

finally:
    stop_all()              # 停止所有电机（滑行停止）
    stby.value(0)           # 关闭电机驱动芯片使能（待机）


    for pwm in pwms:
        pwm.deinit()        # 释放 PWM 资源

    uart.deinit()           # 释放串口资源