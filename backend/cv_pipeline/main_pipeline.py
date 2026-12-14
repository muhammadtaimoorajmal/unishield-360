import cv2
import threading
import time
import os
from datetime import datetime
from .detectors.person_detector import PersonDetector
from .classifiers.gender_proximity import GenderProximityAnalyzer
from .trackers.byte_tracker import CentroidTracker

import models
from database import SessionLocal

class VideoPipeline:
    def __init__(self, camera_id, source=0):
        self.camera_id = camera_id
        self.source = source
        self.cap = cv2.VideoCapture(source)
        
        self.detector = PersonDetector()
        self.tracker = CentroidTracker(max_disappeared=15, max_distance=150)
        self.proximity_analyzer = GenderProximityAnalyzer(proximity_threshold_pixels=150)
        
        self.running = False
        self.latest_frame = None
        self.latest_annotations = []
        
        # Caches
        self.violation_cooldown = {} # key -> timestamp
        
    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._process_loop)
        self.thread.daemon = True
        self.thread.start()
        
    def stop(self):
        self.running = False
        if hasattr(self, 'thread'):
            self.thread.join()
        self.cap.release()

    def _can_log_violation(self, key, cooldown_seconds=60):
        now = time.time()
        if key in self.violation_cooldown:
            if (now - self.violation_cooldown[key]) < cooldown_seconds:
                return False
        self.violation_cooldown[key] = now
        return True

    def _record_violation(self, v_type, frame, details):
        try:
            db = SessionLocal()
            timestamp = datetime.utcnow().strftime("%Y%md_%H%M%S")
            filename = f"{v_type}_{timestamp}.jpg"
            filepath = os.path.join("static", "violations", filename)
            
            # Save image
            cv2.imwrite(filepath, frame)
            
            # Save DB record
            db_violation = models.Violation(
                type=v_type,
                camera_id=self.camera_id,
                snapshot_path=f"/static/violations/{filename}",
                confidence_score=0.95,
                details=details
            )
            db.add(db_violation)
            db.commit()
        except Exception as e:
            print(f"Failed to record violation: {e}")
        finally:
            if 'db' in locals():
                db.close()

    def _process_loop(self):
        while self.running:
            # Grab all frames in buffer to prevent lagging/dragging
            ret, frame = self.cap.read()
            if not ret:
                time.sleep(0.1)
                continue
            
            # Flip frame horizontally to mirror the webcam
            frame = cv2.flip(frame, 1)
            
            process_frame = cv2.resize(frame, (640, 480))
            detections = self.detector.detect(process_frame)
            tracked_objects = self.tracker.update(detections)
            annotations = []
            
            for obj in tracked_objects:
                x1, y1, x2, y2 = obj['box']
                track_id = obj['track_id']
                
                h, w = process_frame.shape[:2]
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                
                if x2 > x1 and y2 > y1:
                    cls_id = obj.get('class_id', 0)
                    
                    is_compliant = True
                    reason = "Unknown"
                    gender_label = "Unknown"
                    
                    # Based on 3 classes: Female (0), Male_Compliant (1), Male_Violation (2)
                    if cls_id == 0: # Female
                        gender_label = "Female"
                        is_compliant = True
                        reason = "Female standard"
                    elif cls_id == 1: # Male_Compliant
                        gender_label = "Male"
                        is_compliant = True
                        reason = "Uniform OK"
                    elif cls_id == 2: # Male_Violation
                        gender_label = "Male"
                        is_compliant = False
                        reason = "Uniform Violation"
                    else:
                        continue # Ignore anything else
                    
                    obj['compliant'] = is_compliant
                    obj['reason'] = reason
                    obj['gender'] = gender_label
                    
                    # Log Uniform Violation if applicable
                    if not is_compliant:
                        if self._can_log_violation(f"uniform_{track_id}", cooldown_seconds=60):
                            self._record_violation("uniform", process_frame, f"Track ID {track_id}: {reason}")
                    
                    annotations.append(obj)
                    
                    # Draw Bounding Box
                    color = (0, 255, 0) if is_compliant else (0, 0, 255)
                    cv2.rectangle(process_frame, (x1, y1), (x2, y2), color, 2)
                    
                    # Display 'M' or 'F' prominently
                    display_gender = 'M' if gender_label == 'Male' else 'F'
                    
                    # Draw a solid background rectangle for the text to make it extremely visible
                    text_size = cv2.getTextSize(display_gender, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)[0]
                    text_w, text_h = text_size
                    cv2.rectangle(process_frame, (x1, max(0, y1 - text_h - 10)), (x1 + text_w + 10, max(0, y1)), color, -1)
                    
                    # Draw the M or F text inside the solid box
                    cv2.putText(process_frame, display_gender, (x1 + 5, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
            
            # 3. Proximity Violations
            proximity_violations = self.proximity_analyzer.analyze(annotations)
            
            for viol in proximity_violations:
                id1, id2 = viol['track_ids']
                prox_key = tuple(sorted([id1, id2]))
                
                # Check if all participants are uniform compliant
                p1 = next((a for a in annotations if a['track_id'] == id1), None)
                p2 = next((a for a in annotations if a['track_id'] == id2), None)
                
                if p1 and p2:
                    cx1 = int((p1['box'][0] + p1['box'][2])/2)
                    cy1 = int((p1['box'][1] + p1['box'][3])/2)
                    cx2 = int((p2['box'][0] + p2['box'][2])/2)
                    cy2 = int((p2['box'][1] + p2['box'][3])/2)
                    cv2.line(process_frame, (cx1, cy1), (cx2, cy2), (0, 0, 255), 2)
                    cv2.putText(process_frame, "PROXIMITY WARNING", (min(cx1, cx2), min(cy1, cy2)-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
                    
                    # Log proximity purely based on gender (Uniform compliance is independent)
                    if self._can_log_violation(f"proximity_{prox_key}", cooldown_seconds=60):
                        self._record_violation("proximity", process_frame, f"Gender mixing violation between {p1['gender']} and {p2['gender']} (IDs: {id1}, {id2})")

            self.latest_frame = process_frame
            self.latest_annotations = {
                'objects': annotations,
                'proximity_violations': proximity_violations
            }
