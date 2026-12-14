import cv2
import numpy as np
import os
from pathlib import Path

# Repository root is three levels above this file: backend/cv_pipeline/detectors/
_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_PATH = _REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"


class PersonDetector:
    def __init__(self, model_path=None):
        # Load the custom YOLOv8 ONNX model via OpenCV DNN.
        # Resolution order: explicit argument > UNISHIELD_MODEL_PATH env var > ml/weights default.
        model_path = Path(model_path or os.environ.get("UNISHIELD_MODEL_PATH") or DEFAULT_MODEL_PATH)
        self.net = None
        if not model_path.exists():
            print(
                f"[PersonDetector] WARNING: model not found at {model_path}. "
                "Run `python scripts/download_weights.py` from the repository root. "
                "Detection is disabled until the model is available."
            )
        else:
            try:
                self.net = cv2.dnn.readNetFromONNX(str(model_path))
                self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            except Exception as e:
                print(f"[PersonDetector] Error loading ONNX model: {e}")

        # Custom mapping based on the 3 major classes hardcoded into the "Big Brain"
        self.class_names = {
            0: "Female", 
            1: "Male_Compliant", 
            2: "Male_Violation"
        }

    def detect(self, frame):
        """
        Detects objects in the frame using the custom YOLOv8 ONNX model.
        Returns a list of bounding boxes: [(x1, y1, x2, y2, confidence, class_id), ...]
        """
        if self.net is None or frame is None:
            return []
            
        h, w = frame.shape[:2]
        
        # YOLOv8 expects 640x640 images. Pad to square to preserve aspect ratio.
        length = max((h, w))
        image = np.zeros((length, length, 3), np.uint8)
        image[0:h, 0:w] = frame
        scale = length / 640.0
        
        blob = cv2.dnn.blobFromImage(image, 1/255.0, (640, 640), swapRB=True, crop=False)
        self.net.setInput(blob)
        outputs = self.net.forward()
        
        # YOLOv8 ONNX output shape is (1, 4 + classes, 8400). Transpose for easier iteration.
        outputs = np.array([cv2.transpose(outputs[0])]) # shape becomes (1, 8400, 11)
        rows = outputs[0].shape[0]
        
        boxes = []
        scores_list = []
        class_ids = []
        
        for i in range(rows):
            classes_scores = outputs[0][i][4:]
            _, max_score, _, max_class_loc = cv2.minMaxLoc(classes_scores)
            
            if max_score > 0.4:
                # YOLOv8 outputs cx, cy, bw, bh
                cx = outputs[0][i][0]
                cy = outputs[0][i][1]
                bw = outputs[0][i][2]
                bh = outputs[0][i][3]
                
                x = int((cx - bw / 2) * scale)
                y = int((cy - bh / 2) * scale)
                width = int(bw * scale)
                height = int(bh * scale)
                
                boxes.append([x, y, width, height])
                scores_list.append(float(max_score))
                class_ids.append(max_class_loc[0]) # OpenCV max_class_loc is (class_idx, 0) for 1D array
                
        # Apply Non-Maxima Suppression
        indices = cv2.dnn.NMSBoxes(boxes, scores_list, 0.4, 0.4)
        
        final_boxes = []
        if len(indices) > 0:
            for i in indices.flatten():
                box = boxes[i]
                
                # YOLO naturally detected the uniform/shirt.
                # Calculate original dimensions
                orig_x1 = box[0]
                orig_y1 = box[1]
                orig_w = box[2]
                orig_h = box[3]
                
                # Expand bounding box upwards to capture the face
                # A person's head is usually right above the torso, roughly 40-50% of the torso height.
                head_expansion = int(orig_h * 0.45)
                
                x1 = max(0, orig_x1)
                y1 = max(0, orig_y1 - head_expansion) # Expanded upwards!
                x2 = min(w, orig_x1 + orig_w)
                y2 = min(h, orig_y1 + orig_h)
                
                # Double check class index bounds
                cls_id = class_ids[i]
                if cls_id < 0 or cls_id > 2:
                    cls_id = 0
                
                final_boxes.append((x1, y1, x2, y2, scores_list[i], cls_id))
                
        return final_boxes
