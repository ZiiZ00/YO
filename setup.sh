#!/bin/bash
# ============================================
# Textile Defect Detection - Raspberry Pi 4 Setup
# ============================================
# This script automatically installs all dependencies
# and configures the system for textile defect detection
# ============================================
# Model: Final.pt from https://github.com/ZiiZ00/YO.git
# ============================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Print banner
echo -e "${BLUE}"
echo "============================================"
echo "   Textile Defect Detection System Setup"
echo "   For Raspberry Pi 4 Model B"
echo "============================================"
echo -e "${NC}"

# Check if running on Raspberry Pi
check_raspberry_pi() {
    if [ -f /proc/device-tree/model ]; then
        MODEL=$(cat /proc/device-tree/model)
        if [[ "$MODEL" == *"Raspberry Pi"* ]]; then
            echo -e "${GREEN}✓ Detected: $MODEL${NC}"
            return 0
        fi
    fi
    echo -e "${YELLOW}⚠ Warning: Not running on Raspberry Pi${NC}"
    return 0
}

# Update system
update_system() {
    echo -e "${BLUE}[1/8] Updating system packages...${NC}"
    sudo apt-get update
    sudo apt-get upgrade -y
}

# Install system dependencies
install_dependencies() {
    echo -e "${BLUE}[2/8] Installing system dependencies...${NC}"
    sudo apt-get install -y \
        python3-pip \
        python3-venv \
        python3-opencv \
        libopencv-dev \
        libatlas-base-dev \
        libhdf5-dev \
        libhdf5-serial-dev \
        libjasper-dev \
        libqtgui4 \
        libqt4-test \
        libcamera-dev \
        libcap-dev \
        python3-libcamera \
        python3-picamera2 \
        i2c-tools \
        python3-smbus
}

# Enable I2C for LCD
enable_i2c() {
    echo -e "${BLUE}[3/8] Enabling I2C interface...${NC}"
    if ! grep -q "^dtparam=i2c_arm=on" /boot/config.txt 2>/dev/null; then
        echo -e "${YELLOW}Adding I2C configuration...${NC}"
        sudo bash -c 'echo "dtparam=i2c_arm=on" >> /boot/config.txt'
    fi
    
    # Load I2C modules
    if ! lsmod | grep -q i2c_bcm2708; then
        sudo modprobe i2c-bcm2708 2>/dev/null || true
    fi
    if ! lsmod | grep -q i2c_dev; then
        sudo modprobe i2c-dev
    fi
    
    # Add user to i2c group
    sudo usermod -aG i2c $USER
    
    echo -e "${GREEN}✓ I2C enabled${NC}"
}

# Enable camera
enable_camera() {
    echo -e "${BLUE}[4/8] Enabling camera interface...${NC}"
    
    # Check if camera is already enabled
    if vcgencmd get_camera 2>/dev/null | grep -q "detected=1"; then
        echo -e "${GREEN}✓ Camera already enabled${NC}"
        return 0
    fi
    
    # For newer Raspberry Pi OS
    if [ -f /boot/firmware/config.txt ]; then
        echo -e "${YELLOW}Adding camera configuration to /boot/firmware/config.txt${NC}"
        sudo bash -c 'echo "camera_auto_detect=1" >> /boot/firmware/config.txt'
        sudo bash -c 'echo "dtoverlay=imx219" >> /boot/firmware/config.txt'
    # For older Raspberry Pi OS
    elif [ -f /boot/config.txt ]; then
        echo -e "${YELLOW}Adding camera configuration to /boot/config.txt${NC}"
        sudo bash -c 'echo "camera_auto_detect=1" >> /boot/config.txt'
        sudo bash -c 'echo "dtoverlay=imx219" >> /boot/config.txt'
    fi
    echo -e "${YELLOW}⚠ Camera enabled. Reboot required after setup.${NC}"
}

# Create virtual environment
setup_venv() {
    echo -e "${BLUE}[5/8] Creating Python virtual environment...${NC}"
    
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    cd "$SCRIPT_DIR"
    
    if [ -d "venv" ]; then
        echo -e "${YELLOW}Virtual environment already exists${NC}"
    else
        python3 -m venv venv
        echo -e "${GREEN}✓ Virtual environment created${NC}"
    fi
    
    # Activate venv
    source venv/bin/activate
}

# Install Python packages
install_python_packages() {
    echo -e "${BLUE}[6/8] Installing Python packages...${NC}"
    
    # Upgrade pip
    pip install --upgrade pip
    
    # Install requirements
    if [ -f "requirements.txt" ]; then
        pip install -r requirements.txt
    else
        # Install essential packages
        pip install ultralytics
        pip install opencv-python-headless
        pip install flask
        pip install gpiozero
        pip install RPi.GPIO
        pip install RPLCD
        pip install smbus2
        pip install numpy
        pip install pyyaml
        pip install picamera2
    fi
    
    echo -e "${GREEN}✓ Python packages installed${NC}"
}

# Create directories and download model
setup_model() {
    echo -e "${BLUE}[7/8] Setting up model and directories...${NC}"
    
    # Create directories
    mkdir -p models
    mkdir -p output
    mkdir -p logs
    mkdir -p config
    
    # Check for model in various locations
    if [ -f "models/Final.pt" ]; then
        echo -e "${GREEN}✓ Model already in place${NC}"
    elif [ -f "Final.pt" ]; then
        echo "Moving model to models directory..."
        mv Final.pt models/Final.pt
    else
        echo -e "${YELLOW}⚠ Model not found!${NC}"
        echo "Please download Final.pt from: https://github.com/ZiiZ00/YO.git"
        echo "And place it in the models/ directory"
        
        # Try to download from GitHub
        echo "Attempting to download model..."
        if command -v wget &> /dev/null; then
            wget -O models/Final.pt "https://github.com/ZiiZ00/YO/raw/main/Final.pt" 2>/dev/null || true
        fi
        
        if [ -f "models/Final.pt" ]; then
            echo -e "${GREEN}✓ Model downloaded successfully${NC}"
        fi
    fi
}

# Create systemd service
create_service() {
    echo -e "${BLUE}[8/8] Creating systemd service...${NC}"
    
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    
    sudo tee /etc/systemd/system/textile-detector.service > /dev/null << EOF
[Unit]
Description=Textile Defect Detection System
After=network.target

[Service]
ExecStart=$SCRIPT_DIR/venv/bin/python $SCRIPT_DIR/main.py
WorkingDirectory=$SCRIPT_DIR
StandardOutput=inherit
StandardError=inherit
Restart=always
User=$USER
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

    sudo systemctl daemon-reload
    echo -e "${GREEN}✓ Systemd service created${NC}"
}

# Set permissions
set_permissions() {
    echo -e "${BLUE}Setting permissions...${NC}"
    chmod +x run_detector.sh 2>/dev/null || true
    chmod +x setup.sh 2>/dev/null || true
    chmod +x main.py 2>/dev/null || true
}

# Main installation
main() {
    check_raspberry_pi
    update_system
    install_dependencies
    enable_i2c
    enable_camera
    setup_venv
    install_python_packages
    setup_model
    set_permissions
    create_service
    
    echo ""
    echo -e "${GREEN}============================================${NC}"
    echo -e "${GREEN}   Installation Complete!${NC}"
    echo -e "${GREEN}============================================${NC}"
    echo ""
    echo -e "Hardware Connections:"
    echo -e "  Buzzer:  GPIO17 (Pin 11)"
    echo -e "  LCD SDA: GPIO2 (Pin 3)"
    echo -e "  LCD SCL: GPIO3 (Pin 5)"
    echo ""
    echo -e "Next steps:"
    echo -e "  1. Ensure model: ${YELLOW}models/Final.pt${NC}"
    echo -e "  2. Reboot (if camera/I2C was just enabled): ${YELLOW}sudo reboot${NC}"
    echo -e "  3. Activate environment: ${YELLOW}source venv/bin/activate${NC}"
    echo -e "  4. Run detector: ${YELLOW}python main.py${NC}"
    echo -e "  5. Access web interface: ${YELLOW}http://$(hostname -I | awk '{print $1}'):5000${NC}"
    echo ""
    echo -e "For auto-start on boot:"
    echo -e "  ${YELLOW}sudo systemctl enable textile-detector${NC}"
    echo ""
    echo -e "Confidence threshold: 70% (adjustable via web interface)"
    echo ""
}

main "$@"
