# Textile Defect Detection System

Real-time textile defect detection using YOLO on Raspberry Pi 4 with LCD display and buzzer alerts.

**Model**: [Final.pt](https://github.com/ZiiZ00/YO.git) - Trained for textile defect detection

## 🎯 Features

- **Real-time Detection**: YOLO model detects textile defects in real-time
- **Buzzer Alerts**: Buzzer turns ON when defect detected (>=threshold), OFF when clear
- **LCD Display**: Shows defect type, confidence level, and count on I2C LCD
- **Web Interface**: Monitor and control via browser at `http://<pi-ip>:5000`
- **Adjustable Threshold**: Change confidence threshold (50-95%) via web interface
- **Pi Camera Support**: Optimized for Raspberry Pi Camera Module
- **Performance Optimized**: Frame skipping, threading, and ONNX support

## 🔧 Hardware Requirements

- Raspberry Pi 4 Model B (4GB+ RAM recommended)
- Pi Camera Module (v2 or HQ Camera)
- I2C LCD Display (16x2, address 0x27 or 0x3F)
- Active Buzzer (3.3V/5V compatible)
- Power Supply (5V 3A)

## 📌 Wiring Diagram

### Buzzer (GPIO17)
| Buzzer Pin | Raspberry Pi |
|------------|--------------|
| VCC        | 5V (Pin 2/4) |
| GND        | GND (Pin 6)  |
| Signal     | GPIO17 (Pin 11) |

### LCD I2C Display (16x2)
| LCD Pin | Raspberry Pi |
|---------|--------------|
| VCC     | 5V (Pin 2/4) |
| GND     | GND (Pin 6)  |
| SDA     | GPIO2 (Pin 3) |
| SCL     | GPIO3 (Pin 5) |

### Pi Camera
- Connect to the CSI (Camera Serial Interface) port

```
Raspberry Pi GPIO Layout:
                    ┌─────────────────┐
       3.3V Power → │ 1           2   │ ← 5V Power (LCD VCC, Buzzer VCC)
   I2C SDA (LCD) → │ 3 (GPIO2)   4   │ ← 5V Power
   I2C SCL (LCD) → │ 5 (GPIO3)   6   │ ← Ground (LCD GND, Buzzer GND)
                   │ 7          8   │
                   │ 9          10  │
   Buzzer Signal → │ 11 (GPIO17) 12  │
                   │ ...        ...  │
                   └─────────────────┘
```

## 🚀 Quick Start

### 1. Clone and Setup

```bash
# Clone the repository
git clone https://github.com/ZiiZ00/YO.git
cd YO

# Copy all project files to your Pi

# Run setup script
chmod +x setup.sh
./setup.sh

# Reboot (required for camera/I2C)
sudo reboot
```

### 2. Download Model

```bash
# The model should be automatically downloaded, but if not:
mkdir -p models
# Copy Final.pt to models/Final.pt
```

### 3. Run Detection

```bash
# Activate virtual environment
source venv/bin/activate

# Run the detector
python main.py

# Or use the run script
./run_detector.sh
```

### 4. Access Web Interface

Open in browser: `http://<raspberry-pi-ip>:5000`

## 📁 Project Structure

```
textile-defect-detection/
├── main.py                  # Main application with Flask web server
├── setup.sh                 # Auto-installation script
├── run_detector.sh          # Run script
├── requirements.txt         # Python dependencies
├── test_buzzer.py          # Buzzer test script
├── test_lcd.py             # LCD test script
├── config/
│   └── config.yaml         # Configuration file
├── models/
│   └── Final.pt            # YOLO model (from ZiiZ00/YO)
├── src/
│   ├── __init__.py
│   ├── detector.py         # YOLO detection module
│   └── alerts.py           # Buzzer and LCD control
├── templates/
│   └── index.html          # Web interface (embedded in main.py)
├── logs/
│   └── .gitkeep
└── output/
    └── .gitkeep
```

## ⚙️ Configuration

Edit `config/config.yaml`:

```yaml
# Model settings
model:
  path: "models/Final.pt"
  confidence_threshold: 0.70  # Default 70%

# Alert settings
alerts:
  enabled: true
  min_confidence: 0.70
  gpio:
    pin: 17  # Buzzer on GPIO17

# LCD settings
lcd:
  address: 0x27  # or 0x3F
  cols: 16
  rows: 2

# Server settings
server:
  port: 5000
```

## 🧪 Testing Hardware

### Test Buzzer
```bash
python test_buzzer.py
```
You should hear 3 beeps followed by a 2-second continuous tone.

### Test LCD
```bash
python test_lcd.py
```
The LCD should display test messages.

### Test I2C Devices
```bash
i2cdetect -y 1
```
You should see your LCD address (0x27 or 0x3F).

## 🎮 Web Interface Features

- **Live Video Feed**: Real-time camera with detection boxes
- **Buzzer Status**: Visual indicator when buzzer is ON/OFF
- **LCD Mirror**: Shows what's displayed on the physical LCD
- **Threshold Control**: Slider to adjust confidence threshold (50-95%)
- **Detection Counter**: Total defects detected
- **FPS Display**: Current processing speed
- **Start/Stop**: Control detection
- **Shutdown/Reboot**: Remote Pi control

## 🔔 How It Works

1. **Detection**: YOLO model analyzes camera frames for textile defects
2. **Threshold Check**: If confidence >= threshold (default 70%):
   - **Buzzer**: Turns ON
   - **LCD**: Shows defect type and confidence
3. **No Defect**: When no defect detected:
   - **Buzzer**: Turns OFF
   - **LCD**: Shows "No Defects"

## 🐛 Troubleshooting

### Camera not working
```bash
# Kill any camera processes
sudo pkill -9 libcamera

# Test camera
libcamera-hello --list-cameras

# Reboot
sudo reboot
```

### LCD not displaying
```bash
# Check I2C is enabled
sudo raspi-config  # Interface Options -> I2C -> Enable

# Scan I2C bus
i2cdetect -y 1

# Try different address in config.yaml (0x27 or 0x3F)
```

### Buzzer not working
```bash
# Run test script
python test_buzzer.py

# Check GPIO17 is not in use
# Check buzzer polarity
```

### Model not loading
```bash
# Ensure model exists
ls -la models/Final.pt

# Check file size (should be >10MB)
```

## 📊 Performance Tips

- Use `detection_size: 320` for faster inference (less accurate)
- Use `skip_frames: 2` to process every 2nd frame
- Convert to ONNX for faster inference:
  ```bash
  pip install onnxruntime
  # Export model to ONNX format
  ```

## 🔄 Auto-start on Boot

```bash
# Enable systemd service
sudo systemctl enable textile-detector

# Start service
sudo systemctl start textile-detector

# Check status
sudo systemctl status textile-detector

# View logs
journalctl -u textile-detector -f
```

## 📝 License

MIT License

## 👤 Author

Configuration based on [mazen49475/ai](https://github.com/mazen49475/ai)
Model from [ZiiZ00/YO](https://github.com/ZiiZ00/YO)
