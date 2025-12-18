#!/bin/bash
# Raspberry Pi Defect Detection System - Setup Script
# ====================================================
# Run this script on your Raspberry Pi to set up the system
# Usage: chmod +x setup_raspberry_pi.sh && ./setup_raspberry_pi.sh

echo "=============================================="
echo "Raspberry Pi Defect Detection System Setup"
echo "=============================================="

# Update system
echo "[1/8] Updating system packages..."
sudo apt-get update
sudo apt-get upgrade -y

# Install system dependencies
echo "[2/8] Installing system dependencies..."
sudo apt-get install -y \
    python3-pip \
    python3-venv \
    python3-opencv \
    libopencv-dev \
    i2c-tools \
    libatlas-base-dev \
    libjpeg-dev \
    libtiff-dev \
    libpng-dev \
    libavcodec-dev \
    libavformat-dev \
    libswscale-dev \
    libv4l-dev \
    libxvidcore-dev \
    libx264-dev \
    libfontconfig1-dev \
    libcairo2-dev \
    libgdk-pixbuf2.0-dev \
    libpango1.0-dev \
    libgtk2.0-dev \
    libgtk-3-dev \
    git

# Enable I2C
echo "[3/8] Enabling I2C interface..."
sudo raspi-config nonint do_i2c 0
echo "dtparam=i2c_arm=on" | sudo tee -a /boot/config.txt

# Enable Camera
echo "[4/8] Enabling camera interface..."
sudo raspi-config nonint do_camera 0

# Create virtual environment
echo "[5/8] Creating Python virtual environment..."
python3 -m venv defect_detection_env
source defect_detection_env/bin/activate

# Install Python packages
echo "[6/8] Installing Python packages..."
pip install --upgrade pip
pip install wheel setuptools

# Install PyTorch for ARM (optimized for Raspberry Pi)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Install other requirements
pip install ultralytics opencv-python-headless numpy
pip install RPi.GPIO RPLCD smbus2
pip install picamera2

# Download model from GitHub
echo "[7/8] Downloading model..."
if [ ! -f "Final.pt" ]; then
    wget https://github.com/ZiiZ00/YO/raw/main/Final.pt -O Final.pt
    echo "Model downloaded successfully!"
else
    echo "Model already exists, skipping download."
fi

# Test I2C connection
echo "[8/8] Testing hardware connections..."
echo "Scanning for I2C devices..."
sudo i2cdetect -y 1

echo ""
echo "=============================================="
echo "Setup Complete!"
echo "=============================================="
echo ""
echo "Hardware Wiring Guide:"
echo "----------------------"
echo "LCD I2C Display:"
echo "  - VCC  -> 5V (Pin 2 or 4)"
echo "  - GND  -> Ground (Pin 6)"
echo "  - SDA  -> GPIO 2 (Pin 3)"
echo "  - SCL  -> GPIO 3 (Pin 5)"
echo ""
echo "Buzzer:"
echo "  - VCC  -> 5V (Pin 2 or 4)"
echo "  - GND  -> Ground (Pin 6)"
echo "  - Signal -> GPIO 17 (Pin 11)"
echo ""
echo "Pi Camera:"
echo "  - Connect to CSI port on Raspberry Pi"
echo ""
echo "To run the system:"
echo "  source defect_detection_env/bin/activate"
echo "  python raspberry_pi_defect_detection.py"
echo ""
echo "For headless mode (no display):"
echo "  python raspberry_pi_defect_detection.py --headless"
echo ""
echo "IMPORTANT: Reboot your Raspberry Pi for I2C and camera to work!"
echo "  sudo reboot"
