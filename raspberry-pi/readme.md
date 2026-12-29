# 树莓派视觉跟车主程序说明（main.py）

本说明针对 `raspberry-pi/main.py` 的运行机制、参数与联调方式；整车接线、指令表与目录总览见根目录 `README.md`。

## 一句话职责
通过 Picamera2 采集画面并用 YOLO ONNX 模型跟踪目标（类别 0），在 ROI 内筛选主目标后经 `scanning` / `tracking` 状态机决策，通过串口向 Pico 发送单字节指令；同时将树莓派发出指令与后台读取的 Pico 回执合并写入 `car_trace.log`，并将画框后的画面写入 FFmpeg 推送至本地 RTSP。

## 默认路径与外部依赖
- **串口设备**：`/dev/serial0`，波特率 `115200`，读超时 `1s`
- **联合日志**：`/home/pi/Project/raspberry-pi/car_trace.log`（行缓冲，时间戳由树莓派统一补齐，精确到毫秒）
- **摄像头**：Picamera2，`RGB888`，分辨率 `320x240`，`FrameRate=8`，启动后预热 `10s`
- **模型文件**：`/home/pi/yolo26n.onnx`（`model.track(..., imgsz=320, persist=True, classes=[0], conf=0.5)`）
- **RTSP 推流**：`ffmpeg` 编码 `libx264`（`ultrafast` / `zerolatency`），输入帧率对齐 `-r 6`，推送至 `rtsp://127.0.0.1:8554/yolo`（TCP）

## 内部结构与函数说明

### 1. 串口与联合日志
- `write_log(source, msg)`：通过内存级互斥锁 `log_lock` 排队写入统一时间戳、左对齐且最少占 4 列宽的 `source`（如 `PI` / `PICO`，超长不截断）与内容；不会在磁盘生成锁文件。
- `send_cmd_logged(cmd, reason)`：在 `uart_lock` 下向 `uart` 写入单字节指令，释放串口锁后再调 `write_log` 记录 `TX`；捕获 `SerialException` 后记录 `TX_ERR`。
- `uart_reader_loop()`：守护线程（`daemon=True`），在主循环外启动一次；受 `stop_event` 控制。检测到 `uart.in_waiting > 0` 时调用 `readline()` 读取以 `\n` 结尾的 Pico 回执并写入同一份日志；正常停机靠 `while not stop_event.is_set():` 条件退出，异常分支则用 `break` 跳出循环。

### 2. 控制映射
- `control_car(x_center)`：带 `0.2s` 冷却（`last_cmd_time`），按归一化水平中心映射 `L`（小于 0.2）、`A`（小于 0.4）、`R`（大于 0.9）、`D`（大于 0.7）、`F`（其余）。

### 3. 候选框筛选与选人
- 仅保留中心点落在 `ROI_X_MIN/MAX`、`ROI_Y_MIN/MAX`（`0.1 ~ 0.9`）内的目标；`scanning` 阶段跳过 `obj_id is None`。
- `tracking` 阶段优先续上 `locked_target_id`，否则选 ROI 内归一化面积最大的目标（无 ID 时记为 `-1`）。

### 4. 状态机
- `scanning`：发现目标后更新 `locked_target_id`、记录 `target_enter_time`、切 `tracking` 并先发 `S`；无目标时按 `scan_interval` 点动 `lost_direction`、`sleep(0.4)` 后发 `S`。
- `tracking`：有目标时刷新 `locked_target_id` 与 `last_known_x`，满 `lock_delay` 调用 `control_car`，未满则发 `S`；丢失时按 `last_known_x > 0.5` 决定 `R`/`L`，清空 `locked_target_id` 切回 `scanning`，点动 `sleep(0.2)` 后发 `S` 并重置 `last_scan_time`。

### 5. 可视化、推流与清理
- 主循环末尾在 `result[0].plot()` 上画白色 ROI 矩形并写入 `ffmpeg.stdin`；遇到 `BrokenPipeError` 会重启 `ffmpeg` 子进程。
- `finally` 按 `stop_event.set()` → 短暂等待（视情况 `join` 读线程）→ 判空关闭 `ffmpeg` → 停止 `picam2` → 加锁关闭 `uart` → 最后加锁关闭 `log_file` 的顺序释放资源（收尾日志须在 `log_file.close()` 之前写完）。

## 并发与锁速查
| 对象 | 级别 | 保护范围 | 设计要点 |
|---|---|---|---|
| `MainThread` | 线程 | 抓帧、推理、状态机、`TX` 日志 | 显式 `Thread` 构造中不可见 |
| `uart_reader_loop` | 线程 | 轮询串口、`PICO` 日志 | `daemon=True` 兜底回收，避免与主循环抢写日志 |
| `uart_lock` | 内存锁 | 仅包 `uart.write(...)` | 不包阻塞读，防止卡死主线程发码 |
| `log_lock` | 内存锁 | `write_log()` 内 `log_file.write(...)` | 防止 `TX` 与 `RX` 拼成半截 |

## 关键参数表
| 参数 / 逻辑 | 当前值 | 调参影响 |
|---|---|---|
| `ROI_X_MIN/MAX`, `ROI_Y_MIN/MAX` | `0.1 ~ 0.9` | 放宽不易丢人但易混入路人；`ROI_X_MAX=0.9` 会挡住 `x_center > 0.9` 的分支 |
| `lock_delay` | `1.0s` | 锁定后等待稳定时长，越大越稳但起动慢 |
| `scan_interval` | `1.5s` | 无目标时的点动旋转间隔 |
| `control_car` 冷却时间 | `0.2s` | 控制指令最小间隔，降低串口拥堵 |
| `ffmpeg -r` | `6` | 对齐实际循环帧率以减少时间戳抖动 |

