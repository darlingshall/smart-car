from picamera2 import Picamera2
import time

picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(
    main={"format": "RGB888", "size": (320, 240)}
))
picam2.start()
time.sleep(1)

for i in range(5):
    frame = picam2.capture_array()
    print(f"第 {i+1} 帧，形状：{frame.shape}")
    time.sleep(0.5)

picam2.stop()
print("完成")