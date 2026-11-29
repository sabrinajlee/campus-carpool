"""The logged-in user's own data, under /api/me (docs/api-spec.md, "Me").

Profile (PATCH /me) is used by Basic information. Vehicle (GET and PUT /me/vehicle)
is used by Car details and Post a ride. Each page's routes go in its own section below.
"""
from flask import Blueprint, jsonify
from flask_login import current_user, login_required

from app.api import _clean_text, _invalid, _json_body, _parse_seats
from app.errors import error_response
from app.extensions import db

me_bp = Blueprint("me", __name__)


# ---------- profile (Basic information) ----------

NAME_MAX_LENGTH = 100


def _parse_phone(value):
    """10-digit string, or None. Non-digits are removed; 11 digits starting with 1 drop the 1."""
    if not isinstance(value, str):
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits if len(digits) == 10 else None


@me_bp.patch("")
@login_required
def update_me():
    """Basic information. Only `name` and `phone` are read; every other field is ignored.
    The user is onboarding while their stored phone is null, so phone can never be cleared,
    and the name can only change during onboarding (checked before the new phone is applied)."""
    data = _json_body()
    if "name" not in data and "phone" not in data:
        return _invalid("Nothing to update.")

    name = None
    if "name" in data:
        name = _clean_text(data["name"])
        if not name or len(name) > NAME_MAX_LENGTH:
            return _invalid(f"Enter your full name (up to {NAME_MAX_LENGTH} characters).")
        if current_user.phone is not None and name != current_user.name:
            return error_response(400, "NAME_LOCKED", "Your name can't be changed.")

    phone = None
    if "phone" in data:
        phone = _parse_phone(data["phone"])
        if phone is None:
            return _invalid("Enter a 10-digit phone number.")

    if name is not None:
        current_user.name = name
    if phone is not None:
        current_user.phone = phone
    db.session.commit()
    return jsonify({"user": current_user.to_dict()})


# ---------- vehicle (Car details) ----------
