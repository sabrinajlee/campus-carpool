"""Seat requests: a rider asks for a seat on a ride, and the request then moves
through its statuses (docs/api-spec.md, "Ride requests").

This file has the rider side: request a seat, cancel my request.
The driver side (accept, decline, remove) and complete go here too, below.
"""
from datetime import datetime, timezone

from flask import Blueprint, jsonify
from flask_login import current_user, login_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.errors import error_response
from app.extensions import db
from app.models import Ride, RideRequest

requests_bp = Blueprint("ride_requests", __name__)


# ---------- helpers (shared by every request endpoint) ----------

def request_to_dict(req):
    """The request object from docs/api-spec.md.
    The rider's phone and email are only filled in once the request is accepted."""
    accepted = req.status == "accepted"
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


def lock_ride(ride_id):
    """Load the ride and lock its row until commit, so two seat changes on the
    same ride (accept, cancel, remove) can't run at the same time."""
    return db.session.execute(
        select(Ride).where(Ride.id == ride_id).with_for_update()
    ).scalar_one_or_none()


def seats_taken(ride):
    return sum(1 for r in ride.ride_requests if r.status == "accepted")


def has_departed(ride):
    return ride.depart_at <= datetime.now(timezone.utc)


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

    if ride.status == "full" or seats_taken(ride) >= ride.max_seats:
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

    ride = lock_ride(req.ride_id)
    db.session.refresh(req)  # read the status again now that the ride is locked
    if req.status not in ("pending", "accepted"):
        db.session.rollback()
        return error_response(409, "INVALID_STATUS", "This request can't be cancelled anymore.")
    if has_departed(ride):
        db.session.rollback()
        return error_response(409, "INVALID_STATUS", "This ride has already left.")

    was_accepted = req.status == "accepted"
    req.status = "cancelled"
    if was_accepted and ride.status == "full":
        ride.status = "open"  # the seat is free again, so the ride shows in Explore
    db.session.commit()

    # TODO (emails task): email the driver that the rider cancelled (E6).
    return jsonify({"request": request_to_dict(req)}), 200
