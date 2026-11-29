"""Seat requests: a rider asks for a seat on a ride, and the request then moves
through its statuses (docs/api-spec.md, "Ride requests").

Rider side: request a seat, cancel or complete my request.
Driver side: list the requests on my ride, accept, decline, remove.
Seat changes lock the ride with Ride.get_for_update() and read ride.seats_left /
ride.is_full (models.py), so there is no stored "full" status to keep in sync.
"""
from datetime import datetime, timezone

from flask import Blueprint, jsonify
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.errors import error_response
from app.extensions import db
from app.models import SEAT_HOLDING_STATUSES, Ride, RideRequest

requests_bp = Blueprint("ride_requests", __name__)


# ---------- helpers (shared by every request endpoint) ----------

def request_to_dict(req):
    """The request object from docs/api-spec.md.
    The rider's phone and email are only filled in while the request holds a seat."""
    accepted = req.status in SEAT_HOLDING_STATUSES
    return {
        "id": req.id,
        "ride_id": req.ride_id,
        "status": req.status,
        "rider": {
            "id": req.rider.id,
            "name": req.rider.name,
            "phone": req.rider.phone if accepted else None,
            "email": req.rider.email if accepted else None,
        },
    }


def has_departed(ride):
    return ride.depart_at <= datetime.now(timezone.utc)


def _closed_ride_error(ride):
    """409 when the driver can't change requests on this ride anymore, else None."""
    if ride.status == "cancelled":
        return error_response(409, "INVALID_STATUS", "This ride was cancelled.")
    if has_departed(ride):
        return error_response(409, "INVALID_STATUS", "This ride has already left.")
    return None


def _driver_request(request_id):
    """(request, None) for the driver of the request's ride, else (None, error response)."""
    req = db.session.get(RideRequest, request_id)
    if req is None:
        return None, error_response(404, "NOT_FOUND", "That request doesn't exist.")
    if req.ride.driver_id != current_user.id:
        return None, error_response(403, "FORBIDDEN", "This isn't your ride.")
    return req, None


# ---------- rider ----------

@requests_bp.post("/rides/<int:ride_id>/requests")
@login_required
def request_seat(ride_id):
    """Ride details (P11) → "Request a seat". One seat per request, no body."""
    ride = db.session.get(Ride, ride_id)
    if ride is None:
        return error_response(404, "NOT_FOUND", "That ride doesn't exist.")
    if ride.driver_id == current_user.id:
        return error_response(400, "OWN_RIDE", "You can't request a seat on your own ride.")
    if ride.status == "cancelled":
        return error_response(409, "RIDE_CANCELLED", "The driver cancelled this ride.")
    if has_departed(ride):
        return error_response(409, "INVALID_STATUS", "This ride has already left.")

    existing = RideRequest.query.filter_by(ride_id=ride.id, rider_id=current_user.id).first()
    # A rider who cancelled can ask again; any other earlier request blocks a new one.
    if existing is not None and existing.status != "cancelled":
        return error_response(409, "ALREADY_REQUESTED", "You already requested a seat on this ride.")

    if ride.is_full:
        return error_response(409, "RIDE_FULL", "This ride just filled up.")

    if existing is not None:
        # Reuse the row: (ride_id, rider_id) is unique in the database.
        existing.status = "pending"
        existing.created_at = datetime.now(timezone.utc)
        req = existing
    else:
        req = RideRequest(ride_id=ride.id, rider_id=current_user.id, status="pending")
        db.session.add(req)

    try:
        db.session.commit()
    except IntegrityError:
        # Double tap: the first tap already created the request.
        db.session.rollback()
        return error_response(409, "ALREADY_REQUESTED", "You already requested a seat on this ride.")

    # TODO (emails task): email the driver about the new request (E3).
    return jsonify({"request": request_to_dict(req)}), 201


@requests_bp.patch("/requests/<int:request_id>/cancel")
@login_required
def cancel_request(request_id):
    """Ride details (P14/P15) → Cancel ride → P17. Rider only.
    pending or accepted → cancelled. An accepted seat goes back to the ride."""
    req = db.session.get(RideRequest, request_id)
    if req is None:
        return error_response(404, "NOT_FOUND", "That request doesn't exist.")
    if req.rider_id != current_user.id:
        return error_response(403, "FORBIDDEN", "This isn't your request.")

    ride = Ride.get_for_update(req.ride_id)  # lock the ride while its seats change
    db.session.refresh(req)  # read the status again now that the ride is locked
    if req.status not in ("pending", "accepted"):
        db.session.rollback()
        return error_response(409, "INVALID_STATUS", "This request can't be cancelled anymore.")
    if has_departed(ride):
        db.session.rollback()
        return error_response(409, "INVALID_STATUS", "This ride has already left.")

    # An accepted seat is freed automatically: seats_left counts seat-holding requests.
    req.status = "cancelled"
    db.session.commit()

    # TODO (emails task): email the driver that the rider cancelled (E6).
    return jsonify({"request": request_to_dict(req)}), 200


@requests_bp.patch("/requests/<int:request_id>/complete")
@login_required
def complete_request(request_id):
    """Was your ride completed? → Completed!. Rider only, after the ride has left.
    accepted → completed. The rider keeps their seat, so nothing is locked."""
    req = db.session.get(RideRequest, request_id)
    if req is None:
        return error_response(404, "NOT_FOUND", "That request doesn't exist.")
    if req.rider_id != current_user.id:
        return error_response(403, "FORBIDDEN", "This isn't your request.")
    if req.status != "accepted":
        return error_response(409, "INVALID_STATUS", "Only an accepted ride can be completed.")
    if req.ride.status == "cancelled":
        return error_response(409, "INVALID_STATUS", "This ride was cancelled.")
    if not has_departed(req.ride):
        return error_response(409, "INVALID_STATUS", "This ride hasn't left yet.")

    req.status = "completed"
    db.session.commit()
    return jsonify({"request": request_to_dict(req)}), 200


# ---------- driver ----------

@requests_bp.get("/rides/<int:ride_id>/requests")
@login_required
def list_ride_requests(ride_id):
    """Ride details, driver's view → Requests and Confirmed Riders lists. Driver only.
    Pending, accepted and completed requests, oldest first."""
    ride = db.session.get(Ride, ride_id)
    if ride is None:
        return error_response(404, "NOT_FOUND", "That ride doesn't exist.")
    if ride.driver_id != current_user.id:
        return error_response(403, "FORBIDDEN", "This isn't your ride.")

    reqs = (
        RideRequest.query.filter(
            RideRequest.ride_id == ride.id,
            RideRequest.status.in_(("pending", "accepted", "completed")),
        )
        .order_by(RideRequest.created_at.asc(), RideRequest.id.asc())
        .all()
    )
    return jsonify({"requests": [request_to_dict(r) for r in reqs]}), 200


@requests_bp.patch("/requests/<int:request_id>/accept")
@login_required
def accept_request(request_id):
    """Ride details (driver) → accept. pending → accepted, taking one seat."""
    req, error = _driver_request(request_id)
    if error:
        return error

    ride = Ride.get_for_update(req.ride_id)  # lock the ride while its seats change
    db.session.refresh(req)  # read the status again now that the ride is locked
    if req.status != "pending":
        db.session.rollback()
        return error_response(409, "INVALID_STATUS", "This request isn't pending anymore.")
    error = _closed_ride_error(ride)
    if error:
        db.session.rollback()
        return error
    if ride.is_full:
        db.session.rollback()
        return error_response(409, "NO_SEATS_LEFT", "No seats left on this ride.")

    req.status = "accepted"
    db.session.commit()

    # TODO (emails task): email the rider that their request was accepted.
    return jsonify({"request": request_to_dict(req)}), 200


@requests_bp.patch("/requests/<int:request_id>/decline")
@login_required
def decline_request(request_id):
    """Ride details (driver) → decline. pending → declined. No seat changes."""
    req, error = _driver_request(request_id)
    if error:
        return error
    if req.status != "pending":
        return error_response(409, "INVALID_STATUS", "This request isn't pending anymore.")
    error = _closed_ride_error(req.ride)
    if error:
        return error

    req.status = "declined"
    db.session.commit()

    # TODO (emails task): email the rider that their request was declined.
    return jsonify({"request": request_to_dict(req)}), 200


@requests_bp.patch("/requests/<int:request_id>/remove")
@login_required
def remove_rider(request_id):
    """Ride details (driver) → remove (after the confirm dialog). accepted → removed.
    The seat goes back to the ride."""
    req, error = _driver_request(request_id)
    if error:
        return error

    ride = Ride.get_for_update(req.ride_id)  # lock the ride while its seats change
    db.session.refresh(req)  # read the status again now that the ride is locked
    if req.status != "accepted":
        db.session.rollback()
        return error_response(409, "INVALID_STATUS", "Only a confirmed rider can be removed.")
    error = _closed_ride_error(ride)
    if error:
        db.session.rollback()
        return error

    # The seat is freed automatically: seats_left counts seat-holding requests.
    req.status = "removed"
    db.session.commit()

    # TODO (emails task): email the rider that they were removed from the ride.
    return jsonify({"request": request_to_dict(req)}), 200
