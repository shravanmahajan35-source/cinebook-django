"""Task 2 & Task 5: Celery async tasks for ticket emailing with auto-retry and expired seat cleanup."""
import logging
from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

from .models import Booking
from .services import cleanup_expired_reservations
from .ticket_pdf import generate_ticket_pdf_bytes

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    autoretry_for=(SMTPException, ConnectionError, TimeoutError, OSError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_kwargs={"max_retries": 3},
)
def send_booking_confirmation_email(self, booking_id: int) -> bool:
    """Send booking confirmation email with attached PDF ticket asynchronously."""
    booking = (
        Booking.objects.select_related(
            "user",
            "show",
            "show__movie",
            "show__language",
            "show__screen",
            "show__screen__theater",
            "show__screen__theater__city",
        )
        .filter(id=booking_id, status="confirmed")
        .first()
    )
    if not booking:
        logger.warning("Booking %s not found or not confirmed; skipping email.", booking_id)
        return False

    recipient = booking.user.email
    if not recipient:
        logger.warning("User %s has no email address; skipping ticket email.", booking.user.username)
        return False

    pdf_bytes = generate_ticket_pdf_bytes(booking)
    subject = f"Your CineBook Ticket — {booking.show.movie.title} ({booking.booking_code})"
    body = (
        f"Hi {booking.user.first_name or booking.user.username},\n\n"
        f"Your movie booking is confirmed!\n\n"
        f"Booking ID: {booking.booking_code}\n"
        f"Movie: {booking.show.movie.title} ({booking.show.language.name})\n"
        f"Theater: {booking.show.screen.theater.name}, {booking.show.screen.theater.city.name}\n"
        f"Screen: {booking.show.screen.name}\n"
        f"Date & Time: {booking.show.show_date} at {booking.show.start_time.strftime('%I:%M %p')}\n"
        f"Seats: {booking.seat_labels_snapshot}\n"
        f"Total Paid: INR {booking.grand_total:.2f}\n\n"
        f"Your PDF ticket with QR code is attached to this email.\n"
        f"Enjoy the show!\n"
        f"— CineBook Team"
    )

    email = EmailMessage(
        subject=subject,
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )
    email.attach(
        filename=f"CineBook_{booking.booking_code}.pdf",
        content=pdf_bytes,
        mimetype="application/pdf",
    )
    email.send(fail_silently=False)

    booking.email_sent = True
    booking.email_sent_at = timezone.now()
    booking.save(update_fields=["email_sent", "email_sent_at"])
    logger.info("Ticket email sent for booking %s to %s", booking.booking_code, recipient)
    return True


@shared_task
def release_expired_reservations() -> int:
    """Periodic Celery Beat task to release expired 2-minute seat reservations."""
    released = cleanup_expired_reservations()
    if released:
        logger.info("Released %s expired seat reservation(s).", released)
    return released
