"""Computer-vision command line.

Run from ``backend/`` (or anywhere, with the package installed)::

    python -m app.cv scenarios "D:/clips"                      # run every clip
    python -m app.cv scenarios "D:/clips" --manifest s.toml    # and score them
    python -m app.cv scenarios "D:/clips" --init s.toml        # write a manifest template
    python -m app.cv prompt-bank                               # rebuild the prompt bank

Settings (detector, models, thresholds) come from the usual ``UNISHIELD_*``
environment variables and ``backend/.env``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import configure_logging


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cv", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("scenarios", help="evaluate the pipeline on recorded clips")
    run.add_argument("folder", type=Path, help="folder of video clips (searched recursively)")
    run.add_argument("--manifest", type=Path, help="TOML file with the expected outcomes")
    run.add_argument("--init", type=Path, metavar="FILE", help="write a manifest template")
    run.add_argument("--fps", type=float, default=10.0, help="frames analysed per second")
    run.add_argument("--report", type=Path, help="write a JSON report here")
    run.add_argument("--snapshots", type=Path, help="save event snapshots in this folder")
    run.add_argument("--only", nargs="*", default=[], help="run only clips containing these words")

    commands.add_parser(
        "prompt-bank",
        help="rebuild app/cv/data/prompt_bank.npz (needs the text bundle)",
    )
    return parser


def _scenarios(args: argparse.Namespace) -> int:
    from app.cv import scenarios
    from app.cv.factory import build_detector, build_recognizer_or_none, missing_model_files

    folder: Path = args.folder
    if not folder.is_dir():
        print(f"not a folder: {folder}", file=sys.stderr)
        return 2
    if args.init:
        args.init.write_text(scenarios.manifest_template(folder), encoding="utf-8")
        print(f"wrote {args.init}; set the expected outcomes, then run with --manifest")
        return 0

    settings = get_settings()
    missing = missing_model_files(settings)
    if missing:
        print(
            "missing model files: " + ", ".join(map(str, missing)),
            "\nrun: python scripts/download_models.py",
            file=sys.stderr,
        )
        return 2
    manifest = scenarios.load_manifest(args.manifest) if args.manifest else {}
    clips = scenarios.find_clips(folder)
    if args.only:
        clips = [c for c in clips if any(word in c.name for word in args.only)]
    if manifest:
        clips = [c for c in clips if scenarios.clip_key(folder, c) in manifest]
    if not clips:
        print("no clips to evaluate", file=sys.stderr)
        return 2

    detector = build_detector(settings)
    recognizer = build_recognizer_or_none(settings)
    engines = {
        "detector_engine": getattr(detector, "engine_label", ""),
        "recognizer": recognizer.label if recognizer else "",
    }
    print(f"Detector: {engines['detector_engine'] or 'not loaded'}")
    print(f"Recogniser: {engines['recognizer'] or 'off'}")
    print(f"Clips: {len(clips)} at {args.fps:g} frames per second\n")

    results = []
    for clip in clips:
        key = scenarios.clip_key(folder, clip)
        result = scenarios.run_clip(
            clip, settings, detector, recognizer, fps=args.fps, snapshots=args.snapshots, key=key
        )
        result.expected = manifest.get(key, scenarios.Expectation())
        results.append(result)
        print(f"  {key}: {', '.join(result.people) or 'nobody'}", flush=True)

    print()
    print(scenarios.format_table(results))
    total = scenarios.summary(results)
    print(
        f"\n{total['passed_clips']}/{total['scored_clips']} scored clips passed, "
        f"{total['passed_checks']}/{total['checks']} checks"
    )
    if args.report:
        scenarios.write_report(args.report, results, settings, engines)
        print(f"report: {args.report}")
    return 0 if total["passed_checks"] == total["checks"] else 1


def _prompt_bank() -> int:
    from app.cv.catalog import SIGLIP_TEXT, SIGLIP_TOKENIZER
    from app.cv.recognition import PROMPT_BANK_PATH, PromptBank, TextEncoder, default_prompts

    settings = get_settings()
    model, tokenizer = settings.models_dir / SIGLIP_TEXT, settings.models_dir / SIGLIP_TOKENIZER
    if not model.exists() or not tokenizer.exists():
        print("the text encoder is missing; run: python scripts/download_models.py text")
        return 2
    bank = PromptBank(encoder=TextEncoder(model, tokenizer))
    prompts = default_prompts()
    bank.embed(prompts)
    bank.save(PROMPT_BANK_PATH)
    print(f"wrote {len(prompts)} prompt embeddings to {PROMPT_BANK_PATH}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    configure_logging("WARNING")
    logging.getLogger("app").setLevel(logging.WARNING)
    if args.command == "scenarios":
        return _scenarios(args)
    return _prompt_bank()


if __name__ == "__main__":
    raise SystemExit(main())
