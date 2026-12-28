# ============================================================
# 导入所需库
# ============================================================
from picamera2 import Picamera2     # 树莓派摄像头库
from ultralytics import YOLO        # YOLO 目标检测/跟踪模型
import cv2                          # OpenCV 图像处理
import subprocess                   # 用于启动 FFmpeg 推流子进程
import serial                       # 串口通信（与下位机/单片机通信）
import time                         # 时间相关操作
import datetime
import threading

# ============================================================
# 初始化串口
# ============================================================
uart = serial.Serial('/dev/serial0', 115200, timeout=1)     # 打开树莓派串口0，波特率115200
print("串口已打开")

LOG_PATH = "/home/pi/Project/raspberry-pi/car_trace.log"
log_lock = threading.Lock()
log_file = open(LOG_PATH, "a", buffering=1, encoding="utf-8")  # 行缓冲，尽量少丢日志
stop_event = threading.Event()
uart_lock = threading.Lock()

def write_log(source: str, msg: str):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    line = f"{ts} | {source:<4} | {msg}\n"
    with log_lock:
        log_file.write(line)

def send_cmd_logged(cmd: bytes, reason: str = ""):
    try:
        with uart_lock:
            uart.write(cmd)
        write_log("PI", f"TX cmd={cmd.decode(errors='replace')} {reason}".strip())
    except serial.SerialException as e:
        write_log("PI", f"TX_ERR cmd={cmd} err={e}")
def uart_reader_loop():
    while not stop_event.is_set():
        try:
            # 仅在有可读字节时再读，避免长期占用串口或卡住退出
            if uart.in_waiting > 0:
                raw = uart.readline()
                if raw:
                    text = raw.decode("utf-8", errors="replace").strip()
                    if text:
                        write_log("PICO", text)
            else:
                time.sleep(0.02)
        except serial.SerialException:
            break
        except Exception as e:
            if not stop_event.is_set():
                write_log("PI", f"RX_ERR {e}")
            break

threading.Thread(target=uart_reader_loop, daemon=True).start()

# ============================================================
# 初始化摄像头
# ============================================================
picam2 = Picamera2()
# 配置预览模式：RGB888格式，分辨率320x240，帧率8fps
picam2.configure(picam2.create_preview_configuration(
    main={"format": "RGB888", "size": (320, 240)},
    controls={"FrameRate": 8}
))
picam2.start()          # 启动摄像头
time.sleep(10)          # 等待摄像头稳定（预热）
print("摄像头已启动")

# ============================================================
# 加载 YOLO 模型
# ============================================================
model = YOLO("/home/pi/yolo26n.onnx")       # 加载 ONNX 格式的 YOLO 模型
print("模型已加载")

# ============================================================
# 配置 FFmpeg 推流命令
# 将处理后的帧通过管道输入 FFmpeg，编码为 H.264 并推送到本地 RTSP 服务
# ============================================================
ffmpeg_cmd = [
    'ffmpeg', '-y',                             # 覆盖输出文件
    '-f', 'rawvideo', '-vcodec', 'rawvideo',    # 输入为原始视频帧
    '-s', '320x240', '-pix_fmt', 'bgr24', '-r', '6',   # 输入尺寸、像素格式、帧率
    '-i', '-',                                  # 从标准输入(stdin)读取
    '-c:v', 'libx264', '-preset', 'ultrafast',  # H.264 编码，超快预设
    '-tune', 'zerolatency', '-pix_fmt', 'yuv420p',  # 零延迟调优，输出像素格式
    '-f', 'rtsp', '-rtsp_transport', 'tcp',     # 输出 RTSP 流，TCP 传输
    'rtsp://127.0.0.1:8554/yolo'                # 推流地址（本地 MediaMTX 等 RTSP 服务器）
]
ffmpeg = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, bufsize=0)     # 启动 FFmpeg 子进程
print("推流已启动")

# ============================================================
# 小车控制函数
# 根据目标在画面中的水平中心位置 x_center（归一化 0~1）发送对应指令
# 指令含义：L=原地逆时针旋转, A=左拐, R=原地顺时针旋转, D=右拐, F=直行, S=停止
# ============================================================
last_cmd_time = 0           # 上一次发送指令的时间戳（用于限频）
def control_car(x_center):
    global last_cmd_time
    now = time.time()
    if now - last_cmd_time < 0.2:       # 指令发送间隔至少 0.2 秒，避免串口拥堵
        return
    if x_center < 0.2:                  # 目标在画面最左侧
        send_cmd_logged(b"L", "原地逆时针旋转")
        # uart.write(b"L"); print("原地逆时针旋转")
    elif x_center < 0.4:                # 目标在画面偏左
        send_cmd_logged(b"A", "左拐")
        # uart.write(b"A"); print("左拐")
    elif x_center > 0.9:                # 目标在画面最右侧
        send_cmd_logged(b"R", "原地顺时针旋转")
        # uart.write(b"R"); print("原地顺时针旋转")
    elif x_center > 0.7:                # 目标在画面偏右
        send_cmd_logged(b"D", "右拐")
        # uart.write(b"D"); print("右拐")
    else:                               # 目标在画面中间区域
        send_cmd_logged(b"F", "直行")
        # uart.write(b"F"); print("直行")
    last_cmd_time = now

# ============================================================
# 状态机参数
# ============================================================
ROI_X_MIN, ROI_Y_MIN = 0.1, 0.1         # 感兴趣区域（ROI）左上角归一化坐标
ROI_X_MAX, ROI_Y_MAX = 0.9, 0.9         # ROI 右下角归一化坐标

state = "scanning"                   # 初始状态：扫描（寻找目标）
locked_target_id = None              # 当前锁定的目标 ID
target_enter_time = 0                # 目标进入锁定状态的时间戳
lock_delay = 1.0                     # 锁定后等待 1 秒再开始控制（避免抖动）
last_scan_time = 0                   # 上次扫描动作的时间戳
scan_interval = 1.5                  # 扫描间隔 1.5 秒

last_known_x = 0.5                   # 目标丢失前最后一次已知的水平位置（默认居中）
lost_direction = b"L"                # 目标丢失后的扫描方向（默认逆时针）

print("系统启动，开始运行...")

# ============================================================
# 主循环
# ============================================================
try:
    while True:
        # 从摄像头捕获一帧图像
        frame = picam2.capture_array()
        h, w = frame.shape[:2]      # 获取图像高、宽

        # 使用 YOLO 进行跟踪推理
        # imgsz=320: 输入尺寸; persist=True: 保持跟踪ID; classes=[0]: 只检测类别0
        # verbose=False: 不打印日志; conf=0.5: 置信度阈值
        result = model.track(frame, imgsz=320, persist=True,
                     classes=[0], verbose=False, conf=0.5
                     )

        # 判断是否有检测结果
        has_det = (result[0].boxes is not None
                   and len(result[0].boxes) > 0
                   )

        # 收集 ROI 内所有候选目标：(norm_id, x_center, area)
        candidates = []  

        if has_det:
            boxes = result[0].boxes
            ids = boxes.id.int().cpu().tolist() if boxes.id is not None else [None] * len(boxes)
            xyxyn = boxes.xyxyn.cpu().tolist()
            for i, obj_id in enumerate(ids):
                if state == "scanning" and obj_id is None:
                    continue
                x1_n, y1_n, x2_n, y2_n = xyxyn[i]
                x_center, y_center = (x1_n + x2_n) / 2, (y1_n + y2_n) / 2
                if ROI_X_MIN <= x_center <= ROI_X_MAX and ROI_Y_MIN <= y_center <= ROI_Y_MAX:
                    norm_id = obj_id if obj_id is not None else -1
                    area = max(0.0, (x2_n - x1_n) * (y2_n - y1_n))
                    candidates.append((norm_id, x_center, area))

        # 按优先级挑出当前帧目标：tracking 优先续旧 ID，否则选 ROI 内面积最大者
        current_target_id = None
        current_x_center = None

        if candidates:
            # 1. 跟踪状态下优先续上已锁定的 ID
            if state == "tracking" and locked_target_id is not None:
                for obj_id, x_center, _ in candidates:
                    if obj_id == locked_target_id:
                        current_target_id = obj_id
                        current_x_center = x_center
                        break

            # 2. 扫描状态，或锁定 ID 没出现时，选框面积最大的目标
            if current_target_id is None:
                best_id, best_x, _ = max(candidates, key=lambda item: item[2])
                current_target_id = best_id
                current_x_center = best_x


        now = time.time()

        # ---------- 状态机处理 ----------
        if state == "scanning":
            # 扫描状态：寻找目标
            if current_target_id is not None:
                # 发现目标，锁定并进入跟踪状态
                locked_target_id = current_target_id
                target_enter_time = now
                state = "tracking"
                send_cmd_logged(b"S", f"发现目标 ID={locked_target_id}，锁定中...")
                # uart.write(b"S")        # 发送停止指令，先稳住
                print(f"发现目标 ID={locked_target_id}，锁定中...")
            else:
                # 未发现目标，按扫描间隔原地旋转扫描
                if now - last_scan_time > scan_interval:
                    send_cmd_logged(lost_direction, f"扫描中...原地{'逆时针旋转' if lost_direction == b'L' else '顺时针旋转'}")
                    # uart.write(lost_direction)
                    time.sleep(0.4)
                    send_cmd_logged(b"S", "扫描阶段……原地旋转特定角度后停下观察……")
                    # uart.write(b"S")        # 旋转后停止
                    last_scan_time = now
                    print(f"扫描中...原地{'逆时针旋转' if lost_direction == b'L' else '顺时针旋转'}")

        elif state == "tracking":
            # 跟踪状态：持续跟踪已锁定目标
            if  current_target_id is not None:
                # 目标仍在 ROI 内（或原目标无ID但当前有目标）
                locked_target_id = current_target_id
                last_known_x = current_x_center
                if now - target_enter_time >= lock_delay:
                    # 锁定稳定后，根据目标位置控制小车
                    control_car(current_x_center)
                else:
                    # 锁定初期先停止，等待稳定
                    send_cmd_logged(b"S", "锁定初期先停止，等待稳定")
                    # uart.write(b"S")
            else:
                # 目标丢失
                # 根据目标最后出现的位置决定扫描方向
                if last_known_x > 0.5:      
                    lost_direction = b"R"       # 目标在右侧丢失，向右扫描
                else:
                    lost_direction = b"L"       # 目标在左侧丢失，向左扫描
                locked_target_id = None
                state = "scanning"
                send_cmd_logged(lost_direction, "目标丢失，回到扫描")
                # uart.write(lost_direction)
                time.sleep(0.2)                 # 轻轻点一下，别转过头
                send_cmd_logged(b"S", "目标丢失，在目标消失方向上原地旋转后停下来等下一帧看人还在不在")
                # uart.write(b"S")                # 停下来等下一帧看人还在不在
                last_scan_time = now            # 重置扫描计时，防止紧接着再转一次
                print("目标丢失，回到扫描")

        # ---------- 可视化：画检测框 + ROI 区域 ----------
        annotated = result[0].plot()                        # 在帧上绘制 YOLO 检测框
        x1 = int(ROI_X_MIN * w); y1 = int(ROI_Y_MIN * h)    # ROI 左上角像素坐标
        x2 = int(ROI_X_MAX * w); y2 = int(ROI_Y_MAX * h)    # ROI 右下角像素坐标
        cv2.rectangle(annotated, (x1, y1), (x2, y2), (255, 255, 255), 2)    # 画白色 ROI 矩形

        # ---------- 推流 ----------
        try:
            ffmpeg.stdin.write(annotated.tobytes())     # 将处理后的帧写入 FFmpeg 管道
        except BrokenPipeError:
            # FFmpeg 管道断开时尝试重启推流
            print("FFmpeg 管道断开，尝试重启推流……")
            ffmpeg.wait()
            ffmpeg = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, bufsize=0)    
        
# ============================================================
# 异常处理与资源释放
# ============================================================
finally:
    stop_event.set()
    time.sleep(0.05)  # 给读线程一点时间退出循环
    try:
        ffmpeg.stdin.close()
        ffmpeg.wait()
    except Exception:
        pass
    try:
        picam2.stop()
    except Exception:
        pass
    try:
        with uart_lock:
            uart.close()
    except Exception:
        pass
    with log_lock:
        try:
            log_file.close()
        except Exception:
            pass
    print("所有资源已释放")
