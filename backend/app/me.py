"""The logged-in user's own data, under /api/me (docs/api-spec.md, "Me").

Profile (PATCH /me) is used by Basic information. Vehicle (GET and PUT /me/vehicle)
is used by Car details and Post a ride. Trips (GET /me/trips) is used by My trips.
Each page's routes go in its own section below.
"""
from flask import Blueprint, jsonify
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.api import _clean_text, _invalid, _iso, _json_body, _parse_seats
from app.errors import error_response
from app.extensions import db
from app.models import SEAT_HOLDING_STATUSES, Ride, RideRequest, Vehicle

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


# ---------- trips (My trips) ----------


def _driving_trip(ride):
    requests = sorted(ride.ride_requests, key=lambda r: r.id)
    return {
        "id": ride.id,
        "origin": ride.origin,
        "destination": ride.destination,
        "depart_at": _iso(ride.depart_at),
        "status": ride.status,
        "max_seats": ride.max_seats,
        "pending_requests": sum(1 for r in requests if r.status == "pending"),
        "passengers": [r.rider.name for r in requests if r.status in SEAT_HOLDING_STATUSES],
    }


def _riding_trip(req):
    ride = req.ride
    return {
        "id": ride.id,  # the ride id: both tabs open /rides/<id>
        "request_id": req.id,
        "request_status": req.status,
        "origin": ride.origin,
        "destination": ride.destination,
        "depart_at": _iso(ride.depart_at),
        "status": ride.status,
        "driver_name": ride.driver.name,
        "seats_left": ride.seats_left,
    }


@me_bp.get("/trips")
@login_required
def get_my_trips():
    """My trips. Every ride I posted and every request I made, whatever the status.
    The page sorts them and splits them into Upcoming and Past itself."""
    rides = Ride.query.filter_by(driver_id=current_user.id).all()
    requests = RideRequest.query.filter_by(rider_id=current_user.id).all()
    return jsonify({
        "driving": [_driving_trip(ride) for ride in rides],
        "riding": [_riding_trip(req) for req in requests],
    })
