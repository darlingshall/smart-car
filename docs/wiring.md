# 硬件接线

## 树莓派 ↔ Pico（UART）

| 树莓派 | Pico | 说明 |
|---|---|---|
| GPIO14 (TXD) | GP17 (RX) | 树莓派发 → Pico 收 |
| GPIO15 (RXD) | GP16 (TX) | Pico 发 → 树莓派收 |
| GND | GND | 必须共地 |

注意：TX/RX 要交叉接；两边都是 3.3V 电平，直连安全。

## Pico ↔ TB6612 ↔ 马达

| Pico | TB6612 | 说明 |
|---|---|---|
| GP 6 | AIN1 | 右前电机方向 |
| GP 7 | AIN2 | 右前电机方向 |
| GP 2 | PWMA | 右前电机 PWM |
| GP 8 | BIN1 | 左后电机方向 |
| GP 9 | BIN2 | 左后电机方向 |
| GP 3 | PWMB | 左后电机 PWM |
| GP10 | CIN1 | 右后电机方向 |
| GP11 | CIN2 | 右后电机方向 |
| GP 4 | PWMC | 右后电机 PWM |
| GP12 | DIN1 | 左前电机方向 |
| GP13 | DIN2 | 左前电机方向 |
| GP 5 | PWMD | 左前电机 PWM |
| GP 0 | STBY | 左电机方向   |
| VSYS | 5V   | 为pico供电   |
| GND  | GND  | 共地 .       |
| 3V3  | 3V3  | 为TB6612逻辑侧供电 |
