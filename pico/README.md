# Pico 端说明

本目录存放 Pico（RP2040）端 MicroPython 代码，主程序为 `main.py`。

## 1. 烧录 MicroPython 固件（首次或重刷时）

1. 按住 Pico 上的 `BOOTSEL` 键，同时用 USB 线接到电脑/树莓派
2. 松手后会出现 U 盘 `RPI-RP2`
3. 下载对应 Pico 型号的 MicroPython `.uf2` 固件，拖进这个 U 盘
4. Pico 自动重启，固件烧录完成

## 2. 通过 Thonny 上传代码

1. 用 USB 线把 Pico 接到电脑或树莓派
2. 打开 Thonny，右下角解释器选择 **MicroPython (Raspberry Pi Pico)**
3. 在 Thonny 中打开本地的 `pico/main.py`
4. 选择 **文件 → 另存为 → Raspberry Pi Pico**，保存为 `main.py`

Pico 上电后会自动运行根目录下的 `main.py`。

## 3. 运行说明

上传完成后，Pico 等待树莓派通过 UART 发送控制指令。串口协议和引脚接线见仓库根目录的 `docs/` 文档。
