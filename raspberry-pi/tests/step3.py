from picamera2 import Picamera2
from ultralytics import YOLO
import cv2
import subprocess
import time

# ---------- 初始化 ----------
picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(
    main={"format": "RGB888", "size": (320, 240)}
))
picam2.start()
time.sleep(1)

model = YOLO("/home/pi/yolo26n.onnx")
print("模型加载完成")

# ---------- 启动 FFmpeg 推流 ----------
ffmpeg_cmd = [
    'ffmpeg', '-y',
    '-f', 'rawvideo',
    '-vcodec', 'rawvideo',
    '-s', '320x240',
    '-pix_fmt', 'bgr24',
    '-r', '15',
    '-i', '-',
    '-c:v', 'libx264',
    '-preset', 'ultrafast',
    '-tune', 'zerolatency',
    '-pix_fmt', 'yuv420p',
    '-f', 'rtsp',
    '-rtsp_transport', 'tcp',
    'rtsp://127.0.0.1:8554/yolo'
]
ffmpeg = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
print("FFmpeg 已启动，开始推流...")

# ---------- 主循环 ----------
try:
    while True:
        frame = picam2.capture_array()
        
        # YOLO 推理
        result = model(frame, imgsz=320, verbose=False, conf=0.5)
        
        # 画框（ultralytics 自带）
        annotated = result[0].plot()
        
        # 画 ROI 区域（白色方框）
        cv2.rectangle(annotated, (96, 48), (224, 192), (255, 255, 255), 2)
        
        # 写入 FFmpeg 管道
        ffmpeg.stdin.write(annotated.tobytes())
        
except KeyboardInterrupt:
    print("\n手动停止")
finally:
    ffmpeg.stdin.close()
    ffmpeg.wait()
    picam2.stop()
    print("资源已释放")