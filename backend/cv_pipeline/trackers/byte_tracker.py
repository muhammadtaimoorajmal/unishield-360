import math
from collections import OrderedDict

class CentroidTracker:
    def __init__(self, max_disappeared=30, max_distance=100):
        self.next_id = 1
        self.objects = OrderedDict()
        self.disappeared = OrderedDict()
        
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance

    def register(self, centroid, box, conf, class_id):
        self.objects[self.next_id] = {'centroid': centroid, 'box': box, 'conf': conf, 'class_id': class_id}
        self.disappeared[self.next_id] = 0
        self.next_id += 1

    def deregister(self, object_id):
        del self.objects[object_id]
        del self.disappeared[object_id]

    def update(self, detections):
        """
        Takes detections [(x1, y1, x2, y2, conf, class_id), ...]
        Returns tracked objects [{'track_id': 1, 'box': (x1, y1, x2, y2), 'conf': conf, 'class_id': class_id}, ...]
        """
        if len(detections) == 0:
            for object_id in list(self.disappeared.keys()):
                self.disappeared[object_id] += 1
                if self.disappeared[object_id] > self.max_disappeared:
                    self.deregister(object_id)
            
            # Return current active objects but format them like detections
            tracked_objects = []
            for track_id, data in self.objects.items():
                if self.disappeared[track_id] == 0: # only return active ones
                    tracked_objects.append({
                        'track_id': track_id,
                        'box': data['box'],
                        'conf': data['conf'],
                        'class_id': data['class_id']
                    })
            return tracked_objects

        input_centroids = []
        input_data = []
        
        for det in detections:
            x1, y1, x2, y2 = det[:4]
            conf = det[4]
            class_id = det[5] if len(det) > 5 else 0
            cx = int((x1 + x2) / 2.0)
            cy = int((y1 + y2) / 2.0)
            input_centroids.append((cx, cy))
            input_data.append({'box': (x1, y1, x2, y2), 'conf': conf, 'class_id': class_id})

        if len(self.objects) == 0:
            for i in range(len(input_centroids)):
                self.register(input_centroids[i], input_data[i]['box'], input_data[i]['conf'], input_data[i]['class_id'])
        else:
            object_ids = list(self.objects.keys())
            object_centroids = [self.objects[oid]['centroid'] for oid in object_ids]

            # Compute distances
            used_rows = set()
            used_cols = set()
            
            # Simple greedy matching
            for i, o_cent in enumerate(object_centroids):
                best_dist = float('inf')
                best_col = -1
                for j, i_cent in enumerate(input_centroids):
                    if j in used_cols:
                        continue
                    
                    dist = math.hypot(o_cent[0] - i_cent[0], o_cent[1] - i_cent[1])
                    if dist < best_dist and dist < self.max_distance:
                        best_dist = dist
                        best_col = j
                
                if best_col != -1:
                    object_id = object_ids[i]
                    self.objects[object_id]['centroid'] = input_centroids[best_col]
                    self.objects[object_id]['box'] = input_data[best_col]['box']
                    self.objects[object_id]['conf'] = input_data[best_col]['conf']
                    self.objects[object_id]['class_id'] = input_data[best_col]['class_id']
                    self.disappeared[object_id] = 0
                    
                    used_rows.add(i)
                    used_cols.add(best_col)

            # Check for disappeared objects
            unused_rows = set(range(len(object_centroids))) - used_rows
            for row in unused_rows:
                object_id = object_ids[row]
                self.disappeared[object_id] += 1
                if self.disappeared[object_id] > self.max_disappeared:
                    self.deregister(object_id)

            # Register new objects
            unused_cols = set(range(len(input_centroids))) - used_cols
            for col in unused_cols:
                self.register(input_centroids[col], input_data[col]['box'], input_data[col]['conf'], input_data[col]['class_id'])

        # Return tracked objects
        tracked_objects = []
        for track_id, data in self.objects.items():
            if self.disappeared[track_id] == 0:
                tracked_objects.append({
                    'track_id': track_id,
                    'box': data['box'],
                    'conf': data['conf'],
                    'class_id': data['class_id']
                })
        
        return tracked_objects
