import cv2
import numpy as np
import time
import sqlite3
import os
from datetime import datetime
from ultralytics import YOLO
from sort import Sort

# ================= CONFIGURATION =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO_FILE = os.path.join(BASE_DIR, "traffic.mp4")

# Speed & density settings
PIXELS_PER_METER = 10.0
SPEED_LIMIT = 60
DENSITY_THRESHOLD = 10

# Process every frame (no skipping) but reduce resolution
FRAME_WIDTH = 640
FRAME_HEIGHT = 480

# Lane ROIs – YOU MUST ADAPT THESE COORDINATES!
LANES = {
    'north': [100, 200, 300, 400],
    'south': [400, 200, 600, 400],
    'east':  [200, 100, 400, 300],
    'west':  [200, 300, 400, 500]
}
# =================================================

class TrafficDetector:
    def __init__(self):
        print(f"Looking for video at: {VIDEO_FILE}")
        if not os.path.exists(VIDEO_FILE):
            print(f"ERROR: Video file not found at {VIDEO_FILE}")
            exit(1)
        self.cap = cv2.VideoCapture(VIDEO_FILE)
        if not self.cap.isOpened():
            print("ERROR: Could not open video.")
            exit(1)
        print("Video opened successfully.")

        self.model = YOLO('yolov8n.pt')
        print("YOLO model loaded.")
        self.tracker = Sort()
        self.vehicles_info = {}
        self.lane_counts = {lane: 0 for lane in LANES}
        self.frame = None
        self.running = True
        self.alerts = []
        self.init_db()
        os.makedirs('snapshots', exist_ok=True)
        print("Detector initialized.")

    def init_db(self):
        conn = sqlite3.connect('traffic.db')
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS violations
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      plate TEXT,
                      speed REAL,
                      timestamp TEXT,
                      image_path TEXT)''')
        conn.commit()
        conn.close()

    def log_violation(self, plate, speed, image):
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        image_path = f'snapshots/{timestamp}_{plate}.jpg'
        cv2.imwrite(image_path, image)
        conn = sqlite3.connect('traffic.db')
        c = conn.cursor()
        c.execute("INSERT INTO violations (plate, speed, timestamp, image_path) VALUES (?,?,?,?)",
                  (plate, speed, timestamp, image_path))
        conn.commit()
        conn.close()

    def estimate_speed(self, track_id, bbox):
        x1, y1, x2, y2 = bbox
        centroid = ((x1+x2)//2, (y1+y2)//2)
        now = time.time()
        if track_id in self.vehicles_info:
            prev = self.vehicles_info[track_id]
            dx = centroid[0] - prev['pos'][0]
            dy = centroid[1] - prev['pos'][1]
            dist_pixels = np.sqrt(dx**2 + dy**2)
            dt = now - prev['time']
            if dt > 0:
                speed_mps = (dist_pixels / PIXELS_PER_METER) / dt
                speed_kmh = speed_mps * 3.6
                self.vehicles_info[track_id]['pos'] = centroid
                self.vehicles_info[track_id]['time'] = now
                return speed_kmh
        else:
            self.vehicles_info[track_id] = {'pos': centroid, 'time': now}
        return 0

    def get_lane_for_bbox(self, bbox):
        x1, y1, x2, y2 = bbox
        cx = (x1+x2)//2
        cy = (y1+y2)//2
        for lane, (lx1, ly1, lx2, ly2) in LANES.items():
            if lx1 <= cx <= lx2 and ly1 <= cy <= ly2:
                return lane
        return None

    def run(self):
        print("Detector thread started.")
        frame_count = 0
        while self.running:
            try:
                ret, frame = self.cap.read()
                if not ret:
                    print("End of video. Restarting...")
                    time.sleep(1)
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue

                frame_count += 1
                frame = cv2.resize(frame, (FRAME_WIDTH, FRAME_HEIGHT))

                # ===== DEBUG: Draw lane ROIs (uncomment to calibrate) =====
                # for lane, (x1,y1,x2,y2) in LANES.items():
                #     cv2.rectangle(frame, (x1,y1), (x2,y2), (255,0,0), 2)
                #     cv2.putText(frame, lane, (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,0,0), 2)
                # ==========================================================

                # Detect vehicles
                results = self.model(frame, classes=[2,3,5,7])
                detections = []
                for box in results[0].boxes:
                    x1,y1,x2,y2 = box.xyxy[0].tolist()
                    conf = box.conf[0].item()
                    if conf > 0.5:
                        detections.append([x1,y1,x2,y2,conf])
                dets = np.array(detections) if detections else np.empty((0,5))

                tracks = self.tracker.update(dets)
                self.lane_counts = {lane: 0 for lane in LANES}

                for track in tracks:
                    x1,y1,x2,y2,track_id = track.astype(int)
                    speed = self.estimate_speed(track_id, (x1,y1,x2,y2))
                    lane = self.get_lane_for_bbox((x1,y1,x2,y2))
                    if lane:
                        self.lane_counts[lane] += 1

                    # Draw bounding box and speed
                    cv2.rectangle(frame, (x1,y1), (x2,y2), (0,255,0), 2)
                    cv2.putText(frame, f"ID:{track_id} {speed:.1f}km/h", (x1,y1-10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,0), 2)

                    if speed > SPEED_LIMIT:
                        cv2.putText(frame, "OVERSPEED!", (x1,y2+20),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,0,255), 2)

                # Density alert
                total = sum(self.lane_counts.values())
                if total > DENSITY_THRESHOLD:
                    alert = f"High density: {total} vehicles"
                    if alert not in self.alerts[-5:]:
                        self.alerts.append(alert)

                # Traffic lights – only one green at a time
                if self.lane_counts:
                    max_count = max(self.lane_counts.values()) if self.lane_counts else 0
                    green_given = False
                    for i, (lane, count) in enumerate(self.lane_counts.items()):
                        if count == 0:
                            color = (128, 128, 128)          # off (grey)
                        elif count == max_count and not green_given:
                            color = (0, 255, 0)              # green
                            green_given = True
                        else:
                            color = (0, 0, 255)              # red
                        cv2.circle(frame, (50 + 60*i, 50), 15, color, -1)
                        cv2.putText(frame, lane, (40 + 60*i, 30),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,255), 1)

                self.frame = frame
                time.sleep(0.01)

            except Exception as e:
                print(f"Error in detector loop: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(1)

        self.cap.release()
        print("Detector stopped.")

    def get_stats(self):
        return {
            'counts': self.lane_counts,
            'total': sum(self.lane_counts.values()),
            'alerts': self.alerts[-5:],
            'lights': {lane: 'green' if count == max(self.lane_counts.values() or [0]) and count>0 else ('red' if count>0 else 'off')
                       for lane, count in self.lane_counts.items()}
        }

    def get_frame(self):
        return self.frame