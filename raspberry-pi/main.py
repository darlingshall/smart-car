from picamera2 import Picamera2
from ultralytics import YOLO
import cv2
import subprocess
import serial
import time

# ---------- 初始化 ----------
uart = serial.Serial('/dev/serial0', 115200, timeout=1)
print("串口已打开")

picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(
    main={"format": "RGB888", "size": (320, 240)},
    controls={"FrameRate": 8}
))
picam2.start()
time.sleep(10)
print("摄像头已启动")

model = YOLO("/home/pi/yolo26n.onnx")
print("模型已加载")

# ---------- FFmpeg 推流 ----------
ffmpeg_cmd = [
    'ffmpeg', '-y',
    '-f', 'rawvideo', '-vcodec', 'rawvideo',
    '-s', '320x240', '-pix_fmt', 'bgr24', '-r', '10',
    '-i', '-',
    '-c:v', 'libx264', '-preset', 'ultrafast',
    '-tune', 'zerolatency', '-pix_fmt', 'yuv420p',
    '-f', 'rtsp', '-rtsp_transport', 'tcp',
    'rtsp://127.0.0.1:8554/yolo'
]
ffmpeg = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, bufsize=0)
print("推流已启动")

# ---------- 控制函数 ----------
last_cmd_time = 0
def control_car(x_center):
    global last_cmd_time
    now = time.time()
    if now - last_cmd_time < 0.2:
        return
    # 发送前清空缓冲区，丢弃积压的旧指令
    if x_center < 0.2:
        uart.write(b"L"); print("原地逆时针旋转")
    elif x_center < 0.4:
        uart.write(b"A"); print("左拐")
    elif x_center > 0.9:
        uart.write(b"R"); print("原地顺时针旋转")
    elif x_center > 0.7:
        uart.write(b"D"); print("右拐")
    else:
        uart.write(b"F"); print("直行")
    last_cmd_time = now

# ---------- 状态机参数 ----------
ROI_X_MIN, ROI_Y_MIN = 0.1, 0.1
ROI_X_MAX, ROI_Y_MAX = 0.9, 0.9

state = "scanning"
locked_target_id = None
target_enter_time = 0
lock_delay = 1.0
last_scan_time = 0
scan_interval = 1.5

last_known_x = 0.5
lost_direction = b"L"

print("系统启动，开始运行...")

# ---------- 主循环 ----------
try:
    while True:
        frame = picam2.capture_array()
        h, w = frame.shape[:2]

        # YOLO 推理
        result = model.track(frame, imgsz=320, persist=True,
                     classes=[0], verbose=False, conf=0.5
                     )

        # 解析检测
        current_target_id = None
        current_x_center = None

        has_det = (result[0].boxes is not None
                   and len(result[0].boxes) > 0
                   )

        if has_det:
            boxes = result[0].boxes
            ids = boxes.id.int().cpu().tolist() if boxes.id is not None else [None] * len(boxes)
            for i, obj_id in enumerate(ids):
                x1_n, y1_n, x2_n, y2_n = boxes.xyxyn[i].cpu().tolist()
                x_center, y_center = (x1_n + x2_n) / 2, (y1_n + y2_n) / 2
                if ROI_X_MIN <= x_center <= ROI_X_MAX and ROI_Y_MIN <= y_center <= ROI_Y_MAX:
                    current_target_id = obj_id if obj_id is not None else -1
                    current_x_center = x_center
                    break

        now = time.time()

        # 状态机
        if state == "scanning":
            if current_target_id is not None:
                locked_target_id = current_target_id
                target_enter_time = now
                state = "tracking"
                uart.write(b"S")
                print(f"发现目标 ID={locked_target_id}，锁定中...")
            else:
                if now - last_scan_time > scan_interval:
                    uart.write(lost_direction)
                    time.sleep(0.5)
                    uart.write(b"S")
                    last_scan_time = now
                    print(f"扫描中...原地{'顺时针旋转' if lost_direction == b'L' else '逆时针旋转'}")

        elif state == "tracking":
            if current_target_id == locked_target_id or (locked_target_id == -1 and current_target_id is not None):
                last_known_x = current_x_center
                if now - target_enter_time >= lock_delay:
                    control_car(current_x_center)
                else:
                    uart.write(b"S")
            else:
                if last_known_x > 0.5:
                    lost_direction = b"R"
                else:
                    lost_direction = b"L"
                locked_target_id = None
                state = "scanning"
                uart.write(b"D")
                print("目标丢失，回到扫描")

        # 画框 + ROI
        annotated = result[0].plot()
        x1 = int(ROI_X_MIN * w); y1 = int(ROI_Y_MIN * h)
        x2 = int(ROI_X_MAX * w); y2 = int(ROI_Y_MAX * h)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), (255, 255, 255), 2)

        # 推流
        try:
            ffmpeg.stdin.write(annotated.tobytes())
        except BrokenPipeError:
            print("FFmpeg 管道断开，尝试重启推流……")
            ffmpeg.wait()
            ffmpeg = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, bufsize=0)       

except KeyboardInterrupt:
    print("\n手动停止")
finally:
    try:
        ffmpeg.stdin.close()
        ffmpeg.wait()
    except:
        pass
    picam2.stop()
    uart.close()
    print("所有资源已释放")