"""Policy roles of the detector's classes, resolved by class name.

UniShield's policies need exactly three kinds of detection:

==================  ======  ==================================================
Role                Gender  Meaning
==================  ======  ==================================================
``male_compliant``  male    Man wearing the uniform: white shirt with grey or
                            black trousers
``male_violation``  male    Man not wearing the uniform
``female``          female  Woman (the uniform policy never applies to women)
==================  ======  ==================================================

Gender-mixing monitoring uses the gender of all three roles; uniform compliance
uses only the two male roles.

Classes are matched to roles **by name**, through a list of accepted spellings
(see :data:`ROLE_ALIASES`), never by position. A model trained with a different
class order, extra classes or only these three classes therefore works without
code changes. Classes that match no role are *ignored*: the detector does not
report them and they never raise an event. The current model (run 17) carries
four such leftover classes (``Civilian``, ``Formal``, ``Org Shirt``, ``Uniform``)
from an earlier dataset; they are not part of the product (audit A-01).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class PolicyRole(StrEnum):
    MALE_COMPLIANT = "male_compliant"
    MALE_VIOLATION = "male_violation"
    FEMALE = "female"


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"


#: Class names of the shipped model (run 17), used only when a model carries no
#: name metadata. Order matters here: it is the model's output order.
DEFAULT_CLASS_NAMES: tuple[str, ...] = (
    "Civilian",
    "Formal",
    "Org Shirt",
    "Uniform",
    "Male_Compliant",
    "Male_Violation",
    "Female",
)

#: Class names to use when labelling new data. Their order is the class-id order
#: of datasets produced by the UniShield ML tools (``ml/``).
POLICY_CLASS_NAMES: tuple[str, ...] = tuple(role.value for role in PolicyRole)

#: Accepted spellings for each role, after normalisation (see :func:`normalise`).
ROLE_ALIASES: dict[PolicyRole, frozenset[str]] = {
    PolicyRole.MALE_COMPLIANT: frozenset(
        {"male_compliant", "compliant_male", "male_uniform", "male_in_uniform", "male_ok"}
    ),
    PolicyRole.MALE_VIOLATION: frozenset(
        {
            "male_violation",
            "violation_male",
            "male_non_compliant",
            "male_noncompliant",
            "non_compliant_male",
            "noncompliant_male",
            "male_no_uniform",
        }
    ),
    PolicyRole.FEMALE: frozenset({"female", "woman", "women"}),
}

_ALIAS_TO_ROLE = {alias: role for role, aliases in ROLE_ALIASES.items() for alias in aliases}

_OVERLAY_LABELS: dict[PolicyRole, str] = {
    PolicyRole.MALE_COMPLIANT: "MALE - UNIFORM OK",
    PolicyRole.MALE_VIOLATION: "MALE - NO UNIFORM",
    PolicyRole.FEMALE: "FEMALE",
}


def normalise(name: str) -> str:
    """Lower-case a class name and join its words with underscores.

    ``"Male Compliant"``, ``"male-compliant"`` and ``"Male_Compliant"`` all become
    ``"male_compliant"``.
    """
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def role_for_name(name: str) -> PolicyRole | None:
    """The policy role a class name stands for, or ``None`` if it has none."""
    return _ALIAS_TO_ROLE.get(normalise(name))


@dataclass(frozen=True, slots=True)
class ClassMeaning:
    """What one detection means for the policies."""

    class_id: int
    name: str
    role: PolicyRole | None

    @property
    def gender(self) -> Gender | None:
        if self.role is None:
            return None
        return Gender.FEMALE if self.role is PolicyRole.FEMALE else Gender.MALE

    @property
    def uniform_violation(self) -> bool:
        return self.role is PolicyRole.MALE_VIOLATION

    @property
    def overlay_label(self) -> str:
        """Short ASCII label for the video overlay (OpenCV fonts are ASCII only)."""
        if self.role is None:
            return self.name.upper()
        return _OVERLAY_LABELS[self.role]


class Taxonomy:
    """Maps a model's class ids to policy roles."""

    def __init__(self, class_names: tuple[str, ...] | list[str]) -> None:
        self.class_names = tuple(class_names)
        self._meanings = tuple(
            ClassMeaning(class_id, name, role_for_name(name))
            for class_id, name in enumerate(self.class_names)
        )
        self.policy_class_ids: tuple[int, ...] = tuple(
            m.class_id for m in self._meanings if m.role is not None
        )
        found = {m.role for m in self._meanings if m.role is not None}
        duplicates = [
            role for role in PolicyRole if sum(1 for m in self._meanings if m.role is role) > 1
        ]
        if duplicates:
            raise ValueError(
                "More than one model class maps to the same policy role: "
                + ", ".join(role.value for role in duplicates)
            )
        self.missing_roles: tuple[PolicyRole, ...] = tuple(r for r in PolicyRole if r not in found)
        self.ignored_class_names: tuple[str, ...] = tuple(
            m.name for m in self._meanings if m.role is None
        )

    def __len__(self) -> int:
        return len(self.class_names)

    def meaning(self, class_id: int) -> ClassMeaning:
        if 0 <= class_id < len(self._meanings):
            return self._meanings[class_id]
        return ClassMeaning(class_id, f"class_{class_id}", None)

    def class_id_for(self, role: PolicyRole) -> int | None:
        for m in self._meanings:
            if m.role is role:
                return m.class_id
        return None

    def describe(self) -> str:
        roles = ", ".join(
            f"{self.class_names[i]} -> {self._meanings[i].role}" for i in self.policy_class_ids
        )
        ignored = ", ".join(self.ignored_class_names) or "none"
        return f"policy classes: {roles or 'none'}; ignored classes: {ignored}"


DEFAULT_TAXONOMY = Taxonomy(DEFAULT_CLASS_NAMES)
