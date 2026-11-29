"""drop the stored 'full' ride status

Revision ID: 3f9c2e7a1d4b
Revises: da152a58bc8a
Create Date: 2026-11-29 12:00:00.000000

Written by hand: Alembic's autogenerate does not detect changed CHECK constraints.

A ride is full when its accepted and completed requests reach max_seats
(Ride.seats_left in models.py), so rides.status no longer stores 'full'.
"""
from alembic import op


# revision identifiers, used by Alembic.
revision = '3f9c2e7a1d4b'
down_revision = 'da152a58bc8a'
branch_labels = None
depends_on = None


def upgrade():
    # Fullness now comes from the seat count, so a full ride is just open
    op.execute("UPDATE rides SET status = 'open' WHERE status = 'full'")
    op.drop_constraint('ck_rides_status', 'rides', type_='check')
    op.create_check_constraint(
        'ck_rides_status', 'rides', "status IN ('open', 'cancelled', 'completed')"
    )


def downgrade():
    # Rides stay 'open'; the old code worked out fullness from seats too
    op.drop_constraint('ck_rides_status', 'rides', type_='check')
    op.create_check_constraint(
        'ck_rides_status', 'rides', "status IN ('open', 'full', 'cancelled', 'completed')"
    )
