# Scenario testing

The scenario runner plays a folder of video clips through the same pipeline that runs on live cameras and checks each clip against what *should* happen. Use it to:

- check UniShield on your own cameras before relying on it;
- compare settings (uniform threshold, mixing distance, person model) on the same footage;
- catch regressions before upgrading.

No camera, database or web app is needed. Clips are analysed in video time, so a 10-second clip is judged exactly as it would be live, however fast the machine is.

## Quick start

From `backend/`, with the models downloaded (`python scripts/download_models.py` from the repository root):

```bash
# 1. Write a manifest with one entry per clip
python -m app.cv scenarios "D:/footage/campus" --init "D:/footage/campus/scenarios.toml"

# 2. Edit scenarios.toml: say what should happen in each clip

# 3. Run
python -m app.cv scenarios "D:/footage/campus" --manifest "D:/footage/campus/scenarios.toml"
```

The folder is searched recursively for video files (`.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`, `.m4v`, `.mpg`, `.mpeg` and `.wmv`). When a manifest is given, only the clips it lists are run, so duplicate copies such as `clip (1).mp4` can simply be left out of it.

## The manifest

The manifest is a TOML file with one table per clip. The key is the clip's path relative to the folder.

```toml
[clips."gate/couple-walking.mp4"]
mixing = true               # a man and a woman within the mixing distance
uniform_violation = true    # a man not in uniform
note = "man in a black jacket and a woman walking together"

[clips."gate/student-in-uniform.mp4"]
mixing = false
uniform_violation = false
note = "man alone in a white shirt and grey trousers"

[clips."corridor/far-away.mp4"]
# keys left out are not scored
note = "people too far away to tell"
```

| Key | Meaning |
| --- | --- |
| `mixing` | `true`: at least one gender-mixing event must be raised. `false`: none may be raised. |
| `uniform_violation` | `true`: at least one uniform event must be raised. `false`: none may be raised. |
| `note` | Free text shown in the report |

A clip passes when every key it sets is met. Leave a key out when the right answer is not clear from the footage; guessing makes the score meaningless.

The scenarios that matter most for a campus:

| Situation | `mixing` | `uniform_violation` |
| --- | --- | --- |
| A man and a woman walking together, man not in uniform | `true` | `true` |
| A man and a woman walking together, man in uniform | `true` | `false` |
| A woman alone | `false` | `false` |
| A man alone in uniform | `false` | `false` |
| A man alone not in uniform | `false` | `true` |

## Options

| Option | Default | Purpose |
| --- | --- | --- |
| `--manifest FILE` | none | Expected outcomes. Without it, clips are run and described but not scored |
| `--init FILE` | | Write a manifest template for the folder and stop |
| `--fps N` | `10` | Frames analysed per second of video. Higher is closer to a live camera but slower to run |
| `--report FILE` | none | Write a JSON report with every clip, person, event and timing |
| `--snapshots DIR` | none | Save the annotated frame of every event, to see what was flagged |
| `--only WORD …` | all clips | Run only clips whose file name contains one of these words |

All [settings](../backend/.env.example) apply, so a different configuration can be tested from the same command, for example:

```bash
UNISHIELD_UNIFORM_THRESHOLD=0.03 UNISHIELD_PERSON_MODEL=yolox-s \
  python -m app.cv scenarios "D:/footage/campus" --manifest "D:/footage/campus/scenarios.toml"
```

## Reading the results

The runner prints one row per clip, then a summary:

```text
clip                         people                        mixing  uniform viol.  result
gate/couple-walking.mp4      man (no uniform), woman       yes ok  yes ok         PASS
gate/student-in-uniform.mp4  man (uniform)                 no ok   no ok          PASS
corridor/far-away.mp4        man (no uniform)              no      yes            -

2/2 scored clips passed, 4/4 checks
```

- **People** is the final decision for every person tracked long enough to judge.
- **mixing** and **uniform viol.** say whether at least one event of that kind was raised, followed by `ok` or `WRONG` when the manifest sets an expectation.
- **result** is `PASS`, `FAIL`, or `-` for an unscored clip.
- The JSON report (`--report`) adds the events' wording, the number of frames, and the analysis time per frame. Recognition runs in step there rather than in the background, so this time is higher than on a live camera.

The command exits with status 1 when any check fails and 2 when the models are missing or there are no clips, so it can run in a script or CI job.

## Privacy

Test footage shows real people. Keep it on institution storage, do not commit it to a repository (the project's `.gitignore` excludes `Testing Videos/`), and delete snapshots when testing is done.
