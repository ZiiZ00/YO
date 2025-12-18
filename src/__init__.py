"""
Textile Defect Detection - Source Package
=========================================
Raspberry Pi 4 defect detection with YOLO model,
buzzer alerts, and LCD display.
"""

from .detector import TextileDefectDetector
from .alerts import BuzzerAlert, LCDDisplay, AlertManager

__all__ = [
    'TextileDefectDetector',
    'BuzzerAlert',
    'LCDDisplay',
    'AlertManager'
]

__version__ = '1.0.0'
