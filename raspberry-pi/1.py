import cv2
import time
from picamera2 import Picamera2

# 1. 初始化摄像头
picam2 = Picamera2()
# 配置预览分辨率，640x480 比较适合后续喂给 YOLO
picam2.configure(picam2.create_preview_configuration(main={"format": 'XRGB8888', "size": (640, 480)}))
picam2.start()

print("摄像头已启动，等待传感器曝光...")
time.sleep(2)  # 等待自动白平衡和曝光稳定

try:
    while True:
        # 2. 抓取一帧画面（这里替代了 cap.read()）
        frame = picam2.capture_array()
        
        # 3. 显示画面
        cv2.imshow('CSI Camera Test', frame)
        
        # 按下 'q' 键退出
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
finally:
    # 4. 释放资源
    picam2.stop()
    cv2.destroyAllWindows()