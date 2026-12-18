import cv2
import numpy as np
from picamera2 import Picamera2
from ultralytics import YOLO
import subprocess, serial, time

uart = serial.Serial('/dev/serial0', 115200, timeout=1)


# 1. 初始化 YOLO 模型 (请确保 yolov8n.pt 在当前目录下)
model = YOLO("/home/pi/yolo26n.onnx")

# 2. 初始化树莓派摄像头
picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(main={"format": 'RGB888', "size": (320, 240)}))
picam2.start()

# 3. 启动 FFmpeg 进程，将画好框的画面通过 RTSP 推流
# 这里我们使用 FFmpeg 来接收 OpenCV 的帧并推流
ffmpeg_command = [
    'ffmpeg',
    '-y',
    '-f', 'rawvideo',
    '-vcodec', 'rawvideo',
    '-s', '320x240',  # 分辨率，需与摄像头一致
    '-pix_fmt', 'bgr24',
    '-i', '-',        # 从管道读取输入
    #'-c:v', 'libx264', # 使用 H.264 编码
    '-c:v', 'h264_v4l2m2m',
    '-r', '10',
    '-preset', 'ultrafast',
    '-tune', 'zerolatency',
    '-f', 'rtsp',
    'rtsp://127.0.0.1:8554/yolo' # 推流到本地的 RTSP 服务器
]
ffmpeg_process = subprocess.Popen(ffmpeg_command, stdin=subprocess.PIPE)

def control_car(x_center):
    # 1. 先判断最极端的：严重偏左 (< 0.3)
    if x_center < 0.3:
        uart.write(b"L")
        print("动作：原地逆时针旋转")
        
    # 2. 再判断温和的：轻微偏左 (0.3 ~ 0.4)
    elif x_center < 0.4:  # 这里不需要写 >= 0.3，因为上面已经排除了 < 0.3
        uart.write(b"A")
        print("动作：左拐")
        
    # 3. 判断最极端的：严重偏右 (> 0.7)
    elif x_center > 0.7:
        uart.write(b"R")
        print("动作：原地顺时针旋转")
        
    # 4. 再判断温和的：轻微偏右 (0.6 ~ 0.7)
    elif x_center > 0.6:  # 同理，不需要写 <= 0.7
        uart.write(b"D")
        print("动作：右拐")
        
    # 5. 剩下的就是死区 (0.4 ~ 0.6)
    else:
        uart.write(b"F")
        print("动作：直行/停止")

roi_x1, roi_y1 = 0.3, 0.2
roi_x2, roi_y2 = 0.7, 0.8

print("开始 YOLO 推理并 RTSP 推流...")
try:
    while True:
        # 逐帧抓取画面
        frame = picam2.capture_array()

        h, w = frame.shape[:2]
        # OpenCV 默认是 BGR，picamera2 抓出来可能是 RGB，需要转换
        #frame = cv2.cvtColor(frame, cv2.COLOR_RGBA2BGR)
        
        # YOLO 推理
        result = model.track(frame, imgsz=320, persist=True,
                               classes=[0], verbose=False, conf=0.5,
                               track_buffer=60, match_thresh=0.7)
        has_det = (
            result[0].boxes is not None
            and len(result[0].boxes) > 0 
            and result[0].boxes.id is not None
            )
        if has_det:
            boxes = result[0].boxes
            cls_id = boxes.cls.int().cpu().tolist()
            confs = boxes.conf.cpu().tolist()
            ids = boxes.id.int().cpu().tolist()
            for i, (cls, conf, id) in enumetrate(zip(cls_id, confs, ids)):
                x_cn, y_cn, h_n, w_n = boxes.xyxyn[i].cpu().tolist()
                control_car(x_cn)


        x1, y1 = int(roi_x1 * w), int(roi_y1 * h)
        x2, y2 = int(roi_x2 * w), int(roi_y2 * h)
        # 获取画好框的画面
        annotated_frame = result[0].plot()

        annotated_frame = cv2.rectangle(annotated_frame, (x1, y1), (x2, y2))
        
        # 将画好框的画面写入 FFmpeg 管道
        ffmpeg_process.stdin.write(annotated_frame.tobytes())
        
except KeyboardInterrupt:
    print("停止推流。")
finally:
    ffmpeg_process.stdin.close()
    ffmpeg_process.wait()