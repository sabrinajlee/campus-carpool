"""Emails sent with Resend.

Every email goes through _send. Without RESEND_API_KEY the email is logged in the
backend terminal instead, and a failed send is logged and never raises, so an email
can't fail the user's request. Call these after db.session.commit().
"""
from html import escape
from zoneinfo import ZoneInfo

import resend
from flask import current_app

LOCAL_TZ = ZoneInfo("America/Toronto")


def _send(to, subject, text, html):
    config = current_app.config
    override = config["EMAIL_OVERRIDE_TO"]
    if override:
        text = f"(For: {to})\n\n{text}"
        html = f"<p>(For: {escape(to)})</p>{html}"
        to = override

    if not config["RESEND_API_KEY"]:
        current_app.logger.warning(
            "\n\n=== EMAIL (dev mode, no RESEND_API_KEY) ===\nTo: %s\nSubject: %s\n\n%s\n"
            "===========================================\n",
            to,
            subject,
            text,
        )
        return

    try:
        resend.api_key = config["RESEND_API_KEY"]
        resend.Emails.send(
            {
                "from": config["EMAIL_FROM"],
                "to": [to],
                "subject": subject,
                "text": text,
                "html": html,
            }
        )
    except Exception:
        current_app.logger.exception("Email to %s failed (subject: %s)", to, subject)


def _compose(paragraphs, link_label, url):
    """Plain text and HTML versions of the same short email. The HTML escapes
    everything, since paragraphs include names and places users typed."""
    text = "\n\n".join([*paragraphs, f"{link_label}: {url}"])
    html = "".join(f"<p>{escape(p)}</p>" for p in paragraphs)
    html += f'<p><a href="{escape(url)}">{escape(link_label)}</a></p>'
    return text, html


def _when(dt):
    """'Fri, Dec 5 at 3:30 PM' in Toronto time."""
    local = dt.astimezone(LOCAL_TZ)
    hour = local.hour % 12 or 12
    return f"{local:%a, %b} {local.day} at {hour}:{local:%M} {local:%p}"


def _route(ride):
    return f"{ride.origin} → {ride.destination}"


def _ride_link(ride):
    return f"{current_app.config['FRONTEND_ORIGIN']}/rides/{ride.id}"


def _send_ride_email(to_user, subject, message, ride):
    """An email about a ride: a greeting, what happened, the route and time, and a link."""
    text, html = _compose(
        [
            f"Hi {to_user.name},",
            message,
            f"{_route(ride)}, {_when(ride.depart_at)}",
        ],
        "View the ride",
        _ride_link(ride),
    )
    _send(to_user.email, subject, text, html)


def send_verification_email(to_email, verify_link):
    hours = current_app.config["VERIFY_TOKEN_MAX_AGE"] // 3600
    text, html = _compose(
        [
            "Welcome to Campus Carpool!",
            f"Verify your email to activate your account. The link expires in {hours} hours.",
        ],
        "Verify your email",
        verify_link,
    )
    _send(to_email, "Verify your Campus Carpool account", text, html)


def send_new_request_email(req):
    ride = req.ride
    _send_ride_email(
        ride.driver,
        f"{req.rider.name} requested a seat",
        f"{req.rider.name} requested a seat on your ride. Accept or decline it on the ride page.",
        ride,
    )


def send_rider_cancelled_email(req):
    ride = req.ride
    _send_ride_email(
        ride.driver,
        f"{req.rider.name} cancelled their request",
        f"{req.rider.name} cancelled their request for a seat on your ride.",
        ride,
    )


def send_request_accepted_email(req):
    ride = req.ride
    _send_ride_email(
        req.rider,
        "Your seat request was accepted",
        f"{ride.driver.name} accepted your seat request. "
        "Their contact info is now on the ride page.",
        ride,
    )


def send_request_declined_email(req):
    ride = req.ride
    _send_ride_email(
        req.rider,
        "Your seat request was declined",
        f"{ride.driver.name} declined your seat request.",
        ride,
    )


def send_rider_removed_email(req):
    ride = req.ride
    _send_ride_email(
        req.rider,
        "You were removed from a ride",
        f"{ride.driver.name} removed you from their ride.",
        ride,
    )


def send_ride_cancelled_emails(ride):
    """One email to each rider whose request was pending or accepted when the ride was cancelled."""
    for req in ride.ride_requests:
        if req.status in ("pending", "accepted"):
            _send_ride_email(
                req.rider,
                "Your ride was cancelled",
                f"{ride.driver.name} cancelled the ride.",
                ride,
            )
