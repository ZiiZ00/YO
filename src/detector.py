#!/usr/bin/env python3
"""
Textile Defect Detection - Detector Module
==========================================
Handles YOLO model loading and inference
Optimized for Raspberry Pi 4 64-bit

Model: Final.pt from https://github.com/ZiiZ00/YO.git
"""

import cv2
import numpy as np
import time
import logging
import argparse
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

# Try imports
try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False
    logger.warning("Ultralytics not installed")

try:
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("ONNX Runtime not installed")


class TextileDefectDetector:
    """
    YOLO-based textile defect detector.
    Supports both PyTorch (.pt) and ONNX (.onnx) models.
    """
    
    # Default textile defect class names
    DEFAULT_CLASSES = [
        "defect",
        "hole",
        "stain",
        "tear",
        "contamination",
        "weaving_defect",
        "color_defect",
    ]
    
    def __init__(self, config: dict):
        """Initialize detector with configuration."""
        self.config = config
        self.model_config = config.get('model', {})
        
        # Model settings
        self.model_path = self.model_config.get('path', 'models/Final.pt')
        self.confidence = self.model_config.get('confidence_threshold', 0.70)
        self.iou = self.model_config.get('iou_threshold', 0.45)
        self.max_det = self.model_config.get('max_detections', 100)
        self.device = self.model_config.get('device', 'cpu')
        
        # Performance settings
        self.resize = config.get('performance', {}).get('resize_for_detection', True)
        self.imgsz = config.get('performance', {}).get('detection_size', 640)
        
        # State
        self.model = None
        self.session = None
        self.use_onnx = False
        self.loaded = False
        self.class_names = {}
        
        # Statistics
        self.inference_times = []
        self.max_history = 100
    
    def load(self):
        """Load the YOLO model (PyTorch or ONNX)."""
        logger.info(f"Loading model from: {self.model_path}")
        logger.info(f"Device: {self.device}")
        logger.info(f"Confidence threshold: {self.confidence * 100:.0f}%")
        
        model_file = Path(self.model_path)
        
        # Check for ONNX version
        onnx_path = model_file.with_suffix('.onnx')
        
        # Try ONNX first (faster on Raspberry Pi)
        if onnx_path.exists() and ONNX_AVAILABLE:
            try:
                self._load_onnx(str(onnx_path))
                return
            except Exception as e:
                logger.warning(f"ONNX load failed: {e}, trying PyTorch")
        
        # Try PyTorch
        if model_file.exists():
            self._load_pytorch(str(model_file))
            return
        
        # Try alternate locations
        alt_paths = [
            Path('Final.pt'),
            Path('models') / 'Final.pt',
            Path('models') / 'best.pt',
            Path(__file__).parent.parent / 'models' / 'Final.pt',
            Path(__file__).parent.parent / 'Final.pt',
        ]
        
        for alt_path in alt_paths:
            if alt_path.exists():
                self._load_pytorch(str(alt_path))
                return
        
        raise FileNotFoundError(f"Model file not found: {self.model_path}")
    
    def _load_pytorch(self, path: str):
        """Load PyTorch model."""
        if not YOLO_AVAILABLE:
            raise ImportError("Ultralytics not installed. Install with: pip install ultralytics")
        
        logger.info(f"Loading PyTorch model: {path}")
        self.model = YOLO(path)
        self.use_onnx = False
        
        # Get class names from model
        self.class_names = self.model.names
        if not self.class_names:
            self.class_names = {i: name for i, name in enumerate(self.DEFAULT_CLASSES)}
        
        # Warm up
        logger.info("Warming up model...")
        dummy = np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8)
        self.model.predict(dummy, verbose=False, device=self.device)
        
        self.loaded = True
        logger.info(f"Model loaded: {len(self.class_names)} classes")
        logger.info(f"Classes: {list(self.class_names.values())}")
    
    def _load_onnx(self, path: str):
        """Load ONNX model."""
        if not ONNX_AVAILABLE:
            raise ImportError("ONNX Runtime not installed. Install with: pip install onnxruntime")
        
        logger.info(f"Loading ONNX model: {path}")
        self.session = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [o.name for o in self.session.get_outputs()]
        self.use_onnx = True
        
        # Use default class names for ONNX
        self.class_names = {i: name for i, name in enumerate(self.DEFAULT_CLASSES)}
        
        self.loaded = True
        logger.info("ONNX model loaded successfully")
    
    def detect(self, frame):
        """
        Run detection on a frame.
        
        Args:
            frame: Input frame (BGR format from OpenCV)
            
        Returns:
            list: Detection dictionaries with 'class_name', 'confidence', 'bbox'
        """
        if not self.loaded:
            raise RuntimeError("Model not loaded. Call load() first.")
        
        if frame is None:
            return []
        
        start_time = time.time()
        
        try:
            if self.use_onnx:
                detections = self._detect_onnx(frame)
            else:
                detections = self._detect_pytorch(frame)
            
            # Record inference time
            inference_time = time.time() - start_time
            self.inference_times.append(inference_time)
            if len(self.inference_times) > self.max_history:
                self.inference_times.pop(0)
            
            return detections
            
        except Exception as e:
            logger.error(f"Detection failed: {e}")
            return []
    
    def _detect_pytorch(self, frame):
        """Run PyTorch detection."""
        results = self.model.predict(
            frame,
            conf=self.confidence,
            iou=self.iou,
            max_det=self.max_det,
            device=self.device,
            imgsz=self.imgsz if self.resize else None,
            verbose=False,
            half=False  # CPU doesn't support half
        )
        
        detections = []
        for result in results:
            boxes = result.boxes
            if boxes is not None and len(boxes) > 0:
                for box in boxes:
                    cls_id = int(box.cls[0])
                    confidence = float(box.conf[0])
                    bbox = [int(x) for x in box.xyxy[0].tolist()]
                    
                    class_name = self.class_names.get(cls_id, f"defect_{cls_id}")
                    
                    detections.append({
                        'class_name': class_name,
                        'class_id': cls_id,
                        'confidence': confidence,
                        'bbox': bbox
                    })
        
        return detections
    
    def _detect_onnx(self, frame):
        """Run ONNX detection."""
        h, w = frame.shape[:2]
        
        # Preprocess
        resized = cv2.resize(frame, (self.imgsz, self.imgsz))
        blob = resized.astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))  # HWC to CHW
        blob = np.expand_dims(blob, axis=0)   # Add batch dimension
        
        # Inference
        outputs = self.session.run(self.output_names, {self.input_name: blob})
        
        # Post-process
        detections = self._postprocess_onnx(outputs, w, h)
        return detections
    
    def _postprocess_onnx(self, outputs, frame_width, frame_height):
        """Post-process ONNX outputs."""
        detections = []
        output = outputs[0]
        
        if len(output.shape) == 3:
            output = output[0]
        
        if output.shape[0] < output.shape[1]:
            output = output.T
        
        for detection in output:
            if len(detection) > 5:
                class_scores = detection[4:]
                class_id = np.argmax(class_scores)
                confidence = class_scores[class_id]
            else:
                confidence = detection[4]
                class_id = 0
            
            if confidence >= self.confidence:
                x_center, y_center, width, height = detection[:4]
                
                x1 = int((x_center - width / 2) * frame_width / self.imgsz)
                y1 = int((y_center - height / 2) * frame_height / self.imgsz)
                x2 = int((x_center + width / 2) * frame_width / self.imgsz)
                y2 = int((y_center + height / 2) * frame_height / self.imgsz)
                
                x1 = max(0, min(x1, frame_width))
                y1 = max(0, min(y1, frame_height))
                x2 = max(0, min(x2, frame_width))
                y2 = max(0, min(y2, frame_height))
                
                class_name = self.class_names.get(class_id, f"defect_{class_id}")
                
                detections.append({
                    'class_name': class_name,
                    'class_id': int(class_id),
                    'confidence': float(confidence),
                    'bbox': [x1, y1, x2, y2]
                })
        
        return detections
    
    def get_fps(self):
        """Get current FPS based on inference time."""
        if not self.inference_times:
            return 0
        avg_time = sum(self.inference_times) / len(self.inference_times)
        return 1.0 / avg_time if avg_time > 0 else 0
    
    def get_avg_inference_ms(self):
        """Get average inference time in milliseconds."""
        if not self.inference_times:
            return 0
        return sum(self.inference_times) / len(self.inference_times) * 1000
    
    def get_classes(self):
        """Get model class names."""
        return self.class_names
    
    def get_info(self):
        """Get model information."""
        return {
            'path': self.model_path,
            'type': 'ONNX' if self.use_onnx else 'PyTorch',
            'classes': list(self.class_names.values()),
            'num_classes': len(self.class_names),
            'loaded': self.loaded,
            'device': self.device,
            'confidence_threshold': self.confidence,
            'avg_inference_ms': self.get_avg_inference_ms(),
            'fps': self.get_fps()
        }


def main():
    """Test detector standalone."""
    logging.basicConfig(level=logging.INFO)
    
    parser = argparse.ArgumentParser(description="Textile Defect Detector")
    parser.add_argument("--model", type=str, default="models/Final.pt", help="Model path")
    parser.add_argument("--confidence", type=float, default=0.7, help="Confidence threshold")
    parser.add_argument("--source", type=str, default="0", help="Video source (0 for webcam)")
    args = parser.parse_args()
    
    # Config
    config = {
        'model': {
            'path': args.model,
            'confidence_threshold': args.confidence,
            'iou_threshold': 0.45,
            'device': 'cpu'
        },
        'performance': {
            'resize_for_detection': True,
            'detection_size': 640
        }
    }
    
    # Load detector
    detector = TextileDefectDetector(config)
    detector.load()
    
    print(f"Model info: {detector.get_info()}")
    
    # Open video source
    if args.source.isdigit():
        cap = cv2.VideoCapture(int(args.source))
    else:
        cap = cv2.VideoCapture(args.source)
    
    if not cap.isOpened():
        print("Error: Could not open video source")
        return
    
    print("Press 'q' to quit")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        # Detect
        detections = detector.detect(frame)
        
        # Draw detections
        for det in detections:
            x1, y1, x2, y2 = det['bbox']
            conf = det['confidence']
            label = f"{det['class_name']}: {conf:.0%}"
            
            color = (0, 0, 255) if conf >= args.confidence else (0, 200, 255)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, label, (x1, y1-5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
        
        # Draw FPS
        fps = detector.get_fps()
        cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Show
        cv2.imshow("Textile Defect Detection", frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
