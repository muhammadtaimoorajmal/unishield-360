# Models

UniShield 360 finds people in camera footage, follows each person from frame to frame, and decides two things about every person it follows: whether they look like a man or a woman, and, for men, whether they are wearing the uniform. Two policies are built on those decisions:

- **Gender mixing.** A man and a woman closer than 5 m for at least 1 second, including walking together, raise one event. The event shows both people.
- **Uniform, men only.** A man who is not wearing a white shirt with grey or black trousers raises an event. Women are never checked for uniform.

Every event is a flag for a human reviewer, never an automatic penalty. Each policy can be tuned or switched off.

This page describes the models behind those decisions, where they come from, how fast and how accurate they are, and how to change the uniform.

## The perception stack

```mermaid
flowchart LR
    F["Camera frame"] --> D["Person detector<br/>YOLOX-tiny"]
    D --> T["ByteTrack<br/>one id per person"]
    T --> Q["Recognition queue<br/>background thread"]
    Q --> R["SigLIP<br/>gender · uniform"]
    R --> E["Evidence per person<br/>last 8 looks"]
    T --> P["Policies<br/>mixing · uniform"]
    E --> P
    P --> V["Events for review"]
```

| Stage | Model or method | Licence |
| --- | --- | --- |
| Person detection | [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) nano, tiny (default) or s, the official ONNX exports, COCO "person" class | Apache-2.0 |
| Tracking | ByteTrack, implemented in UniShield from the paper (Kalman filter, two-stage association with low-score detections) | Part of UniShield |
| Gender and uniform | [SigLIP base-patch16-224](https://huggingface.co/google/siglip-base-patch16-224) (Google), used zero-shot: each person is compared with written descriptions | Apache-2.0 |
| ONNX export of SigLIP | [Xenova/siglip-base-patch16-224](https://huggingface.co/Xenova/siglip-base-patch16-224), pinned to one commit | Apache-2.0 |
| Custom detector (optional) | YOLOv8n trained on the project's policy classes | AGPL-3.0 (Ultralytics) |

None of the default models were trained on student footage, and none of them send data anywhere. They run on the institution's own server.

### How a decision is made

1. **Detect.** YOLOX finds every person in the frame. The frame is scaled to fit the processing size without changing its shape, so portrait phones and 4K cameras are not squashed.
2. **Track.** ByteTrack gives each person a stable id, even through short occlusions. Lost tracks are kept for 30 frames before they are dropped.
3. **Look.** A background thread crops each person from the full-resolution frame and asks SigLIP how well the crop matches these descriptions:
   - *a photo of a man* compared with *a photo of a woman*;
   - the uniform (*white shirt*, *black trousers*, *grey trousers*), compared with other outfits, for the whole body, the upper body and the lower body.

   New people are looked at first, then people who are still undecided. Decided people are checked again every 2 seconds. The video never waits for this thread.
4. **Decide.** Each person keeps their last 8 looks. Gender is decided after 2 looks that agree on average; the uniform after 2 looks that show the clothing. One bad frame cannot flip a decision.
5. **Apply the policies.**
   - **Mixing.** Distance in metres is estimated from the lens's field of view and each person's height in the image, assuming an average height of 1.7 m. A man and a woman closer than the distance setting for the minimum time raise one event per pair.
   - **Uniform.** A man whose uniform score stays below the threshold raises one event.

   Repeated events for the same person are suppressed for the cooldown period.

People who are too small to judge are not judged. Gender needs at least 96 pixels of body height and the uniform needs at least 160. When the legs are cut off by the edge of the frame, only the upper body is used for the uniform.

## Download

The models are not stored in the repository. Download them once from the repository root:

```bash
python scripts/download_models.py              # general + gpu bundles (about 300 MB)
python scripts/download_models.py --list       # every file, its bundle and licence
```

| Bundle | Contents | Size | When to install |
| --- | --- | ---: | --- |
| `general` | YOLOX nano and tiny, SigLIP image encoder (INT8, for CPUs) | 118 MB | Always |
| `gpu` | SigLIP image encoder (FP16, for Intel GPUs and NPUs through OpenVINO) | 186 MB | Machines with Intel graphics |
| `accurate` | YOLOX-s, better for people far from the camera | 36 MB | Wide outdoor views with a GPU |
| `text` | SigLIP text encoder and tokeniser | 223 MB | Only to describe a different uniform |
| `custom` | The custom YOLOv8n policy-class detector | 12 MB | Only with `UNISHIELD_DETECTOR=custom` |
| `custom-training` | PyTorch checkpoints of the custom detector | 13 MB | Only to retrain it |

Every file is checked against a SHA-256 checksum, and a failed download leaves nothing behind. Files go to `models/` in the repository (or `--dest DIR`, matched by `UNISHIELD_MODELS_DIR`). The Docker image already contains the `general` and `custom` bundles.

If a model file is missing, the API still starts. `/health/ready` names the missing files, and the start-up log says which command downloads them.

## Speed

Measured on a laptop with an Intel Core i5-1334U and Iris Xe integrated graphics.

| Stage | Intel GPU (OpenVINO) | CPU (ONNX Runtime) |
| --- | ---: | ---: |
| YOLOX-nano, per frame | 8–9 ms | — |
| YOLOX-tiny, per frame (default) | 13.9 ms | 21.7 ms |
| YOLOX-s, per frame | 53 ms | — |
| SigLIP, per person look (background thread) | 36–41 ms (FP16) | about 77 ms (INT8) |

End to end, the live pipeline on that laptop:

| Setup | Frames per second | Camera to screen |
| --- | ---: | ---: |
| Laptop, Intel GPU, 1080p clip with two people | 27 | 55 ms |
| Laptop, Intel GPU, 4K portrait clip | 24 | 54 ms |
| Docker container, CPU only | 19 | 79 ms |

Recognition runs beside the video, so its cost appears as how quickly a new person is decided (usually within a second), not as a slower picture.

The GPU path uses the FP16 image encoder, whose output matches the full-precision model almost exactly (cosine similarity 0.99996). The CPU path uses the INT8 encoder (cosine similarity 0.993), which is twice as fast on a CPU. An INT8 text encoder was tested and rejected because its output drifted too far (cosine similarity 0.97).

## Accuracy

UniShield is measured on real footage it has never seen, with the [scenario runner](scenario-testing.md). The first test set contains 19 public stock clips of people walking (portrait and landscape, 1080p and 4K, from the front, side and behind). Each clip was labelled by hand with what should happen. Three clips where the gender of the people cannot be seen were left unscored.

| Situation | Clips | Expected | Result |
| --- | ---: | --- | --- |
| A man and a woman walking together | 7 | Mixing event; uniform event for the man | 7 of 7 |
| A woman alone | 2 | Nothing | 2 of 2 |
| A man alone, not in uniform | 4 | Uniform event, no mixing | 4 of 4 |
| A man in a white shirt and black trousers | 2 | Nothing | 2 of 2 |
| One person whose gender cannot be seen (2); a man walking with a second person (1) | 3 | No mixing; uniform event for the man | 3 of 3 |
| **Total** | **18 scored** | **31 checks** | **31 of 31** |

The results are the same on the GPU path and the CPU path. A man in a white shirt with *beige* trousers is correctly flagged, so the check is not just "is the shirt white".

The custom YOLOv8n detector shipped with earlier versions scored **0 of 31** on the same clips. Its three policy classes did not fire on any clip (highest score 0.00), and it missed people entirely in several clips. Its reported training accuracy came from near-duplicate frames in its training and validation data (see the [project audit](project-audit.md)). It remains available as `UNISHIELD_DETECTOR=custom` for institutions that retrain it on their own footage.

### Limitations

- **Gender is inferred from appearance** (clothing, hair, build), not from identity. It can be wrong, especially from behind, at a distance or in poor light. This is why every event goes to a reviewer.
- **The test set is small.** 18 scored clips are enough to show that the pipeline works, not to give a precise error rate. Institutions should record a few minutes of their own cameras and run the scenario runner before relying on the system.
- **Distances are estimates.** They assume people of average height standing on level ground, and a correct field-of-view setting for the lens. Errors of 20–30% are normal. Per-camera calibration is planned (roadmap Module 13).
- **Zero-shot models can carry biases** from their web-scale training data. SigLIP was chosen over models that showed clear bias in testing: a face age-gender model called a dark-skinned woman 95% male. Still, accuracy should be checked on footage that represents the institution's own students.
- **Very small people are ignored.** People under 96 pixels tall are tracked but not judged. For wide outdoor views, use a higher processing resolution or `yolox-s`.

## Changing the uniform

The uniform is written in words, so no retraining is needed:

```bash
UNISHIELD_UNIFORM_TOP=white shirt
UNISHIELD_UNIFORM_BOTTOMS=black trousers,grey trousers,dark grey trousers
UNISHIELD_UNIFORM_THRESHOLD=0.02
```

The built-in descriptions are ready to use: their embeddings ship with UniShield (`app/cv/data/prompt_bank.npz`). For a different uniform (for example `light blue shirt` with `navy trousers`), install the text encoder once:

```bash
python scripts/download_models.py text
```

UniShield then encodes the new descriptions at start-up. Without the text encoder, a description that is not built in stops recognition, and the log says which command to run.

The threshold sets how strict the check is. In testing, men in the uniform scored 0.03 to 0.05 and other men scored below 0.01. Raise it to flag borderline cases, lower it to flag only clear ones. Always check a change with the scenario runner.

Developers who change the built-in descriptions in `app/cv/recognition.py` regenerate the bundled embeddings with `python -m app.cv prompt-bank` (this needs the `text` bundle).

## Choosing alternatives

These were evaluated and not adopted:

| Candidate | Why not |
| --- | --- |
| The custom YOLOv8n policy-class detector | 0 of 31 checks on real footage (above) |
| OpenVINO Model Zoo person-attribute models | 65–74% gender accuracy per frame on the test clips |
| OpenVINO Model Zoo face age-gender model | Clear skin-tone bias in testing, and it found "faces" on people seen from behind |
| OpenAI CLIP | Its model card places surveillance use out of scope |
| SigLIP 2 | Similar accuracy here, with a much larger text model |

## Third-party notices

- **YOLOX** © Megvii Inc., Apache License 2.0. <https://github.com/Megvii-BaseDetection/YOLOX>
- **SigLIP** © Google LLC, Apache License 2.0. <https://github.com/google-research/big_vision>
- **ONNX export of SigLIP** by Xenova, Apache License 2.0. <https://huggingface.co/Xenova/siglip-base-patch16-224>
- **Ultralytics YOLOv8**, used to train the optional custom detector, GNU AGPL-3.0. <https://github.com/ultralytics/ultralytics>

The model files are downloaded from their original publishers, not redistributed in this repository. The Docker images include the `general` and `custom` bundles, unmodified, under their licences.
