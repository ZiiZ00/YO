#!/bin/bash
# =============================================================================
# Textile Defect Detection - Raspberry Pi 4 64-bit Run Script
# =============================================================================
# Model: Final.pt from https://github.com/ZiiZ00/YO.git
# Buzzer on GPIO17: ON when defect detected (>=70%), OFF when not detected
# LCD on I2C: Shows defect type and confidence
# =============================================================================

echo "============================================================"
echo "Textile Defect Detection System"
echo "Raspberry Pi 4 64-bit Edition"
echo "============================================================"
echo "Buzzer: GPIO17 (BCM)"
echo "LCD: I2C 0x27"
echo "Confidence Threshold: 70%"
echo "============================================================"

# Change to script directory
cd "$(dirname "$0")"

# Check if virtual environment exists
if [ -d "venv" ]; then
    echo "Activating virtual environment..."
    source venv/bin/activate
fi

# Check if running on Raspberry Pi
if [ -f /proc/device-tree/model ]; then
    MODEL=$(cat /proc/device-tree/model)
    echo "Device: $MODEL"
fi

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1)
echo "Python: $PYTHON_VERSION"

# Check if model exists
if [ ! -f "models/Final.pt" ]; then
    echo ""
    echo "WARNING: Model not found at models/Final.pt"
    
    # Check alternate locations
    if [ -f "Final.pt" ]; then
        echo "Found model in root directory, moving to models/..."
        mkdir -p models
        cp Final.pt models/Final.pt
    else
        echo "Please download the model from: https://github.com/ZiiZ00/YO.git"
        echo "And place Final.pt in the models/ directory"
        exit 1
    fi
fi

# Test I2C for LCD
echo ""
echo "Checking I2C devices..."
if command -v i2cdetect &> /dev/null; then
    i2cdetect -y 1 2>/dev/null | head -5 || echo "I2C check skipped"
else
    echo "i2cdetect not available"
fi

# Test camera
echo ""
echo "Checking camera..."
if command -v libcamera-hello &> /dev/null; then
    timeout 2 libcamera-hello --list-cameras 2>/dev/null | head -3 || echo "Camera check completed"
else
    echo "libcamera-hello not available, will try USB camera"
fi

echo ""
echo "============================================================"
echo "Starting detection system..."
echo "Press Ctrl+C to stop"
echo "============================================================"
echo ""

# Run the detector with optional arguments
python3 main.py "$@"
