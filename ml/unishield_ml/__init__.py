"""UniShield 360 model tooling.

Commands (``python -m unishield_ml --help``):

* ``info``      show the model's classes and how they map to policy roles
* ``capture``   save frames from a webcam or IP camera
* ``extract``   pull sharp, non-duplicate frames out of video clips
* ``prelabel``  draft YOLO labels with the current model, for a person to correct
* ``split``     split a labelled folder into train/val/test by source video
* ``check``     validate a dataset and look for leakage between splits
* ``evaluate``  measure the model on a labelled test set (mAP, precision, recall)
* ``train``     train a detector with Ultralytics from a reproducible recipe
* ``export``    export a checkpoint to ONNX and verify the backend can load it
* ``benchmark`` measure detection speed on this machine
"""

__version__ = "0.11.1"
