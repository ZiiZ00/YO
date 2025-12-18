#!/usr/bin/env python3
"""
Textile Defect Detection System for Raspberry Pi 4 64-bit
==========================================================
YOLO/ONNX Runtime + Flask Web Server with Adjustable Threshold
Buzzer ON when defect detected (confidence >= threshold), OFF when not detected
LCD displays defect type and confidence

Model: Final.pt from https://github.com/ZiiZ00/YO.git
"""

import cv2
import numpy as np
import time
import sys
import os
from threading import Thread, Lock
from flask import Flask, Response, render_template_string, jsonify, request
from datetime import datetime

# --- CONFIGURATION ---
MODEL_PATH_PT = "models/Final.pt"
MODEL_PATH_ONNX = "models/Final.onnx"
BUZZER_PIN = 17
LCD_I2C_ADDRESS = 0x27
INPUT_WIDTH = 640
INPUT_HEIGHT = 640

# Textile defect class names (update based on your model)
CLASS_NAMES = [
    "defect",       # Generic defect
    "hole",         # Hole in textile
    "stain",        # Stain/spot
    "tear",         # Tear/rip
    "contamination", # Foreign material
    "weaving_defect", # Weaving issues
    "color_defect",   # Color inconsistency
]

WEB_PORT = 5000

# --- ADJUSTABLE THRESHOLD (default 0.7 = 70%) ---
confidence_threshold = 0.7
threshold_lock = Lock()

# --- GLOBAL STATE ---
current_frame = None
frame_lock = Lock()
buzzer_state = False
lcd_message = ["No Defects", "System Ready"]
lcd_lock = Lock()
detection_running = True
detection_lock = Lock()
detection_info = {"count": 0, "fps": 0, "detections": [], "threshold": 0.7, "running": True}

# --- FLASK APP ---
app = Flask(__name__)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Textile Defect Detection</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="refresh" content="30">
    <style>
        * { box-sizing: border-box; }
        body { 
            font-family: Arial, sans-serif; 
            background: #1a1a2e; 
            color: white; 
            margin: 0; 
            padding: 10px;
            text-align: center;
        }
        h1 { color: #00ff88; margin: 10px 0; font-size: 1.5em; }
        .container { max-width: 900px; margin: 0 auto; }
        .video-container { 
            background: #16213e; 
            padding: 5px; 
            border-radius: 10px;
            margin: 10px 0;
        }
        img { max-width: 100%; border-radius: 5px; }
        .status { 
            padding: 12px; 
            border-radius: 10px; 
            margin: 8px 0;
            font-size: 16px;
            font-weight: bold;
        }
        .buzzer-on { background: #ff4444; animation: pulse 0.5s infinite; }
        .buzzer-off { background: #44aa44; }
        @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.7} }
        .info { 
            display: flex; 
            justify-content: space-around; 
            flex-wrap: wrap;
        }
        .info-box { 
            background: #16213e; 
            padding: 10px 20px; 
            border-radius: 10px; 
            margin: 5px;
            min-width: 100px;
        }
        .info-value { font-size: 20px; color: #00ff88; }
        .threshold-control {
            background: #16213e;
            padding: 15px;
            border-radius: 10px;
            margin: 10px 0;
        }
        .slider-container {
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 10px;
            margin: 10px 0;
        }
        input[type="range"] {
            width: 200px;
            height: 20px;
        }
        .btn {
            padding: 12px 24px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: bold;
            margin: 5px;
            transition: transform 0.1s;
        }
        .btn:hover { transform: scale(1.05); }
        .btn-start { background: #44aa44; color: white; }
        .btn-stop { background: #ff4444; color: white; }
        .btn-shutdown { background: #ff8800; color: white; }
        .control-panel {
            background: #16213e;
            padding: 15px;
            border-radius: 10px;
            margin: 10px 0;
        }
        .system-status {
            padding: 8px 16px;
            border-radius: 5px;
            display: inline-block;
        }
        .running { background: #44aa44; }
        .stopped { background: #ff4444; }
        .lcd-display {
            background: #1a472a;
            color: #00ff00;
            font-family: 'Courier New', monospace;
            padding: 15px;
            border-radius: 10px;
            margin: 10px 0;
            border: 3px solid #333;
        }
        .lcd-line {
            font-size: 18px;
            letter-spacing: 2px;
        }
        .defect-list {
            background: #16213e;
            padding: 15px;
            border-radius: 10px;
            margin: 10px 0;
            text-align: left;
        }
        .defect-item {
            background: #ff4444;
            color: white;
            padding: 8px 12px;
            margin: 5px 0;
            border-radius: 5px;
            display: flex;
            justify-content: space-between;
        }
    </style>
    <script>
        function updateStatus() {
            fetch('/status')
                .then(response => response.json())
                .then(data => {
                    document.getElementById('buzzer-status').className = 
                        'status ' + (data.buzzer_on ? 'buzzer-on' : 'buzzer-off');
                    document.getElementById('buzzer-status').innerText = 
                        'BUZZER: ' + (data.buzzer_on ? '🔔 ON - DEFECT DETECTED!' : '🔕 OFF - No Defects');
                    document.getElementById('fps').innerText = data.fps.toFixed(1);
                    document.getElementById('detections').innerText = data.detection_count;
                    document.getElementById('threshold-display').innerText = (data.threshold * 100).toFixed(0) + '%';
                    document.getElementById('threshold-slider').value = data.threshold * 100;
                    
                    // Update LCD display
                    if (data.lcd_line1) {
                        document.getElementById('lcd-line1').innerText = data.lcd_line1;
                    }
                    if (data.lcd_line2) {
                        document.getElementById('lcd-line2').innerText = data.lcd_line2;
                    }
                    
                    // Update defect list
                    var defectList = document.getElementById('defect-list');
                    if (data.detections && data.detections.length > 0) {
                        var html = '';
                        data.detections.forEach(function(det) {
                            html += '<div class="defect-item">' +
                                    '<span>' + det.class_name + '</span>' +
                                    '<span>' + (det.confidence * 100).toFixed(1) + '%</span>' +
                                    '</div>';
                        });
                        defectList.innerHTML = html;
                    } else {
                        defectList.innerHTML = '<p style="color:#888">No defects detected</p>';
                    }
                    
                    // Update system status
                    var systemStatus = document.getElementById('system-status');
                    systemStatus.className = 'system-status ' + (data.running ? 'running' : 'stopped');
                    systemStatus.innerText = data.running ? '🟢 DETECTION RUNNING' : '🔴 DETECTION STOPPED';
                    
                    var toggleBtn = document.getElementById('toggle-btn');
                    toggleBtn.className = 'btn ' + (data.running ? 'btn-stop' : 'btn-start');
                    toggleBtn.innerText = data.running ? '⏹ STOP DETECTION' : '▶ START DETECTION';
                });
        }
        
        function toggleDetection() {
            fetch('/toggle_detection', {method: 'POST'})
                .then(response => response.json())
                .then(data => {
                    console.log('Detection toggled:', data.running);
                });
        }
        
        function shutdownSystem() {
            if (confirm('Are you sure you want to shutdown the Raspberry Pi?')) {
                fetch('/shutdown', {method: 'POST'})
                    .then(() => alert('Shutting down...'))
                    .catch(() => alert('Shutdown initiated'));
            }
        }
        
        function setThreshold(value) {
            var threshold = value / 100;
            fetch('/set_threshold', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({threshold: threshold})
            }).then(() => {
                document.getElementById('threshold-display').innerText = value + '%';
            });
        }
        
        function presetThreshold(value) {
            document.getElementById('threshold-slider').value = value;
            setThreshold(value);
        }
        
        setInterval(updateStatus, 500);
    </script>
</head>
<body>
    <div class="container">
        <h1>🧵 Textile Defect Detection</h1>
        
        <div class="control-panel">
            <div id="system-status" class="system-status running">🟢 DETECTION RUNNING</div>
            <div style="margin-top: 10px;">
                <button id="toggle-btn" class="btn btn-stop" onclick="toggleDetection()">⏹ STOP DETECTION</button>
                <button class="btn btn-shutdown" onclick="shutdownSystem()">⏻ SHUTDOWN PI</button>
            </div>
        </div>
        
        <div id="buzzer-status" class="status buzzer-off">🔕 BUZZER: OFF - No Defects</div>
        
        <!-- LCD Display Simulation -->
        <div class="lcd-display">
            <div class="lcd-line" id="lcd-line1">No Defects</div>
            <div class="lcd-line" id="lcd-line2">System Ready</div>
        </div>
        
        <div class="threshold-control">
            <div style="margin-bottom: 10px;">⚙️ <b>Confidence Threshold</b></div>
            <div class="slider-container">
                <span>50%</span>
                <input type="range" id="threshold-slider" min="50" max="95" value="70" 
                       onchange="setThreshold(this.value)">
                <span>95%</span>
                <span id="threshold-display" style="margin-left:10px; font-weight:bold; color:#00ff88;">70%</span>
            </div>
            <div style="margin-top: 10px;">
                <button class="btn" style="background:#666" onclick="presetThreshold(50)">50%</button>
                <button class="btn" style="background:#666" onclick="presetThreshold(70)">70%</button>
                <button class="btn" style="background:#666" onclick="presetThreshold(80)">80%</button>
                <button class="btn" style="background:#666" onclick="presetThreshold(90)">90%</button>
            </div>
        </div>
        
        <div class="video-container">
            <img src="/video_feed" alt="Live Feed">
        </div>
        
        <div class="defect-list">
            <h3>🎯 Detected Defects</h3>
            <div id="defect-list">
                <p style="color:#888">No defects detected</p>
            </div>
        </div>
        
        <div class="info">
            <div class="info-box">
                <div>FPS</div>
                <div class="info-value" id="fps">0</div>
            </div>
            <div class="info-box">
                <div>Detections</div>
                <div class="info-value" id="detections">0</div>
            </div>
        </div>
        
        <p style="color: #888; font-size: 12px; margin-top: 15px;">
            Raspberry Pi 4 | GPIO17 Buzzer | I2C LCD | YOLO Detection
        </p>
    </div>
</body>
</html>
"""


# --- FLASK ROUTES ---
@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/status')
def status():
    with threshold_lock:
        thresh = confidence_threshold
    with detection_lock:
        running = detection_running
    with lcd_lock:
        lcd_line1 = lcd_message[0]
        lcd_line2 = lcd_message[1]
    return jsonify({
        'buzzer_on': buzzer_state,
        'fps': detection_info['fps'],
        'detection_count': detection_info['count'],
        'detections': detection_info['detections'],
        'threshold': thresh,
        'running': running,
        'lcd_line1': lcd_line1,
        'lcd_line2': lcd_line2
    })


@app.route('/toggle_detection', methods=['POST'])
def toggle_detection():
    global detection_running, buzzer_state
    with detection_lock:
        detection_running = not detection_running
        running = detection_running
    if not running:
        buzzer_off()
        buzzer_state = False
        update_lcd("Detection", "STOPPED")
    else:
        update_lcd("Detection", "RUNNING")
    print(f"🔄 Detection {'STARTED' if running else 'STOPPED'}")
    return jsonify({'success': True, 'running': running})


@app.route('/start_detection', methods=['POST'])
def start_detection():
    global detection_running
    with detection_lock:
        detection_running = True
    update_lcd("Detection", "STARTED")
    print("▶ Detection STARTED")
    return jsonify({'success': True, 'running': True})


@app.route('/stop_detection', methods=['POST'])
def stop_detection():
    global detection_running, buzzer_state
    with detection_lock:
        detection_running = False
    buzzer_off()
    buzzer_state = False
    update_lcd("Detection", "STOPPED")
    print("⏹ Detection STOPPED")
    return jsonify({'success': True, 'running': False})


@app.route('/shutdown', methods=['POST'])
def shutdown():
    global detection_running, buzzer_state
    with detection_lock:
        detection_running = False
    buzzer_off()
    buzzer_state = False
    update_lcd("SHUTDOWN", "Goodbye!")
    print("⏻ SHUTDOWN requested")
    import subprocess
    subprocess.Popen(['sudo', 'shutdown', '-h', 'now'])
    return jsonify({'success': True, 'message': 'Shutting down...'})


@app.route('/reboot', methods=['POST'])
def reboot():
    global detection_running, buzzer_state
    with detection_lock:
        detection_running = False
    buzzer_off()
    buzzer_state = False
    update_lcd("REBOOT", "Please wait...")
    print("🔄 REBOOT requested")
    import subprocess
    subprocess.Popen(['sudo', 'reboot'])
    return jsonify({'success': True, 'message': 'Rebooting...'})


@app.route('/set_threshold', methods=['POST'])
def set_threshold():
    global confidence_threshold
    data = request.get_json()
    new_threshold = float(data.get('threshold', 0.7))
    new_threshold = max(0.5, min(0.95, new_threshold))  # Clamp between 50-95%
    with threshold_lock:
        confidence_threshold = new_threshold
    print(f"⚙️ Threshold changed to: {new_threshold*100:.0f}%")
    return jsonify({'success': True, 'threshold': new_threshold})


@app.route('/get_threshold')
def get_threshold():
    with threshold_lock:
        thresh = confidence_threshold
    return jsonify({'threshold': thresh})


def generate_frames():
    global current_frame
    while True:
        with frame_lock:
            if current_frame is None:
                time.sleep(0.05)
                continue
            frame = current_frame.copy()
        
        # Lower quality for faster streaming
        ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ret:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        time.sleep(0.05)  # ~20fps stream


@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')


# --- HARDWARE SETUP ---
# Buzzer
buzzer = None
try:
    from gpiozero import Buzzer
    buzzer = Buzzer(BUZZER_PIN)
    print(f"✓ Buzzer initialized on GPIO{BUZZER_PIN}")
except ImportError:
    print("⚠ gpiozero not installed - buzzer disabled")
except Exception as e:
    print(f"⚠ GPIO error: {e}")


def buzzer_on():
    if buzzer:
        buzzer.on()


def buzzer_off():
    if buzzer:
        buzzer.off()


# LCD Display
lcd = None
try:
    from RPLCD.i2c import CharLCD
    lcd = CharLCD(
        i2c_expander='PCF8574',
        address=LCD_I2C_ADDRESS,
        port=1,
        cols=16,
        rows=2,
        dotsize=8,
        charmap='A02',
        auto_linebreaks=True
    )
    lcd.clear()
    lcd.write_string("Textile Defect")
    lcd.crlf()
    lcd.write_string("System Ready")
    print(f"✓ LCD initialized at 0x{LCD_I2C_ADDRESS:02X}")
except ImportError:
    print("⚠ RPLCD not installed - LCD disabled")
except Exception as e:
    print(f"⚠ LCD error: {e}")


def update_lcd(line1: str, line2: str = ""):
    """Update LCD display and global state"""
    global lcd_message
    with lcd_lock:
        lcd_message = [line1[:16], line2[:16]]
    
    if lcd:
        try:
            lcd.home()
            lcd.write_string(line1[:16].ljust(16))
            lcd.crlf()
            lcd.write_string(line2[:16].ljust(16))
        except Exception as e:
            print(f"LCD write error: {e}")


# --- LOAD MODEL ---
model = None
use_onnx = False
session = None
input_name = None
output_names = None


def load_model():
    """Load YOLO model (PyTorch or ONNX)"""
    global model, use_onnx, session, input_name, output_names
    
    # Try ONNX first (faster on Raspberry Pi)
    if os.path.exists(MODEL_PATH_ONNX):
        try:
            import onnxruntime as ort
            session = ort.InferenceSession(MODEL_PATH_ONNX, providers=['CPUExecutionProvider'])
            input_name = session.get_inputs()[0].name
            output_names = [o.name for o in session.get_outputs()]
            use_onnx = True
            print(f"✓ ONNX model loaded: {MODEL_PATH_ONNX}")
            return True
        except Exception as e:
            print(f"⚠ ONNX load failed: {e}")
    
    # Fall back to PyTorch
    if os.path.exists(MODEL_PATH_PT):
        try:
            from ultralytics import YOLO
            model = YOLO(MODEL_PATH_PT)
            use_onnx = False
            print(f"✓ PyTorch model loaded: {MODEL_PATH_PT}")
            
            # Warm up model
            print("  Warming up model...")
            dummy = np.zeros((INPUT_HEIGHT, INPUT_WIDTH, 3), dtype=np.uint8)
            model.predict(dummy, verbose=False)
            
            return True
        except Exception as e:
            print(f"✗ PyTorch model load failed: {e}")
    
    # Check for model in root directory
    alt_paths = ["Final.pt", "best.pt", "../Final.pt"]
    for alt in alt_paths:
        if os.path.exists(alt):
            try:
                from ultralytics import YOLO
                model = YOLO(alt)
                use_onnx = False
                print(f"✓ PyTorch model loaded: {alt}")
                return True
            except:
                pass
    
    print("✗ No model found!")
    return False


# --- PREPROCESSING ---
def preprocess(frame):
    """Preprocess frame for inference"""
    # Resize to model input size
    resized = cv2.resize(frame, (INPUT_WIDTH, INPUT_HEIGHT))
    
    if use_onnx:
        # ONNX: NCHW format, normalized
        blob = resized.astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))  # HWC to CHW
        blob = np.expand_dims(blob, axis=0)   # Add batch dimension
        return blob
    else:
        return resized


# --- POST-PROCESSING ---
def postprocess(outputs, frame_width, frame_height, conf_threshold=0.5):
    """Post-process ONNX model outputs"""
    detections = []
    
    # YOLO output format: [batch, num_detections, 5+num_classes]
    # Each detection: [x_center, y_center, width, height, confidence, class_probs...]
    output = outputs[0]
    
    if len(output.shape) == 3:
        output = output[0]  # Remove batch dimension
    
    # Transpose if needed (YOLO v8 format)
    if output.shape[0] < output.shape[1]:
        output = output.T
    
    for detection in output:
        # Get class scores
        if len(detection) > 5:
            class_scores = detection[4:]
            class_id = np.argmax(class_scores)
            confidence = class_scores[class_id]
        else:
            confidence = detection[4]
            class_id = 0
        
        if confidence >= conf_threshold:
            # Get bounding box
            x_center, y_center, width, height = detection[:4]
            
            # Convert to pixel coordinates
            x1 = int((x_center - width / 2) * frame_width / INPUT_WIDTH)
            y1 = int((y_center - height / 2) * frame_height / INPUT_HEIGHT)
            x2 = int((x_center + width / 2) * frame_width / INPUT_WIDTH)
            y2 = int((y_center + height / 2) * frame_height / INPUT_HEIGHT)
            
            # Clamp to frame bounds
            x1 = max(0, min(x1, frame_width))
            y1 = max(0, min(y1, frame_height))
            x2 = max(0, min(x2, frame_width))
            y2 = max(0, min(y2, frame_height))
            
            # Get class name
            if class_id < len(CLASS_NAMES):
                class_name = CLASS_NAMES[class_id]
            else:
                class_name = f"defect_{class_id}"
            
            detections.append({
                'class_name': class_name,
                'class_id': int(class_id),
                'confidence': float(confidence),
                'bbox': [x1, y1, x2, y2]
            })
    
    return detections


# --- CAMERA SETUP ---
def init_camera():
    """Initialize camera (Pi Camera or USB)"""
    camera_type = None
    camera = None
    
    # Try PiCamera2 first
    try:
        from picamera2 import Picamera2
        camera = Picamera2()
        config = camera.create_preview_configuration(
            main={"size": (640, 480), "format": "RGB888"},
            buffer_count=4
        )
        camera.configure(config)
        camera.start()
        time.sleep(1)  # Camera warmup
        camera_type = 'picamera2'
        print("✓ Pi Camera 2 initialized")
        return camera_type, camera
    except Exception as e:
        print(f"⚠ Pi Camera failed: {e}")
    
    # Fall back to USB camera
    try:
        camera = cv2.VideoCapture(0)
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        camera.set(cv2.CAP_PROP_FPS, 30)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        
        if camera.isOpened():
            camera_type = 'usb'
            print("✓ USB Camera initialized")
            return camera_type, camera
    except Exception as e:
        print(f"✗ USB Camera failed: {e}")
    
    return None, None


def read_frame(camera_type, camera):
    """Read frame from camera"""
    if camera_type == 'picamera2':
        frame = camera.capture_array()
        return True, cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
    else:
        return camera.read()


# --- DETECTION LOOP ---
def detection_loop(camera_type, camera):
    global current_frame, buzzer_state, detection_info, confidence_threshold, detection_running
    
    frame_count = 0
    fps = 0
    fps_start = time.time()
    total_detections = 0
    
    print("\n" + "="*60)
    print("Detection loop started")
    print(f"Web interface: http://<raspberry_pi_ip>:{WEB_PORT}")
    print("="*60 + "\n")
    
    while True:
        try:
            # Check if detection is running
            with detection_lock:
                running = detection_running
            
            ret, frame = read_frame(camera_type, camera)
            if not ret or frame is None:
                time.sleep(0.01)
                continue
            
            frame_count += 1
            h, w = frame.shape[:2]
            
            # Get current threshold
            with threshold_lock:
                thresh = confidence_threshold
            
            if running:
                # Run inference
                if use_onnx:
                    input_tensor = preprocess(frame)
                    outputs = session.run(output_names, {input_name: input_tensor})
                    detections = postprocess(outputs, w, h, conf_threshold=0.3)
                else:
                    results = model.predict(
                        frame,
                        conf=0.3,
                        iou=0.45,
                        verbose=False,
                        device='cpu'
                    )
                    detections = []
                    for result in results:
                        boxes = result.boxes
                        if boxes is not None:
                            for box in boxes:
                                cls_id = int(box.cls[0])
                                conf = float(box.conf[0])
                                bbox = box.xyxy[0].tolist()
                                
                                if cls_id < len(CLASS_NAMES):
                                    class_name = CLASS_NAMES[cls_id]
                                else:
                                    class_name = model.names.get(cls_id, f"defect_{cls_id}")
                                
                                detections.append({
                                    'class_name': class_name,
                                    'class_id': cls_id,
                                    'confidence': conf,
                                    'bbox': [int(b) for b in bbox]
                                })
                
                # Filter for buzzer (only >= threshold)
                high_conf = [d for d in detections if d['confidence'] >= thresh]
                
                # Buzzer control and LCD update
                if len(high_conf) > 0:
                    if not buzzer_state:
                        buzzer_on()
                        buzzer_state = True
                        best = max(high_conf, key=lambda x: x['confidence'])
                        print(f"🔔 BUZZER ON: {best['class_name']} ({best['confidence']*100:.0f}%)")
                    
                    # Update LCD with defect type
                    best = max(high_conf, key=lambda x: x['confidence'])
                    update_lcd(
                        f"DEFECT:{best['class_name'][:8]}",
                        f"Conf:{best['confidence']*100:.0f}% N:{len(high_conf)}"
                    )
                    total_detections += 1
                else:
                    if buzzer_state:
                        buzzer_off()
                        buzzer_state = False
                        print(f"🔕 BUZZER OFF: No defect >= {thresh*100:.0f}%")
                    update_lcd("No Defects", f"Thresh:{thresh*100:.0f}%")
                
                # Draw detections on frame
                for det in detections:
                    x1, y1, x2, y2 = det['bbox']
                    conf = det['confidence']
                    
                    # Color based on threshold
                    if conf >= thresh:
                        color = (0, 0, 255)  # Red for above threshold
                        thickness = 3
                    else:
                        color = (0, 200, 255)  # Yellow for below threshold
                        thickness = 1
                    
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
                    
                    # Label
                    label = f"{det['class_name']}: {conf*100:.0f}%"
                    cv2.putText(frame, label, (x1, y1-5), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
                
                # Draw buzzer status
                status_color = (0, 0, 255) if buzzer_state else (0, 255, 0)
                status_text = "BUZZER ON - DEFECT!" if buzzer_state else "BUZZER OFF"
                cv2.putText(frame, status_text, (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.8, status_color, 2)
                
                # Update detection info
                detection_info['detections'] = high_conf
                detection_info['count'] = total_detections
                
            else:
                # Detection paused
                cv2.putText(frame, "DETECTION PAUSED", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 165, 255), 2)
            
            # Calculate FPS
            if frame_count % 30 == 0:
                fps = 30 / (time.time() - fps_start)
                fps_start = time.time()
                detection_info['fps'] = fps
            
            # Draw FPS
            cv2.putText(frame, f"FPS: {fps:.1f}", (w - 120, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            
            # Update global frame for streaming
            with frame_lock:
                current_frame = frame.copy()
            
        except Exception as e:
            print(f"Detection error: {e}")
            time.sleep(0.1)


# --- MAIN ---
def main():
    global confidence_threshold
    
    print("\n" + "="*60)
    print("TEXTILE DEFECT DETECTION SYSTEM")
    print("="*60)
    print(f"Model PT:   {MODEL_PATH_PT}")
    print(f"Model ONNX: {MODEL_PATH_ONNX}")
    print(f"Buzzer:     GPIO{BUZZER_PIN}")
    print(f"LCD:        0x{LCD_I2C_ADDRESS:02X}")
    print(f"Threshold:  {confidence_threshold*100:.0f}%")
    print(f"Web Port:   {WEB_PORT}")
    print("="*60 + "\n")
    
    if not load_model():
        print("ERROR: Failed to load model!")
        print("Please ensure Final.pt is in the models/ directory")
        sys.exit(1)
    
    camera_type, camera = init_camera()
    if camera is None:
        print("ERROR: Camera failed!")
        print("Run: sudo pkill -9 libcamera && sudo reboot")
        sys.exit(1)
    
    # Test buzzer
    if buzzer:
        print("Testing buzzer...")
        buzzer_on()
        time.sleep(0.15)
        buzzer_off()
    
    # Update LCD
    update_lcd("System Ready", "Starting...")
    
    # Start detection thread
    Thread(target=detection_loop, args=(camera_type, camera), daemon=True).start()
    
    # Start web server
    try:
        print(f"\n🌐 Web server: http://<raspberry_pi_ip>:{WEB_PORT}")
        app.run(host='0.0.0.0', port=WEB_PORT, threaded=True, debug=False)
    except KeyboardInterrupt:
        pass
    finally:
        buzzer_off()
        update_lcd("System", "Stopped")
        if camera_type == 'picamera2':
            camera.stop()
            camera.close()
        else:
            camera.release()
        print("✓ System stopped")


if __name__ == "__main__":
    main()
