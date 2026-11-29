from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


# Request statuses that hold a seat. A rider who confirms the trip ("completed")
# keeps their seat, so completing never frees one up.
SEAT_HOLDING_STATUSES = ("accepted", "completed")


class User(UserMixin, db.Model):
    __tablename__ = "users"  # "user" is a reserved word in PostgreSQL

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    contact_pref = db.Column(db.String(10), nullable=False, default="email")
    phone = db.Column(db.String(30))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    rides = db.relationship("Ride", back_populates="driver")
    ride_requests = db.relationship("RideRequest", back_populates="rider")
    # One vehicle per user (or None). Rides show the driver's current vehicle.
    vehicle = db.relationship(
        "Vehicle", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.CheckConstraint("contact_pref IN ('email', 'phone')", name="ck_users_contact_pref"),
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        # Never include password_hash here
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "is_verified": self.is_verified,
            "contact_pref": self.contact_pref,
            "phone": self.phone,
        }

    def __repr__(self):
        return f"<User {self.email}>"


class Ride(db.Model):
    __tablename__ = "rides"

    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    origin = db.Column(db.String(120), nullable=False)
    destination = db.Column(db.String(120), nullable=False)
    depart_at = db.Column(db.DateTime(timezone=True), nullable=False)
    arrive_at = db.Column(db.DateTime(timezone=True))  # optional estimate
    pickup_point = db.Column(db.String(200), nullable=False)
    dropoff_point = db.Column(db.String(200), nullable=False)
    max_seats = db.Column(db.Integer, nullable=False)
    price_per_seat = db.Column(db.Numeric(8, 2), nullable=False)
    notes = db.Column(db.String(500))
    status = db.Column(db.String(20), nullable=False, default="open")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    driver = db.relationship("User", back_populates="rides")
    ride_requests = db.relationship(
        "RideRequest", back_populates="ride", cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.CheckConstraint("max_seats BETWEEN 1 AND 7", name="ck_rides_max_seats"),
        db.CheckConstraint("price_per_seat > 0", name="ck_rides_price"),
        db.CheckConstraint(
            "arrive_at IS NULL OR arrive_at > depart_at", name="ck_rides_arrive_after_depart"
        ),
        db.CheckConstraint(
            "status IN ('open', 'cancelled', 'completed')", name="ck_rides_status"
        ),
        db.Index("ix_rides_destination_depart_at", "destination", "depart_at"),
    )

    # A ride is full when seats_left is 0. There's no stored "full" status,
    # so the seat count can't drift out of sync with the requests.
    @property
    def seats_taken(self):
        return sum(1 for r in self.ride_requests if r.status in SEAT_HOLDING_STATUSES)

    @property
    def seats_left(self):
        return max(self.max_seats - self.seats_taken, 0)

    @property
    def is_full(self):
        return self.seats_left == 0

    @classmethod
    def get_for_update(cls, ride_id):
        """The ride with its row locked until the transaction commits or rolls back,
        and its requests freshly loaded. Use it in every endpoint that changes who
        holds a seat (accept, remove, cancel), so two accepts can't both take the last seat."""
        return db.session.execute(
            db.select(cls)
            .where(cls.id == ride_id)
            .with_for_update(of=cls)
            .options(db.selectinload(cls.ride_requests))
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()

    def __repr__(self):
        return f"<Ride {self.id} {self.origin} -> {self.destination}>"


class RideRequest(db.Model):
    __tablename__ = "ride_requests"

    id = db.Column(db.Integer, primary_key=True)
    ride_id = db.Column(db.Integer, db.ForeignKey("rides.id"), nullable=False)
    rider_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    ride = db.relationship("Ride", back_populates="ride_requests")
    rider = db.relationship("User", back_populates="ride_requests")

    __table_args__ = (
        db.UniqueConstraint("ride_id", "rider_id", name="uq_ride_requests_ride_rider"),
        db.CheckConstraint(
            "status IN ('pending', 'accepted', 'declined', 'cancelled', 'removed', 'completed')",
            name="ck_ride_requests_status",
        ),
    )

    def __repr__(self):
        return f"<RideRequest ride={self.ride_id} rider={self.rider_id} {self.status}>"


class Vehicle(db.Model):
    __tablename__ = "vehicles"

    id = db.Column(db.Integer, primary_key=True)
    # unique=True: one vehicle per user. Plates are not unique (people share cars).
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    make = db.Column(db.String(50), nullable=False)
    model = db.Column(db.String(50), nullable=False)
    colour = db.Column(db.String(30), nullable=False)
    plate = db.Column(db.String(10), nullable=False)
    seats = db.Column(db.Integer, nullable=False)  # default seats for new rides
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    user = db.relationship("User", back_populates="vehicle")

    __table_args__ = (
        db.CheckConstraint("seats BETWEEN 1 AND 7", name="ck_vehicles_seats"),
    )

    def to_dict(self):
        return {
            "make": self.make,
            "model": self.model,
            "colour": self.colour,
            "plate": self.plate,
            "seats": self.seats,
        }

    def __repr__(self):
        return f"<Vehicle {self.plate} user={self.user_id}>"
