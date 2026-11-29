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


# ---------- vehicle (Car details) ----------
