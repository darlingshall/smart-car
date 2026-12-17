import cv2
import numpy as np
from picamera2 import Picamera2
from ultralytics import YOLO
import subprocess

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

print("开始 YOLO 推理并 RTSP 推流...")
try:
    while True:
        # 逐帧抓取画面
        frame = picam2.capture_array()
        # OpenCV 默认是 BGR，picamera2 抓出来可能是 RGB，需要转换
        #frame = cv2.cvtColor(frame, cv2.COLOR_RGBA2BGR)
        
        # YOLO 推理
        results = model(frame, imgsz=320)
        
        # 获取画好框的画面
        annotated_frame = results[0].plot()
        
        # 将画好框的画面写入 FFmpeg 管道
        ffmpeg_process.stdin.write(annotated_frame.tobytes())
        
except KeyboardInterrupt:
    print("停止推流。")
finally:
    ffmpeg_process.stdin.close()
    ffmpeg_process.wait()