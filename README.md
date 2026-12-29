# Smart Car

基于 **树莓派 + Pico + 双 TB6612 + 4 马达** 的视觉推理智能小车项目。

树莓派负责 YOLO 推理与决策，通过 UART 串口向 Pico 发送控制指令；Pico 解析指令后控制双 TB6612 驱动模块，驱动 4 个马达。

## 系统架构

```mermaid
flowchart LR
    subgraph PI["树莓派 (Raspberry Pi)"]
        A[摄像头/视觉输入] --> B[YOLO 推理程序]
        B --> C[UART 发送指令]
    end

    subgraph PICO["Pico (RP2040)"]
        D[UART 接收/解析] --> E[四轮运动控制]
        E --> F1[GPIO/PWM 组1]
        E --> F2[GPIO/PWM 组2]
    end

    subgraph TB["双 TB6612 驱动模块"]
        T1[TB6612 芯片 #1]
        T2[TB6612 芯片 #2]
    end

    subgraph MOTOR["4 个马达"]
        M1[马达 1]
        M2[马达 2]
        M3[马达 3]
        M4[马达 4]
    end

    C -- UART 115200<br/>TX/RX 交叉 + 共地 --> D
    F1 --> T1
    F2 --> T2
    T1 --> M1
    T1 --> M2
    T2 --> M3
    T2 --> M4
```

## 目录结构

```text
smart-car/
├── README.md
├── .gitignore
├── docs/
│   ├── architecture.md     # 系统架构说明
│   ├── wiring.md           # 接线说明
│   ├── uart-protocol.md    # 串口协议与指令表
│   └── changelog.md        # 版本记录
├── raspberry-pi/           # 树莓派端代码
│   ├── tests/
│       ├── step1.py
│       ├── step2.py
│       ├── step3.py
│       ├── step4.py
│       └── test_uart_motor.py
│   ├── 1.py
│   ├── main.py             # 主程序
│   ├── readme.md           # main.py说明文档
│   ├── yolo_26
│   ├── car_trace.log       # 日志文件
│   ├── test_pico.py        # 串口测试脚本
│   └── requirements.txt
└── pico/                   # Pico 端代码
    └── main.py
```

## 串口指令

| 指令 | 含义 | 车体表现 |
|---|---|---|
| F | 前进 | 直行向前 |
| B | 后退 | 直行向后 |
| L | 原地左转 | 原地逆时针旋转 |
| R | 原地右转 | 原地顺时针旋转 |
| A | 前进左拐 | 前进中左拐 |
| D | 前进右拐 | 前进中右拐 |
| Q | 倒退左拐 | 后退中左拐 |
| E | 倒退右拐 | 后退中右拐 |
| S | 停止 | 停止运动 |

串口参数：`115200, 8N1`

## 硬件连接

- 树莓派 ↔ Pico：UART（TX/RX 交叉、共地）
- Pico ↔ 双 TB6612：
  - TB6612 5V → Pico VSYS（给 Pico 供电）
  - Pico 3V3(OUT) → TB6612 3V3/VCC（逻辑供电）
  - TB6612 GND ↔ Pico GND（共地，1 根）
- 双 TB6612（2 个芯片）→ 4 个马达

详细接线见：[docs/wiring.md](docs/wiring.md)

## 快速开始

### 树莓派端

```bash
cd raspberry-pi
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. 先做串口/电机链路测试（建议先架空或确认安全）
python tests/test_uart_motor.py

# 2. 启动视觉跟车主程序（需提前准备好 ONNX 模型与串口接线）
python main.py
```

### Pico 端

1. 首次使用先烧录 MicroPython 固件（BOOTSEL + `.uf2`）
2. 用 USB 线连接 Pico 与电脑/树莓派，打开 Thonny，选择 MicroPython (Raspberry Pi Pico) 解释器
3. 在 Thonny 中打开本地 `pico/main.py`，另存到 Pico 的 `main.py`
4. Pico 上电自动运行 `main.py`，等待树莓派 UART 指令

## 文档

- [系统架构](docs/architecture.md)
- [硬件接线](docs/wiring.md)
- [串口协议](docs/uart-protocol.md)
- [版本记录](docs/changelog.md)
