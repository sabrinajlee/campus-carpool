"""The logged-in user's own data, under /api/me (docs/api-spec.md, "Me").

Profile (PATCH /me) is used by Basic information. Vehicle (GET and PUT /me/vehicle)
is used by Car details and Post a ride. Each page's routes go in its own section below.
"""
from flask import Blueprint, jsonify
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.api import _clean_text, _invalid, _json_body, _parse_seats
from app.errors import error_response
from app.extensions import db
from app.models import Vehicle

me_bp = Blueprint("me", __name__)


# ---------- profile (Basic information) ----------


# ---------- vehicle (Car details) ----------


def _clean_plate(value):
    """Trimmed, uppercase, with runs of whitespace collapsed to one space ("" if not a string)."""
    return " ".join(value.split()).upper() if isinstance(value, str) else ""


@me_bp.get("/vehicle")
@login_required
def get_my_vehicle():
    vehicle = current_user.vehicle
    return jsonify({"vehicle": vehicle.to_dict() if vehicle else None})


@me_bp.put("/vehicle")
@login_required
def save_my_vehicle():
    """Create or replace the user's one vehicle. Never changes max_seats on existing rides."""
    data = _json_body()
    fields = {
        "make": _clean_text(data.get("make")),
        "model": _clean_text(data.get("model")),
        "colour": _clean_text(data.get("colour")),
        "plate": _clean_plate(data.get("plate")),
        "seats": _parse_seats(data.get("seats")),
    }

    if not fields["make"] or not fields["model"] or not fields["colour"] or not fields["plate"]:
        return _invalid("Make, model, colour and plate are required.")
    if len(fields["make"]) > 50 or len(fields["model"]) > 50:
        return _invalid("Make and model can be up to 50 characters.")
    if len(fields["colour"]) > 30:
        return _invalid("Colour can be up to 30 characters.")
    if len(fields["plate"]) > 10:
        return _invalid("Plate can be up to 10 characters.")
    if fields["seats"] is None:
        return _invalid("Seats must be a whole number from 1 to 7.")

    user_id = current_user.id
    vehicle = current_user.vehicle
    if vehicle is None:
        vehicle = Vehicle(user_id=user_id)
        db.session.add(vehicle)
    for key, value in fields.items():
        setattr(vehicle, key, value)
    try:
        db.session.commit()
    except IntegrityError:
        # Two first saves raced and the other one created the row (vehicles.user_id is unique).
        db.session.rollback()
        vehicle = Vehicle.query.filter_by(user_id=user_id).one()
        for key, value in fields.items():
            setattr(vehicle, key, value)
        db.session.commit()

    return jsonify({"vehicle": vehicle.to_dict()})
