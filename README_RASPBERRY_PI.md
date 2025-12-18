# Raspberry Pi Defect Detection System

Real-time defect detection system using YOLO model with LCD display and buzzer alerts.

## 🎯 Features

- **Real-time Detection**: Uses YOLO model for fast defect detection
- **LCD Display**: Shows detected defect class and confidence on I2C LCD
- **Buzzer Alerts**: Audio alerts when defects are detected
- **Pi Camera Support**: Optimized for Raspberry Pi Camera
- **Performance Optimized**: Frame skipping, half-precision, and background processing
- **Headless Mode**: Can run without a monitor attached

## 🔧 Hardware Requirements

- Raspberry Pi 4 (recommended) or Pi 3B+
- Pi Camera Module (v2 or HQ Camera)
- I2C LCD Display (16x2, address 0x27 or 0x3F)
- Active Buzzer (3.3V/5V compatible)
- Jumper wires

## 📌 Wiring Diagram

### LCD I2C Display (16x2)
| LCD Pin | Raspberry Pi |
|---------|--------------|
| VCC     | 5V (Pin 2/4) |
| GND     | GND (Pin 6)  |
| SDA     | GPIO 2 (Pin 3) |
| SCL     | GPIO 3 (Pin 5) |

### Buzzer
| Buzzer Pin | Raspberry Pi |
|------------|--------------|
| VCC        | 5V (Pin 2/4) |
| GND        | GND (Pin 6)  |
| Signal     | GPIO 17 (Pin 11) |

### Pi Camera
- Connect to the CSI (Camera Serial Interface) port on the Raspberry Pi

```
Raspberry Pi GPIO Layout:
                    ┌─────────────────┐
       3.3V Power → │ 1           2   │ ← 5V Power (LCD VCC, Buzzer VCC)
   I2C SDA (LCD) → │ 3 (GPIO2)   4   │ ← 5V Power
   I2C SCL (LCD) → │ 5 (GPIO3)   6   │ ← Ground (LCD GND, Buzzer GND)
                   │ 7          8   │
                   │ 9          10  │
   Buzzer Signal → │ 11 (GPIO17) 12 │
                   │ ...        ... │
                   └─────────────────┘
```

## 🚀 Installation

### Option 1: Automatic Setup (Recommended)

```bash
# Clone or copy files to your Raspberry Pi
git clone https://github.com/ZiiZ00/YO.git
cd YO

# Copy deployment files
# Then run setup script
chmod +x setup_raspberry_pi.sh
./setup_raspberry_pi.sh

# Reboot for hardware changes
sudo reboot
```

### Option 2: Manual Setup

```bash
# Update system
sudo apt-get update && sudo apt-get upgrade -y

# Install dependencies
sudo apt-get install -y python3-pip python3-venv i2c-tools

# Enable I2C
sudo raspi-config  # Interface Options -> I2C -> Enable

# Enable Camera
sudo raspi-config  # Interface Options -> Camera -> Enable

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install Python packages
pip install -r requirements_raspberry_pi.txt

# Download model
wget https://github.com/ZiiZ00/YO/raw/main/Final.pt

# Reboot
sudo reboot
```

## 🎮 Usage

### Basic Usage
```bash
# Activate virtual environment
source venv/bin/activate

# Run with video display
python raspberry_pi_defect_detection.py

# Run in headless mode (no monitor)
python raspberry_pi_defect_detection.py --headless
```

### Command Line Options
```bash
python raspberry_pi_defect_detection.py [OPTIONS]

Options:
  --model PATH          Path to YOLO model (default: Final.pt)
  --headless           Run without video display
  --confidence FLOAT   Detection threshold (default: 0.5)
  --size INT           Inference size: 320, 416, 640 (default: 320)
  --lcd-address HEX    I2C LCD address (default: 0x27)
  --buzzer-pin INT     GPIO pin for buzzer (default: 17)
```

### Examples
```bash
# High confidence detection
python raspberry_pi_defect_detection.py --confidence 0.7

# Use different LCD address
python raspberry_pi_defect_detection.py --lcd-address 0x3F

# Maximum performance mode
python raspberry_pi_defect_detection.py --size 320 --headless

# Higher accuracy mode (slower)
python raspberry_pi_defect_detection.py --size 640
```

### Keyboard Controls (when video display is enabled)
- `q` - Quit the application
- `s` - Save screenshot

## ⚡ Performance Optimization

The system is optimized for Raspberry Pi with:

1. **Frame Skipping**: Processes every 2nd frame by default
2. **Reduced Inference Size**: Uses 320x320 for faster processing
3. **Half Precision**: Uses FP16 when available
4. **Background Capture**: Camera runs in separate thread
5. **Non-blocking LCD**: LCD updates don't block main loop
6. **Alert Cooldown**: Prevents buzzer spam

### Expected Performance
| Raspberry Pi | Inference Size | Expected FPS |
|--------------|----------------|--------------|
| Pi 4 (4GB)   | 320           | 5-8 FPS      |
| Pi 4 (4GB)   | 416           | 3-5 FPS      |
| Pi 4 (4GB)   | 640           | 1-3 FPS      |
| Pi 3B+       | 320           | 2-4 FPS      |

### Tips for Better Performance
```python
# In raspberry_pi_defect_detection.py, adjust Config class:
class Config:
    INFERENCE_SIZE = 320  # Smaller = faster
    FRAME_SKIP = 3        # Higher = faster, less responsive
    MAX_DETECTIONS = 5    # Fewer = faster post-processing
```

## 🔍 Troubleshooting

### LCD Not Displaying
```bash
# Check I2C connection
sudo i2cdetect -y 1

# Common LCD addresses: 0x27 or 0x3F
# Update lcd-address parameter if needed
```

### Camera Not Working
```bash
# Test camera
libcamera-hello

# Check if camera is enabled
vcgencmd get_camera
```

### Buzzer Not Sounding
```bash
# Test GPIO
python3 -c "import RPi.GPIO as GPIO; GPIO.setmode(GPIO.BCM); GPIO.setup(17, GPIO.OUT); GPIO.output(17, GPIO.HIGH)"
```

### Model Not Found
```bash
# Download model manually
wget https://github.com/ZiiZ00/YO/raw/main/Final.pt -O Final.pt
```

## 📁 Project Structure
```
├── raspberry_pi_defect_detection.py  # Main application
├── requirements_raspberry_pi.txt     # Python dependencies
├── setup_raspberry_pi.sh            # Setup script
├── Final.pt                         # YOLO model weights
└── README_RASPBERRY_PI.md           # This file
```

## 🔄 Auto-Start on Boot

To run automatically on Raspberry Pi startup:

```bash
# Edit rc.local
sudo nano /etc/rc.local

# Add before "exit 0":
cd /home/pi/defect_detection
source venv/bin/activate
python raspberry_pi_defect_detection.py --headless &

# Or create a systemd service
sudo nano /etc/systemd/system/defect-detection.service
```

```ini
[Unit]
Description=Defect Detection System
After=multi-user.target

[Service]
Type=simple
ExecStart=/home/pi/defect_detection/venv/bin/python /home/pi/defect_detection/raspberry_pi_defect_detection.py --headless
WorkingDirectory=/home/pi/defect_detection
User=pi
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
# Enable service
sudo systemctl enable defect-detection.service
sudo systemctl start defect-detection.service
```

## 📝 License

This project uses the YOLO model from https://github.com/ZiiZ00/YO
