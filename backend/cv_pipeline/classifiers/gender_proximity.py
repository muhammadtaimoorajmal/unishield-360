import math

class GenderProximityAnalyzer:
    def __init__(self, proximity_threshold_pixels=100):
        self.proximity_threshold = proximity_threshold_pixels

    def calculate_distance(self, box1, box2):
        """Calculate center-to-center distance between two bounding boxes."""
        cx1 = (box1[0] + box1[2]) / 2
        cy1 = (box1[1] + box1[3]) / 2
        cx2 = (box2[0] + box2[2]) / 2
        cy2 = (box2[1] + box2[3]) / 2
        return math.sqrt((cx1 - cx2)**2 + (cy1 - cy2)**2)

    def analyze(self, tracking_data):
        """
        Analyzes a list of tracked persons to find proximity violations.
        tracking_data: [{'track_id': 1, 'box': (x1,y1,x2,y2), 'gender': 'M'}, ...]
        Returns a list of violations.
        """
        violations = []
        n = len(tracking_data)
        for i in range(n):
            for j in range(i + 1, n):
                p1 = tracking_data[i]
                p2 = tracking_data[j]
                dist = self.calculate_distance(p1['box'], p2['box'])
                
                # Check distance and gender difference strictly for Male and Female
                if dist < self.proximity_threshold:
                    genders = {p1.get('gender'), p2.get('gender')}
                    if genders == {'Male', 'Female'}:
                        violations.append({
                            'track_ids': (p1['track_id'], p2['track_id']),
                            'distance': dist,
                            'reason': 'Male/Female close proximity detected',
                            'confidence': 0.85 # mock
                        })
        return violations
