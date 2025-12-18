#!/usr/bin/env python3
"""
Textile Defect Detection - Alert System Module
==============================================
Buzzer on GPIO17 - ON when defect detected (>=threshold), OFF when not detected
LCD Display on I2C - Shows defect type and confidence

Optimized for Raspberry Pi 4 64-bit
"""

import logging
import time
from threading import Thread, Lock

logger = logging.getLogger(__name__)

# Try to import GPIO library for Raspberry Pi
GPIO_AVAILABLE = False
try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
    logger.info("RPi.GPIO library loaded successfully")
except ImportError:
    logger.warning("RPi.GPIO not available - running in simulation mode")
except Exception as e:
    logger.warning(f"GPIO initialization issue: {e} - running in simulation mode")

# Try to import LCD library
LCD_AVAILABLE = False
try:
    from RPLCD.i2c import CharLCD
    LCD_AVAILABLE = True
    logger.info("RPLCD library loaded successfully")
except ImportError:
    logger.warning("RPLCD not available - LCD will be simulated")
except Exception as e:
    logger.warning(f"LCD initialization issue: {e}")


class BuzzerAlert:
    """
    Manages buzzer on GPIO17.
    Buzzer stays ON while defect is detected with confidence >= threshold.
    Buzzer turns OFF when no defect is detected.
    """

    def __init__(self, config: dict):
        """Initialize buzzer alert with configuration."""
        self.config = config
        self.alert_config = config.get('alerts', {})
        self.gpio_config = self.alert_config.get('gpio', {})

        # Configuration
        self.enabled = self.gpio_config.get('enabled', True)
        self.pin = self.gpio_config.get('pin', 17)  # GPIO17 for buzzer
        self.min_confidence = self.alert_config.get('min_confidence', 0.70)  # 70% threshold
        self.alert_classes = self.alert_config.get('alert_classes', [])  # Empty = all classes

        # State tracking
        self.lock = Lock()
        self._initialized = False
        self.buzzer_on = False
        self._last_detection_time = 0

        # Debounce settings (prevent buzzer flickering)
        self.debounce_time = 0.3  # 300ms debounce

        logger.info(f"BuzzerAlert created - Pin: GPIO{self.pin}, Enabled: {self.enabled}")

    def initialize(self):
        """Initialize GPIO for buzzer on pin 17."""
        if not self.enabled:
            logger.info("Buzzer alerts disabled in config")
            self._initialized = True
            return True

        if not GPIO_AVAILABLE:
            logger.info("GPIO not available - buzzer will run in simulation mode")
            self._initialized = True
            return True

        try:
            # Setup GPIO with BCM numbering
            GPIO.setmode(GPIO.BCM)
            GPIO.setwarnings(False)

            # Configure GPIO17 as output
            GPIO.setup(self.pin, GPIO.OUT)
            GPIO.output(self.pin, GPIO.LOW)  # Start with buzzer OFF

            self._initialized = True
            self.buzzer_on = False

            logger.info(f"Buzzer initialized on GPIO{self.pin} (BCM)")
            logger.info(f"Confidence threshold: {self.min_confidence * 100:.0f}%")
            logger.info(f"Alert classes: {self.alert_classes if self.alert_classes else 'All'}")

            # Test buzzer with short beep
            self._test_buzzer()

            return True

        except Exception as e:
            logger.error(f"Failed to initialize buzzer on GPIO{self.pin}: {e}")
            self._initialized = True  # Allow system to run without buzzer
            return False

    def _test_buzzer(self):
        """Test buzzer with short beeps on startup."""
        logger.info("Testing buzzer...")
        try:
            # Two short beeps to indicate startup
            for _ in range(2):
                self._buzzer_on()
                time.sleep(0.1)
                self._buzzer_off()
                time.sleep(0.1)
            logger.info("Buzzer test complete")
        except Exception as e:
            logger.error(f"Buzzer test failed: {e}")

    def check_and_alert(self, detections: list):
        """
        Check detections and control buzzer.
        Buzzer ON when defect detected with confidence >= threshold.
        Buzzer OFF when no defect detected.

        Args:
            detections: List of detection dictionaries with 'class_name' and 'confidence'

        Returns:
            bool: True if buzzer is ON, False if OFF
        """
        if not self._initialized or not self.enabled:
            return False

        # Check if any detection matches our alert criteria
        target_detected = self._check_detections(detections)

        # Control buzzer based on detection
        current_time = time.time()

        if target_detected:
            # Defect detected - turn buzzer ON
            if not self.buzzer_on:
                self._buzzer_on()
                logger.info(f"BUZZER ON - Defect detected with confidence >= {self.min_confidence * 100:.0f}%")
            self._last_detection_time = current_time
        else:
            # No defect detected - turn buzzer OFF (with debounce)
            if self.buzzer_on:
                # Add small debounce to prevent flickering
                if (current_time - self._last_detection_time) > self.debounce_time:
                    self._buzzer_off()
                    logger.info("BUZZER OFF - No defect detected")

        return self.buzzer_on

    def _check_detections(self, detections: list) -> bool:
        """
        Check if any detection matches alert criteria.

        Args:
            detections: List of detection dictionaries

        Returns:
            bool: True if matching detection found
        """
        if not detections:
            return False

        for det in detections:
            class_name = det.get('class_name', '').lower()
            confidence = det.get('confidence', 0)

            # Check confidence threshold
            if confidence < self.min_confidence:
                continue

            # If no specific alert classes defined, alert on any detection >= threshold
            if not self.alert_classes:
                logger.debug(f"Detection: {class_name} ({confidence:.2%}) - ALERT!")
                return True

            # Check if class matches any alert class
            for alert_class in self.alert_classes:
                alert_lower = alert_class.lower()

                # Match by exact name, partial match, or fuzzy match
                if (alert_lower in class_name or
                    class_name in alert_lower or
                    self._fuzzy_match(class_name, alert_lower)):
                    logger.debug(f"Detection: {class_name} ({confidence:.2%}) matches {alert_class} - ALERT!")
                    return True

        return False

    def _fuzzy_match(self, detected: str, target: str) -> bool:
        """
        Fuzzy match detection class with target class.
        Handles variations like 'weaving_defect', 'weaving-defect', etc.
        """
        detected_clean = detected.replace('_', ' ').replace('-', ' ').lower()
        target_clean = target.replace('_', ' ').replace('-', ' ').lower()

        detected_words = set(detected_clean.split())
        target_words = set(target_clean.split())

        # If any word matches, consider it a match
        return bool(detected_words & target_words)

    def _buzzer_on(self):
        """Turn buzzer ON."""
        with self.lock:
            if GPIO_AVAILABLE and self.enabled:
                try:
                    GPIO.output(self.pin, GPIO.HIGH)
                except Exception as e:
                    logger.error(f"Error turning buzzer ON: {e}")
            self.buzzer_on = True

    def _buzzer_off(self):
        """Turn buzzer OFF."""
        with self.lock:
            if GPIO_AVAILABLE and self.enabled:
                try:
                    GPIO.output(self.pin, GPIO.LOW)
                except Exception as e:
                    logger.error(f"Error turning buzzer OFF: {e}")
            self.buzzer_on = False

    def force_off(self):
        """Force buzzer OFF (for emergency/cleanup)."""
        self._buzzer_off()
        logger.info("Buzzer forced OFF")

    def cleanup(self):
        """Cleanup GPIO resources."""
        logger.info("Cleaning up buzzer...")

        # Ensure buzzer is OFF
        self._buzzer_off()

        if GPIO_AVAILABLE and self._initialized and self.enabled:
            try:
                GPIO.cleanup(self.pin)
                logger.info(f"GPIO{self.pin} cleaned up")
            except Exception as e:
                logger.error(f"GPIO cleanup error: {e}")


class LCDDisplay:
    """
    Manages I2C LCD display for showing defect information.
    Displays defect type and confidence level.
    """

    def __init__(self, config: dict):
        """Initialize LCD display with configuration."""
        self.config = config
        self.lcd_config = config.get('lcd', {})

        # Configuration
        self.enabled = self.lcd_config.get('enabled', True)
        self.address = self.lcd_config.get('address', 0x27)
        self.cols = self.lcd_config.get('cols', 16)
        self.rows = self.lcd_config.get('rows', 2)
        self.update_interval = self.lcd_config.get('update_interval', 0.5)

        # State
        self.lock = Lock()
        self._initialized = False
        self.lcd = None
        self._last_update = 0
        self._last_line1 = ""
        self._last_line2 = ""

        logger.info(f"LCDDisplay created - Address: 0x{self.address:02X}, Size: {self.cols}x{self.rows}")

    def initialize(self):
        """Initialize the LCD display."""
        if not self.enabled:
            logger.info("LCD display disabled in config")
            self._initialized = True
            return True

        if not LCD_AVAILABLE:
            logger.info("RPLCD not available - LCD will run in simulation mode")
            self._initialized = True
            return True

        try:
            self.lcd = CharLCD(
                i2c_expander='PCF8574',
                address=self.address,
                port=1,
                cols=self.cols,
                rows=self.rows,
                dotsize=8,
                charmap='A02',
                auto_linebreaks=True
            )
            self.lcd.clear()
            self.lcd.write_string("Textile Defect")
            self.lcd.crlf()
            self.lcd.write_string("System Ready")

            self._initialized = True
            logger.info(f"LCD initialized at 0x{self.address:02X}")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize LCD: {e}")
            self._initialized = True  # Allow system to run without LCD
            return False

    def display(self, line1: str, line2: str = ""):
        """
        Display text on LCD.
        
        Args:
            line1: First line text
            line2: Second line text
        """
        # Rate limit updates
        current_time = time.time()
        if current_time - self._last_update < self.update_interval:
            return

        # Skip if content hasn't changed
        if line1 == self._last_line1 and line2 == self._last_line2:
            return

        self._last_update = current_time
        self._last_line1 = line1
        self._last_line2 = line2

        # Update in background thread to avoid blocking
        thread = Thread(target=self._update_display, args=(line1, line2))
        thread.daemon = True
        thread.start()

    def _update_display(self, line1: str, line2: str):
        """Update LCD display (called from thread)."""
        # Truncate and pad lines
        line1 = line1[:self.cols].ljust(self.cols)
        line2 = line2[:self.cols].ljust(self.cols)

        with self.lock:
            if self.enabled and LCD_AVAILABLE and self.lcd:
                try:
                    self.lcd.home()
                    self.lcd.write_string(line1)
                    self.lcd.crlf()
                    self.lcd.write_string(line2)
                except Exception as e:
                    logger.error(f"LCD write failed: {e}")
            else:
                # Simulation mode
                logger.debug(f"LCD: {line1} | {line2}")

    def display_defect(self, class_name: str, confidence: float, count: int = 1):
        """Display defect information."""
        line1 = f"DEFECT:{class_name[:8]}"
        line2 = f"Conf:{confidence:.0%} N:{count}"
        self.display(line1, line2)

    def display_status(self, status: str, info: str = ""):
        """Display system status."""
        self.display(status[:self.cols], info[:self.cols])

    def display_no_defect(self, fps: float = 0, threshold: float = 0.7):
        """Display no defect status."""
        line1 = "No Defects"
        line2 = f"FPS:{fps:.1f} T:{threshold:.0%}"
        self.display(line1, line2)

    def clear(self):
        """Clear the LCD display."""
        with self.lock:
            if self.enabled and LCD_AVAILABLE and self.lcd:
                try:
                    self.lcd.clear()
                except Exception as e:
                    logger.error(f"LCD clear failed: {e}")

    def cleanup(self):
        """Cleanup LCD resources."""
        logger.info("Cleaning up LCD...")
        if self.enabled and LCD_AVAILABLE and self.lcd:
            try:
                self.lcd.clear()
                self.lcd.write_string("System Stopped")
            except Exception as e:
                logger.error(f"LCD cleanup error: {e}")


class AlertManager:
    """
    Manages all alert systems (buzzer and LCD).
    Coordinates buzzer and LCD based on detections.
    """

    def __init__(self, config: dict):
        """Initialize alert manager with configuration."""
        self.config = config
        self.buzzer = BuzzerAlert(config)
        self.lcd = LCDDisplay(config)
        self.alerts_enabled = config.get('alerts', {}).get('enabled', True)

        logger.info(f"AlertManager initialized - Alerts {'enabled' if self.alerts_enabled else 'disabled'}")

    def initialize(self):
        """Initialize all alert systems."""
        success = True

        if self.alerts_enabled:
            if not self.buzzer.initialize():
                success = False
            if not self.lcd.initialize():
                success = False

        return success

    def process_detections(self, detections: list, fps: float = 0, threshold: float = 0.7) -> bool:
        """
        Process detections and trigger appropriate alerts.

        Args:
            detections: List of detection dictionaries from model
            fps: Current FPS for display
            threshold: Current confidence threshold

        Returns:
            bool: True if any alert was triggered
        """
        if not self.alerts_enabled:
            return False

        # Filter detections by threshold
        high_conf = [d for d in detections if d.get('confidence', 0) >= threshold]

        # Control buzzer
        buzzer_on = self.buzzer.check_and_alert(high_conf)

        # Update LCD
        if high_conf:
            best = max(high_conf, key=lambda x: x['confidence'])
            self.lcd.display_defect(
                best['class_name'],
                best['confidence'],
                len(high_conf)
            )
        else:
            self.lcd.display_no_defect(fps, threshold)

        return buzzer_on

    def no_detections(self, fps: float = 0, threshold: float = 0.7):
        """Called when no detections in current frame."""
        if self.alerts_enabled:
            self.buzzer.check_and_alert([])
            self.lcd.display_no_defect(fps, threshold)
        return False

    def display_message(self, line1: str, line2: str = ""):
        """Display a custom message on LCD."""
        if self.alerts_enabled:
            self.lcd.display(line1, line2)

    @property
    def buzzer_state(self) -> bool:
        """Get current buzzer state."""
        return self.buzzer.buzzer_on

    def cleanup(self):
        """Cleanup all alert resources."""
        logger.info("Cleaning up AlertManager...")
        self.buzzer.cleanup()
        self.lcd.cleanup()
        logger.info("AlertManager cleanup complete")


# Standalone test
def test_alerts():
    """Test alert systems."""
    import sys

    print("=" * 60)
    print("Alert System Test")
    print("=" * 60)

    config = {
        'alerts': {
            'enabled': True,
            'min_confidence': 0.70,
            'alert_classes': [],  # All classes
            'gpio': {
                'enabled': True,
                'pin': 17
            }
        },
        'lcd': {
            'enabled': True,
            'address': 0x27,
            'cols': 16,
            'rows': 2
        }
    }

    manager = AlertManager(config)
    manager.initialize()

    try:
        # Test with mock detections
        print("\n[TEST] Simulating defect detection...")

        # Defect detected
        detections = [
            {'class_name': 'hole', 'confidence': 0.85, 'bbox': [100, 100, 200, 200]},
            {'class_name': 'stain', 'confidence': 0.75, 'bbox': [300, 100, 400, 200]}
        ]
        result = manager.process_detections(detections, fps=30.0, threshold=0.70)
        print(f"  Buzzer ON: {result}")
        time.sleep(2)

        # No defect
        print("\n[TEST] Simulating no defects...")
        manager.no_detections(fps=30.0, threshold=0.70)
        time.sleep(2)

        print("\n[TEST] Complete!")

    except KeyboardInterrupt:
        print("\nTest interrupted")
    finally:
        manager.cleanup()

    if GPIO_AVAILABLE:
        GPIO.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    test_alerts()
