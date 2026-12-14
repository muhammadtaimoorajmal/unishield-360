"""Detector class taxonomy and its interim policy interpretation.

The class list matches the trained model's embedded metadata (see ``ml/README.md``).

Interim interpretation (Module 2): only classes whose names are unambiguous drive the
policies. The garment classes (Civilian, Formal, Org Shirt, Uniform) are displayed but
neither infer a gender nor raise a violation, until their policy meaning is defined
with the shared class registry in Module 14 (audit item A-01).
"""

from __future__ import annotations

from dataclasses import dataclass

MODEL_CLASS_NAMES: tuple[str, ...] = (
    "Civilian",
    "Formal",
    "Org Shirt",
    "Uniform",
    "Male_Compliant",
    "Male_Violation",
    "Female",
)


@dataclass(frozen=True, slots=True)
class ClassInterpretation:
    name: str
    gender: str | None  # "Male" / "Female" / None (not inferred)
    compliant: bool
    reason: str
    short_label: str  # drawn on the video overlay


_POLICY_CLASSES: dict[str, ClassInterpretation] = {
    "Male_Compliant": ClassInterpretation("Male_Compliant", "Male", True, "Uniform OK", "M"),
    "Male_Violation": ClassInterpretation(
        "Male_Violation", "Male", False, "Uniform Violation", "M"
    ),
    "Female": ClassInterpretation("Female", "Female", True, "Female standard", "F"),
}


def interpret(class_id: int) -> ClassInterpretation:
    """Map a raw detector class ID to its (interim) policy meaning."""
    if 0 <= class_id < len(MODEL_CLASS_NAMES):
        name = MODEL_CLASS_NAMES[class_id]
    else:
        name = f"class_{class_id}"
    return _POLICY_CLASSES.get(
        name,
        ClassInterpretation(name, None, True, f"{name} (policy pending)", name),
    )
