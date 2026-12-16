# Model evaluation and data guide

This guide is for the optional **custom detector** (`UNISHIELD_DETECTOR=custom`), a YOLOv8n model trained on the policy classes. The default perception stack needs no training; it is described in [models.md](models.md) and checked on real footage with the [scenario runner](scenario-testing.md), which also works for a custom model.

This guide explains how UniShield 360 measures a custom detector honestly, how to collect and label the images that measurement needs, and how to retrain the model reproducibly. It is written for the institution's project team and for anyone who maintains the model.

The tools described here live in [`ml/`](../ml/README.md) and are run with `python -m unishield_ml <command>`.

## Contents

- [What the detector must recognise](#what-the-detector-must-recognise)
- [Why the reported training scores cannot be trusted](#why-the-reported-training-scores-cannot-be-trusted)
- [The evaluation workflow](#the-evaluation-workflow)
- [Recording test clips](#recording-test-clips)
- [Labelling guide](#labelling-guide)
- [Reading an evaluation report](#reading-an-evaluation-report)
- [Retraining the model](#retraining-the-model)
- [Speed](#speed)
- [Privacy and consent](#privacy-and-consent)

## What the detector must recognise

The product needs exactly three kinds of detection, called *policy roles*:

| Role | Who | Used by |
| --- | --- | --- |
| `male_compliant` | A man wearing the uniform: **white shirt with grey or black trousers** | Gender mixing |
| `male_violation` | A man not wearing the uniform | Gender mixing, uniform compliance |
| `female` | A woman. The uniform policy never applies to women | Gender mixing |

The backend matches model classes to these roles **by name** (`backend/app/cv/taxonomy.py`). Several spellings are accepted (`Male_Compliant`, `male compliant`, `Female`, `woman`, …). Any other class in a model is ignored: it can never be detected or raise an event.

The shipped model (training run 17) has seven classes. Three of them carry the roles above. The other four (`Civilian`, `Formal`, `Org Shirt`, `Uniform`) are leftovers from an earlier dataset and are not part of the product. Since v0.9.0 the detector scores only the three policy classes, so those leftovers have no effect. The next retraining should use the three role names only.

## Why the reported training scores cannot be trusted

Run 17 reported precision 0.999, recall 0.9996 and mAP50 0.995. Three facts make these numbers unreliable as a measure of real-world accuracy:

1. **0.995 is the maximum.** Ultralytics integrates the precision-recall curve in a way that gives a perfect detector an mAP50 of 0.995, not 1.0. The reported 0.9949 means the model made essentially no mistakes on its validation set.
2. **The scores were perfect from the first epoch.** mAP50 was already 0.995 after epoch 1, and recall was exactly 0.99962 in all 50 epochs. A model that is still learning does not behave like that on genuinely new images.
3. **Video frames were probably split at random.** Consecutive frames of a clip are near-copies. If some go to training and others to validation, validation measures memory, not recognition.

None of this means the model is bad. It means its accuracy is **unknown** until it is tested on clips it has never seen. The evaluation workflow below does that.

## The evaluation workflow

```text
record clips ──► extract ──► prelabel ──► correct labels ──► split ──► check ──► evaluate
 (people,         sharp,      the model      by a person,       by clip,   labels,    report
  consented)      distinct    drafts boxes   in Label Studio,   never by   leakage
                  frames                     CVAT or Roboflow   frame
```

Install the tools once, after the backend:

```bash
pip install -e backend
pip install -e "ml[dev]"
python scripts/download_models.py custom
```

Then:

```bash
# 1. Frames from your clips: one sharp, distinct frame per second
python -m unishield_ml extract path/to/clips --out ml/datasets/raw

# 2. Draft labels from the current model
python -m unishield_ml prelabel ml/datasets/raw --out ml/datasets/drafts

# 3. Correct every image in a labelling tool (see the labelling guide), export as YOLO,
#    and put the images and .txt files in one folder, e.g. ml/datasets/labelled

# 4. Split by clip: all frames of one clip go to the same split
python -m unishield_ml split ml/datasets/labelled --out ml/datasets/campus-v1

# 5. Check labels and look for leakage between splits
python -m unishield_ml check ml/datasets/campus-v1/data.yaml

# 6. Evaluate on the test split, exactly as the product runs the model
python -m unishield_ml evaluate ml/datasets/campus-v1/data.yaml --split test
```

Everything under `ml/datasets/` and `ml/runs/` is git-ignored, because it contains images of people. Never commit it.

### Testing the shipped model

To test the shipped model, every labelled clip is test data: the model was trained elsewhere, so none of these clips can have been in its training set. Put all of them in the test split:

```bash
python -m unishield_ml split ml/datasets/labelled --out ml/datasets/holdout --ratios 0 0 1
python -m unishield_ml evaluate ml/datasets/holdout/data.yaml --split test
```

## Recording test clips

A useful first test set is **10 to 20 clips of 10 to 30 seconds each**, recorded on campus or in a similar setting, covering:

| Situation | Why it matters |
| --- | --- |
| Men in the uniform (white shirt, grey or black trousers) | Must be recognised as compliant |
| Men in other clothes: coloured shirts, T-shirts, jeans, jackets | Must be flagged as out of uniform |
| Men in *near* misses: white shirt with blue jeans, cream shirt, grey shirt | Hardest uniform cases |
| Women, in different clothing styles | Must be recognised as women and never flagged for uniform |
| A man and a woman walking or standing together | The gender-mixing situation |
| Groups of the same gender together | Must **not** be flagged as mixing |
| Different places, times of day and lighting; near and far | How well the model generalises |

Good practice:

- Keep the camera still and at the height and angle the real cameras will use. A laptop webcam is fine for a first test.
- Give each clip a meaningful file name, such as `gate-morning-01.mp4`. Frame names are derived from it, which keeps a clip's frames together.
- Prefer many short clips with different people over a few long ones. Twenty people seen once teach the evaluation more than one person seen for ten minutes.
- Frames can also be captured straight from a camera: `python -m unishield_ml capture --source 0 --duration 30 --session gate-morning-01`.

## Labelling guide

Draft labels from `prelabel` save time, but **every image must be reviewed by a person**. An uncorrected draft only agrees with the model that made it, so evaluating the model against it measures nothing.

Recommended tools, all of which read and write the YOLO format the tools produce:

- **Label Studio** (free, runs locally): import with `label-studio-converter import yolo -i ml/datasets/drafts`.
- **CVAT** (free, local or cloud): create a task with the three labels and upload the drafts as *YOLO 1.1*.
- **Roboflow** (cloud): upload the drafts folder; the classes come from `classes.txt`.

Rules:

1. **One box per visible person**, from the top of the head to the lowest visible point (feet, or the image edge). Include people who are partly hidden if at least about half of the body is visible. Skip people too small to judge (below about 40 pixels tall).
2. **Choose the role by what can be seen:**
   - `male_compliant`: the shirt is white **and** the trousers are grey or black.
   - `male_violation`: anything else on a man, including a white shirt with trousers of another colour, or trousers that cannot be seen at all.
   - `female`: a woman, whatever she wears.
3. **When you cannot tell** gender or uniform with reasonable confidence, label what you judge more likely and write the file name down. Collect these cases into a separate "hard cases" clip and evaluate them separately; do not drop them silently.
4. **Do not label posters, screens or reflections** of people.
5. **Images with nobody in them are useful.** Keep some, with empty label files: they measure false alarms.

## Reading an evaluation report

`evaluate` writes `evaluation.md` (for people), `evaluation.json` (for tools), and an `errors/` folder with every image the model got wrong. In those images, white boxes are the labels, green boxes are correct detections and red boxes are mistakes.

| Measure | Meaning | What to look for |
| --- | --- | --- |
| Precision | Of the detections shown to reviewers, how many were right | Low precision means reviewers waste time on false alarms |
| Recall | Of the people present, how many were found with the right role | Low recall means violations go unnoticed |
| mAP50 / mAP50-95 | Quality across all confidence levels, at loose and strict box overlap | For comparing models; the maximum is 0.995 |
| Gender correct | Among people found, how often the gender was right | Drives gender-mixing alerts. Errors here create or hide mixing alerts |
| Uniform status correct | Among men found, how often compliance was right | Drives uniform alerts |
| 95% CI | The range the true value probably lies in | Wide ranges mean the test set is too small to be sure |

Precision and recall are reported at the **operating confidence** the product uses (0.4 by default, `UNISHIELD_DETECTION_CONFIDENCE`), so they describe what reviewers actually see. With fewer than 200 labelled people the report warns that the numbers are only indicative.

Because every detection is a flag for human review, not an automatic penalty, a moderate false-alarm rate is acceptable. Missed violations and gender errors matter more.

## Retraining the model

Training is reproducible from a recipe, [`ml/configs/yolov8n-policy.yaml`](../ml/configs/yolov8n-policy.yaml), which reproduces run 17's settings for the three-class dataset. It needs a GPU in practice; Google Colab's free tier is enough for YOLOv8n.

```bash
pip install -e "ml[train]"                       # Ultralytics + PyTorch (large download)
python -m unishield_ml check ml/datasets/campus-v1/data.yaml
python -m unishield_ml train ml/datasets/campus-v1/data.yaml --device 0
```

The workflow has been verified end to end with Ultralytics 8.4.239 and PyTorch 2.15 (CPU): a short training run on a synthetic three-class dataset exported an ONNX model (opset 18) that the backend loaded, mapped to the three roles, evaluated and benchmarked without changes.

`train` refuses to start when labels are invalid or when clips or near-identical images appear in more than one split, because a model validated on leaked data reports scores that cannot be trusted. After training it exports the best checkpoint to ONNX (640 × 640, no NMS in the graph) and checks that the backend can load it: its metadata must name all three policy roles.

On Google Colab:

```python
!git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
%cd unishield-360
!pip install -q -e backend -e "ml[train]"
# Upload or mount the dataset (e.g. from Google Drive), then:
!python -m unishield_ml train /content/drive/MyDrive/campus-v1/data.yaml --device 0
```

Then evaluate the new model on the test split before it replaces the shipped one:

```bash
python -m unishield_ml evaluate ml/datasets/campus-v1/data.yaml --split test \
    --model ml/runs/<run>/weights/unishield-yolov8n.onnx
```

A new model is adopted only if it does at least as well as the current one on the same test split. To ship it, publish the ONNX file as a release asset and update `ml/weights/SHA256SUMS` and the catalogue in `scripts/download_models.py`.

## Speed

`benchmark` times every stage of detection on the machine it runs on:

```bash
python -m unishield_ml benchmark                       # synthetic frames, fastest engine
python -m unishield_ml benchmark --source clip.mp4     # real frames
python -m unishield_ml benchmark --compare             # every engine and device on this machine
python -m unishield_ml benchmark --engine openvino --device gpu --precision f16
```

`evaluate` and `prelabel` accept the same `--engine`, `--device`, `--threads` and `--precision` options, so accuracy can be checked on the engine a site will run.

Measured on the development laptop (Intel Core i5-1334U with Iris Xe graphics, 640 × 480 frames, 200 runs each):

| Engine and device | Network | Total per frame | Frames per second |
| --- | ---: | ---: | ---: |
| OpenVINO · Intel Iris Xe graphics (FP32, default) | 13.7 ms | 16.4 ms | 61 |
| OpenVINO · Intel Iris Xe graphics (FP16) | 9.5 ms | 12.1 ms | 82 |
| ONNX Runtime · CPU | 32.6 ms | 36.5 ms | 27 |
| OpenCV 5.1 DNN · CPU | 37.0 ms | 40.0 ms | 25 |
| OpenVINO · CPU | 40.0 ms | 42.9 ms | 23 |
| *OpenCV 4.14 DNN · CPU (v0.9.0)* | *68.1 ms* | *70.9 ms* | *14* |

Pre-processing (letterbox) takes about 2.5 ms and decoding with NMS about 0.3 ms on every engine. End to end, the live pipeline on this laptop runs at the camera's full 30 frames per second with about 20 ms between a frame leaving the camera and its annotated version being published, and no skipped frames. The CI pipeline publishes the benchmark for its runners on every push.

How to read the numbers:

- **Total per frame** decides the frame rate of one camera. Above 33 ms, a 30 fps camera's frames are skipped (never queued), so the picture stays current but updates less often.
- **FP16** is opt-in (`UNISHIELD_INFERENCE_PRECISION=f16`): on this model it moves some boxes by a few pixels compared with the trained network. Check accuracy with `evaluate --precision f16` before using it.
- One machine serves several cameras: each camera has its own pipeline and they share one detector (since v0.12.0), so its capacity is shared too. Two cameras each get roughly half the frame rate one camera would.

## Privacy and consent

Test and training images show real people, and the labels record a judgement about their gender. Treat them as personal data:

- Record only people who have been told what the recording is for and have agreed, under your institution's approval.
- Keep images and labels on institution-controlled storage. `ml/datasets/` and `ml/runs/` are excluded from git for this reason.
- Delete clips and frames when the evaluation or training they were collected for is finished, unless consent covers keeping them.
- Labels describe visible presentation only. They are not a statement about anyone's identity, and the product uses them only to raise flags for human review.
