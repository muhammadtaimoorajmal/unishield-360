"""Localised API error messages (English and Urdu).

Error messages are written in English throughout the code. When a request asks for
Urdu (``Accept-Language: ur``), the exception handlers translate the ``detail`` of the
error body with :func:`translate` before it is sent. Responses keep their shape, so
clients that ignore the language keep working.

Only messages a person may read are translated: error details and validation errors.
Logs, the command line and the OpenAPI documentation stay in English.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from app.models.enums import Locale

DEFAULT_LOCALE = Locale.EN

# --------------------------------------------------------------------------- catalogue
#: Exact messages, English -> Urdu.
URDU: dict[str, str] = {
    # Authentication and sessions
    "Not authenticated": "آپ سائن ان نہیں ہیں۔",
    "Access token expired": "آپ کا سیشن ختم ہو گیا ہے۔ دوبارہ سائن ان کریں۔",
    "Invalid access token": "آپ کا سیشن درست نہیں۔ دوبارہ سائن ان کریں۔",
    "Invalid refresh token": "آپ کا سیشن درست نہیں۔ دوبارہ سائن ان کریں۔",
    "Refresh token expired": "آپ کا سیشن ختم ہو گیا ہے۔ دوبارہ سائن ان کریں۔",
    "Refresh token has already been used": (
        "یہ سیشن پہلے ہی استعمال ہو چکا ہے۔ حفاظت کے لیے دوبارہ سائن ان کریں۔"
    ),
    "No refresh token": "کوئی فعال سیشن موجود نہیں۔ دوبارہ سائن ان کریں۔",
    "Account is disabled": "یہ اکاؤنٹ غیر فعال ہے۔",
    "Account is disabled or no longer exists": "یہ اکاؤنٹ غیر فعال ہے یا اب موجود نہیں۔",
    "CSRF token missing or invalid": (
        "حفاظتی ٹوکن موجود نہیں یا درست نہیں۔ صفحہ دوبارہ لوڈ کر کے کوشش کریں۔"
    ),
    "Incorrect email or password": "ای میل یا پاس ورڈ درست نہیں۔",
    "Too many failed sign-in attempts. Try again later.": (
        "سائن ان کی بہت زیادہ ناکام کوششیں ہو چکی ہیں۔ کچھ دیر بعد دوبارہ کوشش کریں۔"
    ),
    "Current password is incorrect": "موجودہ پاس ورڈ درست نہیں۔",
    "This is the session you are using; sign out instead": (
        "یہ وہی سیشن ہے جو آپ اس وقت استعمال کر رہے ہیں؛ اس کے بجائے سائن آؤٹ کریں۔"
    ),
    # Permissions and accounts
    "You do not have permission to perform this action": "آپ کو یہ کام کرنے کی اجازت نہیں۔",
    "Not your record": "یہ ریکارڈ آپ کا نہیں۔",
    "Student profiles are managed by the institution": (
        "طلبہ کے کوائف ادارہ ہی تبدیل کر سکتا ہے۔ درستی کے لیے انتظامیہ سے رابطہ کریں۔"
    ),
    "A user needs an email address to sign in with a password": (
        "پاس ورڈ سے سائن ان کے لیے صارف کا ای میل ہونا ضروری ہے۔"
    ),
    "You cannot change your own role": "آپ اپنا کردار خود تبدیل نہیں کر سکتے۔",
    "You cannot deactivate your own account": "آپ اپنا اکاؤنٹ خود غیر فعال نہیں کر سکتے۔",
    "Only the platform owner can change administrator and owner accounts": (
        "منتظمین اور مالکان کے اکاؤنٹس صرف پلیٹ فارم کا مالک تبدیل کر سکتا ہے۔"
    ),
    "Only the platform owner can grant administrator or owner access": (
        "منتظم یا مالک کی رسائی صرف پلیٹ فارم کا مالک دے سکتا ہے۔"
    ),
    # Academic records
    "Student already enrolled in this course": "یہ طالب علم اس کورس میں پہلے سے داخل ہے۔",
    "instructor_id must refer to a faculty or admin user": (
        "استاد کے طور پر صرف فیکلٹی کا رکن یا منتظم منتخب کیا جا سکتا ہے۔"
    ),
    "end_time must be later than start_time": "اختتام کا وقت آغاز کے وقت کے بعد ہونا چاہیے۔",
    # Cameras and files
    "Camera pipeline is not running": "کیمرا نظام اس وقت نہیں چل رہا۔",
    "Camera not found": "کیمرا نہیں ملا۔",
    "A camera with this key already exists": "اس شناخت کا کیمرا پہلے سے موجود ہے۔",
    "Camera is not running": "یہ کیمرا اس وقت نہیں چل رہا۔",
    # Generic
    "The request conflicts with existing data (duplicate or invalid reference)": (
        "یہ درخواست موجودہ ڈیٹا سے متصادم ہے (دہرا اندراج یا غلط حوالہ)۔"
    ),
    "Internal server error": "سرور پر ایک غیر متوقع خرابی پیش آئی۔ دوبارہ کوشش کریں۔",
}

#: Names used in "<thing> not found" messages.
_THINGS: dict[str, str] = {
    "Course": "کورس",
    "Student": "طالب علم",
    "Instructor": "استاد",
    "Session": "سیشن",
    "Record": "ریکارڈ",
    "Enrollment": "داخلہ",
    "User": "صارف",
    "Violation": "واقعہ",
    "File": "فائل",
}

#: Feminine nouns take "ملی" instead of "ملا".
_FEMININE = {"File"}

_FIELDS: dict[str, str] = {
    "name": "نام",
    "role": "کردار",
    "is_active": "فعال حیثیت",
}

#: Password-policy problems (see ``app.core.security.password_problems``).
_PASSWORD_PROBLEMS: list[tuple[re.Pattern[str], Callable[[re.Match[str]], str]]] = [
    (re.compile(r"must be at least (\d+) characters"), lambda m: f"کم از کم {m[1]} حروف کا ہو"),
    (
        re.compile(r"must be at most (\d+) characters"),
        lambda m: f"زیادہ سے زیادہ {m[1]} حروف کا ہو",
    ),
    (
        re.compile(r"must not repeat the same few characters"),
        lambda _: "صرف چند ہی حروف کو بار بار نہ دہرائے",
    ),
    (
        re.compile(r"must not contain your name or email address"),
        lambda _: "آپ کا نام یا ای میل شامل نہ کرے",
    ),
]


# --------------------------------------------------------------------------- negotiation
def negotiate(accept_language: str | None) -> Locale:
    """The best supported locale for an ``Accept-Language`` header (English by default)."""
    if not accept_language:
        return DEFAULT_LOCALE
    ranked: list[tuple[float, int, str]] = []
    for index, part in enumerate(accept_language.split(",")):
        tag, _, params = part.strip().partition(";")
        quality = 1.0
        match = re.search(r"q=([0-9.]+)", params)
        if match:
            try:
                quality = float(match[1])
            except ValueError:
                quality = 0.0
        ranked.append((-quality, index, tag.strip().lower()))
    for _, _, tag in sorted(ranked):
        primary = tag.split("-")[0]
        if primary in Locale._value2member_map_:
            return Locale(primary)
    return DEFAULT_LOCALE


# --------------------------------------------------------------------------- translation
def _password(prefix_ur: str, problems: str) -> str:
    parts = []
    for problem in problems.split("; "):
        for pattern, render in _PASSWORD_PROBLEMS:
            match = pattern.fullmatch(problem)
            if match:
                parts.append(render(match))
                break
        else:
            return ""
    return f"{prefix_ur} " + "، ".join(parts) + "۔"


def _to_urdu(message: str) -> str | None:
    if message in URDU:
        return URDU[message]
    if message.endswith(" not found"):
        thing = message.removesuffix(" not found")
        if thing in _THINGS:
            verb = "ملی" if thing in _FEMININE else "ملا"
            return f"{_THINGS[thing]} نہیں {verb}۔"
    if message.endswith(" cannot be null"):
        field = message.removesuffix(" cannot be null")
        return f"«{_FIELDS.get(field, field)}» خالی نہیں چھوڑا جا سکتا۔"
    for prefix_en, prefix_ur in (
        ("New password ", "نیا پاس ورڈ ایسا ہونا چاہیے جو"),
        ("Password ", "پاس ورڈ ایسا ہونا چاہیے جو"),
    ):
        if message.startswith(prefix_en):
            return _password(prefix_ur, message.removeprefix(prefix_en)) or None
    return None


def translate(message: str, locale: Locale) -> str:
    """``message`` in ``locale``; unknown messages are returned unchanged."""
    if locale is Locale.EN:
        return message
    return _to_urdu(message) or message


def translate_detail(detail: Any, locale: Locale) -> Any:
    """Translate an error ``detail``: a string, or anything else left as it is."""
    return translate(detail, locale) if isinstance(detail, str) else detail


# --------------------------------------------------------------------------- validation
def _validation_message(error: dict[str, Any]) -> str:
    kind = str(error.get("type", ""))
    ctx = error.get("ctx") or {}
    message = str(error.get("msg", ""))
    if kind == "missing":
        return "یہ خانہ ضروری ہے۔"
    if kind == "string_too_short":
        return f"کم از کم {ctx.get('min_length', 1)} حروف درکار ہیں۔"
    if kind == "string_too_long":
        return f"زیادہ سے زیادہ {ctx.get('max_length')} حروف کی اجازت ہے۔"
    if kind in {"greater_than_equal", "greater_than"}:
        return f"قدر کم از کم {ctx.get('ge', ctx.get('gt'))} ہونی چاہیے۔"
    if kind in {"less_than_equal", "less_than"}:
        return f"قدر زیادہ سے زیادہ {ctx.get('le', ctx.get('lt'))} ہو سکتی ہے۔"
    if kind in {"int_parsing", "int_type", "float_parsing", "float_type"}:
        return "یہاں عدد درج کریں۔"
    if kind in {"enum", "literal_error"}:
        return "یہ انتخاب قابلِ قبول نہیں۔"
    if kind in {"time_parsing", "time_type"}:
        return "وقت درست نہیں۔"
    if kind in {"date_parsing", "date_from_datetime_parsing", "date_type"}:
        return "تاریخ درست نہیں۔"
    if kind == "value_error":
        if "email" in message.lower():
            return "ای میل پتہ درست نہیں۔"
        return _to_urdu(message.removeprefix("Value error, ")) or "قدر درست نہیں۔"
    return "قدر درست نہیں۔"


def translate_validation(errors: list[dict[str, Any]], locale: Locale) -> list[dict[str, Any]]:
    """Validation errors with ``msg`` in ``locale``; every other key is kept."""
    if locale is Locale.EN:
        return errors
    return [{**error, "msg": _validation_message(error)} for error in errors]
