#!/usr/bin/env python3
"""
Raspberry Pi Defect Detection System
=====================================
Uses YOLO model for real-time defect detection with:
- Pi Camera for video capture
- I2C LCD display for showing detection results
- Buzzer for alerting when defects are detected

Hardware Connections:
- LCD I2C: SDA -> GPIO 2, SCL -> GPIO 3, VCC -> 5V, GND -> GND
- Buzzer: Signal -> GPIO 17, VCC -> 5V, GND -> GND
- Pi Camera: Connected to CSI port

Model: Final.pt (YOLO format) from https://github.com/ZiiZ00/YO.git
"""

import cv2
import time
import threading
from collections import deque
from datetime import datetime

# Hardware imports with fallback for development
try:
    import RPi.GPIO as GPIO
    RPI_AVAILABLE = True
except ImportError:
    RPI_AVAILABLE = False
    print("[WARNING] RPi.GPIO not available - running in simulation mode")

try:
    from RPLCD.i2c import CharLCD
    LCD_AVAILABLE = True
except ImportError:
    LCD_AVAILABLE = False
    print("[WARNING] RPLCD not available - LCD will be simulated")

try:
    from picamera2 import Picamera2
    PICAMERA_AVAILABLE = True
except ImportError:
    PICAMERA_AVAILABLE = False
    print("[WARNING] Picamera2 not available - using USB camera fallback")

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False
    print("[ERROR] Ultralytics YOLO not available - please install it")


# ==================== CONFIGURATION ====================
class Config:
    """Configuration settings for the defect detection system"""
    
    # Model settings
    MODEL_PATH = "Final.pt"  # Path to YOLO model
    CONFIDENCE_THRESHOLD = 0.5  # Minimum confidence for detection
    IOU_THRESHOLD = 0.45  # IoU threshold for NMS
    
    # Camera settings
    CAMERA_WIDTH = 640
    CAMERA_HEIGHT = 480
    CAMERA_FPS = 30
    
    # Performance optimization
    INFERENCE_SIZE = 320  # Smaller = faster, larger = more accurate (320, 416, 640)
    USE_HALF_PRECISION = True  # Use FP16 for faster inference on supported devices
    MAX_DETECTIONS = 10  # Maximum detections per frame
    FRAME_SKIP = 2  # Process every Nth frame for performance
    
    # GPIO pins
    BUZZER_PIN = 17
    
    # LCD settings (16x2 I2C LCD)
    LCD_I2C_ADDRESS = 0x27  # Common addresses: 0x27 or 0x3F
    LCD_COLS = 16
    LCD_ROWS = 2
    
    # Alert settings
    BUZZER_DURATION = 0.3  # Buzzer beep duration in seconds
    BUZZER_PATTERN = [0.1, 0.1, 0.1]  # On-off pattern for defect alert
    ALERT_COOLDOWN = 2.0  # Minimum seconds between alerts
    
    # Display settings
    LCD_UPDATE_INTERVAL = 0.5  # LCD update interval in seconds
    SHOW_FPS = True  # Show FPS on display


# ==================== HARDWARE CONTROLLERS ====================
class BuzzerController:
    """Controls the buzzer for defect alerts"""
    
    def __init__(self, pin: int):
        self.pin = pin
        self.enabled = RPI_AVAILABLE
        self.last_alert_time = 0
        self._lock = threading.Lock()
        
        if self.enabled:
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.pin, GPIO.OUT)
            GPIO.output(self.pin, GPIO.LOW)
            print(f"[INFO] Buzzer initialized on GPIO {pin}")
        else:
            print("[INFO] Buzzer running in simulation mode")
    
    def beep(self, duration: float = 0.2):
        """Single beep"""
        if self.enabled:
            with self._lock:
                GPIO.output(self.pin, GPIO.HIGH)
                time.sleep(duration)
                GPIO.output(self.pin, GPIO.LOW)
        else:
            print(f"[BUZZER] Beep ({duration}s)")
    
    def alert_pattern(self, pattern: list = None):
        """Play alert pattern in background thread"""
        if pattern is None:
            pattern = Config.BUZZER_PATTERN
        
        current_time = time.time()
        if current_time - self.last_alert_time < Config.ALERT_COOLDOWN:
            return  # Skip if within cooldown period
        
        self.last_alert_time = current_time
        thread = threading.Thread(target=self._play_pattern, args=(pattern,))
        thread.daemon = True
        thread.start()
    
    def _play_pattern(self, pattern: list):
        """Play beep pattern"""
        for i, duration in enumerate(pattern):
            if i % 2 == 0:  # Even indices are ON
                self.beep(duration)
            else:  # Odd indices are OFF
                time.sleep(duration)
    
    def cleanup(self):
        """Cleanup GPIO"""
        if self.enabled:
            GPIO.output(self.pin, GPIO.LOW)


class LCDController:
    """Controls the I2C LCD display"""
    
    def __init__(self, address: int = 0x27, cols: int = 16, rows: int = 2):
        self.cols = cols
        self.rows = rows
        self.enabled = LCD_AVAILABLE
        self._lock = threading.Lock()
        self.last_update = 0
        
        if self.enabled:
            try:
                self.lcd = CharLCD(
                    i2c_expander='PCF8574',
                    address=address,
                    port=1,
                    cols=cols,
                    rows=rows,
                    dotsize=8,
                    charmap='A02',
                    auto_linebreaks=True
                )
                self.lcd.clear()
                self.lcd.write_string("Defect Detector")
                self.lcd.crlf()
                self.lcd.write_string("Initializing...")
                print(f"[INFO] LCD initialized at address 0x{address:02X}")
            except Exception as e:
                print(f"[ERROR] LCD initialization failed: {e}")
                self.enabled = False
        else:
            print("[INFO] LCD running in simulation mode")
    
    def display(self, line1: str, line2: str = ""):
        """Display text on LCD (non-blocking)"""
        current_time = time.time()
        if current_time - self.last_update < Config.LCD_UPDATE_INTERVAL:
            return
        
        self.last_update = current_time
        thread = threading.Thread(target=self._update_display, args=(line1, line2))
        thread.daemon = True
        thread.start()
    
    def _update_display(self, line1: str, line2: str):
        """Update LCD display"""
        # Truncate and pad lines to fit display
        line1 = line1[:self.cols].ljust(self.cols)
        line2 = line2[:self.cols].ljust(self.cols)
        
        with self._lock:
            if self.enabled:
                try:
                    self.lcd.home()
                    self.lcd.write_string(line1)
                    self.lcd.crlf()
                    self.lcd.write_string(line2)
                except Exception as e:
                    print(f"[ERROR] LCD write failed: {e}")
            else:
                print(f"[LCD] {line1}")
                print(f"[LCD] {line2}")
    
    def display_defect(self, class_name: str, confidence: float, count: int = 1):
        """Display defect information"""
        line1 = f"DEFECT: {class_name[:9]}"
        line2 = f"Conf:{confidence:.0%} N:{count}"
        self.display(line1, line2)
    
    def display_status(self, status: str, fps: float = 0):
        """Display system status"""
        line1 = status[:self.cols]
        line2 = f"FPS: {fps:.1f}" if fps > 0 else ""
        self.display(line1, line2)
    
    def clear(self):
        """Clear the LCD"""
        if self.enabled:
            with self._lock:
                self.lcd.clear()
        else:
            print("[LCD] Cleared")
    
    def cleanup(self):
        """Cleanup LCD"""
        if self.enabled:
            self.lcd.clear()
            self.lcd.write_string("System Stopped")


class CameraController:
    """Controls camera input with performance optimization"""
    
    def __init__(self, width: int = 640, height: int = 480):
        self.width = width
        self.height = height
        self.camera = None
        self.use_picamera = PICAMERA_AVAILABLE
        self._frame_buffer = None
        self._lock = threading.Lock()
        self._running = False
        
    def start(self):
        """Initialize and start the camera"""
        if self.use_picamera:
            try:
                self.camera = Picamera2()
                config = self.camera.create_preview_configuration(
                    main={"size": (self.width, self.height), "format": "RGB888"},
                    buffer_count=4
                )
                self.camera.configure(config)
                self.camera.start()
                print(f"[INFO] Pi Camera started at {self.width}x{self.height}")
            except Exception as e:
                print(f"[ERROR] Pi Camera failed: {e}, falling back to USB camera")
                self.use_picamera = False
        
        if not self.use_picamera:
            self.camera = cv2.VideoCapture(0)
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self.camera.set(cv2.CAP_PROP_FPS, Config.CAMERA_FPS)
            self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce latency
            
            if not self.camera.isOpened():
                raise RuntimeError("Failed to open camera")
            print(f"[INFO] USB Camera started at {self.width}x{self.height}")
        
        self._running = True
        # Start background frame capture for better performance
        self._capture_thread = threading.Thread(target=self._capture_loop)
        self._capture_thread.daemon = True
        self._capture_thread.start()
    
    def _capture_loop(self):
        """Background thread for continuous frame capture"""
        while self._running:
            frame = self._read_frame()
            if frame is not None:
                with self._lock:
                    self._frame_buffer = frame
            time.sleep(0.001)  # Small delay to prevent CPU overload
    
    def _read_frame(self):
        """Read a single frame from camera"""
        if self.use_picamera:
            return self.camera.capture_array()
        else:
            ret, frame = self.camera.read()
            if ret:
                return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return None
    
    def get_frame(self):
        """Get the latest frame (non-blocking)"""
        with self._lock:
            return self._frame_buffer.copy() if self._frame_buffer is not None else None
    
    def stop(self):
        """Stop the camera"""
        self._running = False
        if self._capture_thread:
            self._capture_thread.join(timeout=1.0)
        
        if self.use_picamera:
            self.camera.stop()
        else:
            self.camera.release()
        print("[INFO] Camera stopped")


# ==================== DEFECT DETECTOR ====================
class DefectDetector:
    """YOLO-based defect detection with performance optimization"""
    
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.model = None
        self.class_names = []
        self.inference_times = deque(maxlen=30)
        
    def load_model(self):
        """Load the YOLO model with optimization"""
        if not YOLO_AVAILABLE:
            raise RuntimeError("Ultralytics YOLO is not installed")
        
        print(f"[INFO] Loading model from {self.model_path}...")
        self.model = YOLO(self.model_path)
        
        # Get class names
        self.class_names = self.model.names
        print(f"[INFO] Model loaded with classes: {self.class_names}")
        
        # Warm up the model
        print("[INFO] Warming up model...")
        dummy_input = cv2.imread(self.model_path) if cv2.imread(self.model_path) is not None else \
                      (255 * cv2.UMat(480, 640, cv2.CV_8UC3)).get()
        import numpy as np
        dummy_input = np.zeros((Config.INFERENCE_SIZE, Config.INFERENCE_SIZE, 3), dtype=np.uint8)
        
        for _ in range(3):
            self.model.predict(
                dummy_input,
                imgsz=Config.INFERENCE_SIZE,
                conf=Config.CONFIDENCE_THRESHOLD,
                verbose=False
            )
        print("[INFO] Model warm-up complete")
        
    def detect(self, frame):
        """
        Run detection on a frame
        
        Returns:
            list of dict: Each dict contains 'class', 'confidence', 'bbox'
        """
        start_time = time.time()
        
        # Run inference with optimizations
        results = self.model.predict(
            frame,
            imgsz=Config.INFERENCE_SIZE,
            conf=Config.CONFIDENCE_THRESHOLD,
            iou=Config.IOU_THRESHOLD,
            max_det=Config.MAX_DETECTIONS,
            half=Config.USE_HALF_PRECISION,
            verbose=False,
            device='cpu'  # Use 'cuda' if GPU available
        )
        
        inference_time = time.time() - start_time
        self.inference_times.append(inference_time)
        
        detections = []
        for result in results:
            boxes = result.boxes
            if boxes is not None and len(boxes) > 0:
                for box in boxes:
                    cls_id = int(box.cls[0])
                    confidence = float(box.conf[0])
                    bbox = box.xyxy[0].tolist()
                    
                    detections.append({
                        'class': self.class_names.get(cls_id, f"Class_{cls_id}"),
                        'class_id': cls_id,
                        'confidence': confidence,
                        'bbox': bbox
                    })
        
        return detections
    
    def get_avg_inference_time(self):
        """Get average inference time in milliseconds"""
        if len(self.inference_times) == 0:
            return 0
        return sum(self.inference_times) / len(self.inference_times) * 1000
    
    def get_fps(self):
        """Get current FPS based on inference time"""
        avg_time = self.get_avg_inference_time()
        if avg_time == 0:
            return 0
        return 1000 / avg_time


# ==================== MAIN APPLICATION ====================
class DefectDetectionSystem:
    """Main application class for defect detection system"""
    
    def __init__(self):
        self.camera = None
        self.detector = None
        self.buzzer = None
        self.lcd = None
        self.running = False
        self.frame_count = 0
        self.detection_stats = {}
        
    def initialize(self):
        """Initialize all components"""
        print("=" * 50)
        print("Raspberry Pi Defect Detection System")
        print("=" * 50)
        
        # Initialize buzzer
        print("\n[INIT] Setting up buzzer...")
        self.buzzer = BuzzerController(Config.BUZZER_PIN)
        
        # Initialize LCD
        print("[INIT] Setting up LCD...")
        self.lcd = LCDController(
            address=Config.LCD_I2C_ADDRESS,
            cols=Config.LCD_COLS,
            rows=Config.LCD_ROWS
        )
        
        # Initialize camera
        print("[INIT] Setting up camera...")
        self.camera = CameraController(
            width=Config.CAMERA_WIDTH,
            height=Config.CAMERA_HEIGHT
        )
        self.camera.start()
        
        # Initialize detector
        print("[INIT] Setting up YOLO detector...")
        self.detector = DefectDetector(Config.MODEL_PATH)
        self.detector.load_model()
        
        self.lcd.display("System Ready", "Starting...")
        self.buzzer.beep(0.1)  # Short beep to indicate ready
        
        print("\n[INFO] System initialized successfully!")
        print(f"[INFO] Classes: {list(self.detector.class_names.values())}")
        
    def process_frame(self, frame):
        """Process a single frame and return detections"""
        if frame is None:
            return []
        
        detections = self.detector.detect(frame)
        return detections
    
    def handle_detections(self, detections):
        """Handle detected defects - update LCD and trigger buzzer"""
        if not detections:
            # No defects detected
            fps = self.detector.get_fps()
            self.lcd.display_status("No Defects", fps if Config.SHOW_FPS else 0)
            return
        
        # Count detections by class
        class_counts = {}
        for det in detections:
            cls = det['class']
            class_counts[cls] = class_counts.get(cls, 0) + 1
        
        # Update statistics
        for cls, count in class_counts.items():
            self.detection_stats[cls] = self.detection_stats.get(cls, 0) + count
        
        # Get the most confident detection
        best_detection = max(detections, key=lambda x: x['confidence'])
        
        # Update LCD with detection info
        total_defects = len(detections)
        self.lcd.display_defect(
            best_detection['class'],
            best_detection['confidence'],
            total_defects
        )
        
        # Trigger buzzer alert
        self.buzzer.alert_pattern()
        
        # Log detection
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] Detected: {class_counts} (conf: {best_detection['confidence']:.2%})")
    
    def draw_detections(self, frame, detections):
        """Draw bounding boxes and labels on frame"""
        if frame is None:
            return frame
            
        # Convert RGB to BGR for OpenCV
        display_frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        
        for det in detections:
            bbox = det['bbox']
            x1, y1, x2, y2 = map(int, bbox)
            
            # Draw bounding box (red for defects)
            cv2.rectangle(display_frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
            
            # Draw label
            label = f"{det['class']}: {det['confidence']:.0%}"
            label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)
            
            # Label background
            cv2.rectangle(
                display_frame,
                (x1, y1 - label_size[1] - 10),
                (x1 + label_size[0], y1),
                (0, 0, 255),
                -1
            )
            
            # Label text
            cv2.putText(
                display_frame,
                label,
                (x1, y1 - 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                2
            )
        
        # Draw FPS
        fps = self.detector.get_fps()
        cv2.putText(
            display_frame,
            f"FPS: {fps:.1f}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )
        
        return display_frame
    
    def run(self, show_video: bool = True):
        """Main processing loop"""
        self.running = True
        print("\n[INFO] Starting detection loop... Press 'q' to quit")
        
        try:
            while self.running:
                # Get frame
                frame = self.camera.get_frame()
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                self.frame_count += 1
                
                # Skip frames for performance
                if self.frame_count % Config.FRAME_SKIP != 0:
                    continue
                
                # Process frame
                detections = self.process_frame(frame)
                
                # Handle detections (LCD + Buzzer)
                self.handle_detections(detections)
                
                # Show video if enabled
                if show_video:
                    display_frame = self.draw_detections(frame, detections)
                    cv2.imshow("Defect Detection", display_frame)
                    
                    # Check for quit key
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord('q'):
                        print("\n[INFO] Quit requested by user")
                        break
                    elif key == ord('s'):
                        # Save screenshot
                        filename = f"detection_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
                        cv2.imwrite(filename, display_frame)
                        print(f"[INFO] Screenshot saved: {filename}")
                
        except KeyboardInterrupt:
            print("\n[INFO] Interrupted by user")
        finally:
            self.stop()
    
    def run_headless(self):
        """Run without video display (for headless Raspberry Pi)"""
        self.run(show_video=False)
    
    def stop(self):
        """Stop the system and cleanup"""
        print("\n[INFO] Shutting down...")
        self.running = False
        
        # Print statistics
        if self.detection_stats:
            print("\n--- Detection Statistics ---")
            for cls, count in self.detection_stats.items():
                print(f"  {cls}: {count} detections")
        
        # Cleanup components
        if self.camera:
            self.camera.stop()
        
        if self.lcd:
            self.lcd.cleanup()
        
        if self.buzzer:
            self.buzzer.cleanup()
        
        if RPI_AVAILABLE:
            GPIO.cleanup()
        
        cv2.destroyAllWindows()
        print("[INFO] System stopped")


# ==================== ENTRY POINT ====================
def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Raspberry Pi Defect Detection System")
    parser.add_argument("--model", type=str, default=Config.MODEL_PATH,
                        help="Path to YOLO model file")
    parser.add_argument("--headless", action="store_true",
                        help="Run without video display")
    parser.add_argument("--confidence", type=float, default=Config.CONFIDENCE_THRESHOLD,
                        help="Detection confidence threshold")
    parser.add_argument("--size", type=int, default=Config.INFERENCE_SIZE,
                        help="Inference image size (320, 416, 640)")
    parser.add_argument("--lcd-address", type=str, default=hex(Config.LCD_I2C_ADDRESS),
                        help="I2C LCD address (e.g., 0x27)")
    parser.add_argument("--buzzer-pin", type=int, default=Config.BUZZER_PIN,
                        help="GPIO pin for buzzer")
    
    args = parser.parse_args()
    
    # Update config from arguments
    Config.MODEL_PATH = args.model
    Config.CONFIDENCE_THRESHOLD = args.confidence
    Config.INFERENCE_SIZE = args.size
    Config.LCD_I2C_ADDRESS = int(args.lcd_address, 16)
    Config.BUZZER_PIN = args.buzzer_pin
    
    # Create and run system
    system = DefectDetectionSystem()
    
    try:
        system.initialize()
        
        if args.headless:
            system.run_headless()
        else:
            system.run()
            
    except Exception as e:
        print(f"\n[ERROR] Fatal error: {e}")
        import traceback
        traceback.print_exc()
        system.stop()
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
