# UniShield 360 — Backend

The FastAPI service behind UniShield 360. It provides the REST API for attendance and violations, runs the computer-vision pipeline and serves the live MJPEG stream.

> The backend is restructured in **Module 2** (application package, configuration, logging) and **Module 3** (database migrations). See the [roadmap](../docs/roadmap.md).

## Layout

```text
backend/
├── main.py                  App entry point: core routes, static files, live stream, CV thread
├── database.py              SQLAlchemy engine and session factory (SQLite)
├── models.py                ORM models
├── schemas.py               Pydantic schemas
├── routers/
│   └── attendance_router.py Courses, enrollment, sessions, marking, eligibility
├── cv_pipeline/
│   ├── main_pipeline.py     Video capture → detection → tracking → policy rules → events
│   ├── detectors/           YOLOv8n ONNX detector (OpenCV DNN)
│   ├── trackers/            Centroid tracker
│   └── classifiers/         Proximity rule
└── requirements.txt
```

## Running

```bash
# from the repository root, once:
python scripts/download_weights.py

# from backend/:
python -m venv venv
.\venv\Scripts\activate          # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python -m uvicorn main:app --reload
```

- API: <http://127.0.0.1:8000>
- Interactive docs: <http://127.0.0.1:8000/docs>

| Variable | Default | Purpose |
| --- | --- | --- |
| `UNISHIELD_MODEL_PATH` | `../ml/weights/unishield-yolov8n.onnx` | Override the detector model location |

> Run the server from inside `backend/`: the prototype resolves its SQLite database and snapshot folder relative to the working directory. It also opens webcam `0` on startup.
