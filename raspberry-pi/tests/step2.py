from picamera2 import Picamera2
from ultralytics import YOLO
import time

picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(
    main={"format": "RGB888", "size": (320, 240)}
))
picam2.start()
time.sleep(1)

model = YOLO("/home/pi/yolo26n.onnx")
print("模型加载完成，开始检测...")

for i in range(20):
    frame = picam2.capture_array()
    result = model(frame, imgsz=320, verbose=False, conf=0.5)
    
    boxes = result[0].boxes
    if boxes is not None and len(boxes) > 0:
        for box in boxes:
            cls = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            print(f"帧{i}: 类别={cls} 置信度={conf:.2f} 坐标=({x1:.0f},{y1:.0f},{x2:.0f},{y2:.0f})")
    else:
        print(f"帧{i}: 没检测到东西")
    
    time.sleep(0.3)

picam2.stop()
print("完成")