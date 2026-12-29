"""Core transactional services for Task 4 (Payments & Idempotency) and Task 5 (Atomic Seat Locking)."""
import hashlib
import hmac
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from movies.models import Movie
from .models import Booking, PaymentTransaction, Seat, SeatReservation


class SeatUnavailableError(Exception):
    """Raised when one or more requested seats are already reserved or booked."""


def cleanup_expired_reservations(show=None) -> int:
    """Release temporary seat reservations whose 2-minute lock window has expired."""
    now = timezone.now()
    qs = SeatReservation.objects.filter(status="reserved", expires_at__lte=now)
    if show is not None:
        qs = qs.filter(show=show)
    count, _ = qs.delete()
    return count


def compute_booking_amounts(show, seats) -> tuple[Decimal, Decimal]:
    """Calculate ticket subtotal and convenience fee server-side."""
    subtotal = Decimal("0.00")
    for seat in seats:
        subtotal += (show.ticket_price * seat.price_multiplier).quantize(Decimal("0.01"))
    convenience_fee = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
    return subtotal, convenience_fee


def reserve_seats_atomic(user, show, seat_ids: list[int]) -> tuple[Booking, timezone.datetime]:
    """
    Task 5: Concurrency-safe multi-seat reservation using Django atomic transactions
    and row-level locks (`select_for_update`). Holds seats for 2 minutes.
    """
    if not seat_ids:
        raise SeatUnavailableError("Please select at least one seat.")

    seat_ids = sorted(set(int(sid) for sid in seat_ids))
    now = timezone.now()
    lock_seconds = getattr(settings, "SEAT_LOCK_DURATION_SECONDS", 120)
    expires_at = now + timedelta(seconds=lock_seconds)

    with transaction.atomic():
        # Clear any expired holds for this show first
        SeatReservation.objects.filter(
            show=show, status="reserved", expires_at__lte=now
        ).delete()

        # Lock target seats in deterministic order to prevent deadlocks
        seats = list(
            Seat.objects.select_for_update()
            .filter(id__in=seat_ids, screen=show.screen)
            .order_by("id")
        )
        if len(seats) != len(seat_ids):
            raise SeatUnavailableError("One or more selected seats do not exist for this screen.")

        # Check existing active locks by other users or already booked seats
        active_locks = list(
            SeatReservation.objects.select_for_update().filter(show=show, seat_id__in=seat_ids)
        )
        for lock in active_locks:
            if lock.status == "booked":
                raise SeatUnavailableError(f"Seat {lock.seat.label} has already been booked.")
            if lock.user_id != user.id and lock.expires_at > now:
                raise SeatUnavailableError(
                    f"Seat {lock.seat.label} is temporarily reserved by another user. Please choose a different seat."
                )

        # Allow modifying selection before payment: release previous unbooked holds by this user for this show
        SeatReservation.objects.filter(
            show=show, user=user, status="reserved"
        ).exclude(seat_id__in=seat_ids).delete()

        subtotal, fee = compute_booking_amounts(show, seats)
        labels = ", ".join(s.label for s in sorted(seats, key=lambda x: (x.row_label, x.seat_number)))

        # Create or reuse pending booking for this user/show
        booking = (
            Booking.objects.select_for_update()
            .filter(user=user, show=show, status="pending")
            .order_by("-created_at")
            .first()
        )
        if booking:
            booking.total_amount = subtotal
            booking.convenience_fee = fee
            booking.seat_count = len(seats)
            booking.seat_labels_snapshot = labels
            booking.save()
        else:
            booking = Booking.objects.create(
                user=user,
                show=show,
                seat_count=len(seats),
                seat_labels_snapshot=labels,
                total_amount=subtotal,
                convenience_fee=fee,
                status="pending",
            )
        booking.seats.set(seats)

        # Upsert reservations for every selected seat
        for seat in seats:
            SeatReservation.objects.update_or_create(
                show=show,
                seat=seat,
                defaults={
                    "user": user,
                    "booking": booking,
                    "status": "reserved",
                    "expires_at": expires_at,
                },
            )

        return booking, expires_at


def create_payment_order(booking: Booking, user) -> PaymentTransaction:
    """Create a Razorpay order (or Demo Test Simulator order if API keys are absent)."""
    grand_total = booking.grand_total
    idempotency_key = f"idem_{booking.booking_code}_{uuid.uuid4().hex[:8]}"

    if settings.RAZORPAY_ENABLED:
        import razorpay
        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        order_data = client.order.create(
            {
                "amount": int(grand_total * 100),  # paise
                "currency": "INR",
                "receipt": booking.booking_code,
                "notes": {"booking_code": booking.booking_code, "user": user.username},
            }
        )
        order_id = order_data["id"]
        gateway = "razorpay"
    else:
        order_id = f"order_demo_{uuid.uuid4().hex[:14]}"
        gateway = "demo"

    return PaymentTransaction.objects.create(
        booking=booking,
        user=user,
        gateway=gateway,
        gateway_order_id=order_id,
        idempotency_key=idempotency_key,
        amount=grand_total,
        currency="INR",
        status="initiated",
    )


def verify_razorpay_signature(order_id: str, payment_id: str, signature: str) -> bool:
    """Server-side HMAC-SHA256 verification for Razorpay payments."""
    if not settings.RAZORPAY_ENABLED:
        return True
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def verify_webhook_signature(raw_body: bytes, received_signature: str) -> bool:
    """Server-side HMAC-SHA256 verification for Razorpay webhooks."""
    secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "").encode("utf-8")
    if not secret or not received_signature:
        return False
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received_signature)


def confirm_booking_payment(
    order_id: str,
    payment_id: str,
    signature: str = "",
    from_webhook: bool = False,
) -> tuple[Booking, bool]:
    """
    Task 4: Idempotent server-side payment confirmation.
    Returns (booking, newly_confirmed). Duplicate calls never create duplicate bookings.
    """
    with transaction.atomic():
        txn = (
            PaymentTransaction.objects.select_for_update()
            .select_related("booking", "booking__show", "booking__show__movie")
            .get(gateway_order_id=order_id)
        )
        booking = Booking.objects.select_for_update().get(id=txn.booking_id)

        # Idempotency guard: already confirmed
        if txn.status == "success" and booking.status == "confirmed":
            if from_webhook and not txn.webhook_verified:
                txn.webhook_verified = True
                txn.save(update_fields=["webhook_verified", "updated_at"])
            return booking, False

        txn.gateway_payment_id = payment_id
        txn.gateway_signature = signature
        txn.status = "success"
        if from_webhook:
            txn.webhook_verified = True
        txn.save()

        booking.status = "confirmed"
        booking.save(update_fields=["status", "updated_at"])

        # Convert temporary seat locks to permanent booked locks
        SeatReservation.objects.filter(booking=booking).update(
            status="booked",
            expires_at=timezone.now() + timedelta(days=3650),
        )

        # Increment movie popularity score atomically
        Movie.objects.filter(id=booking.show.movie_id).update(
            popularity_score=F("popularity_score") + booking.seat_count
        )

        return booking, True


def fail_or_cancel_payment(order_id: str, status: str = "failed", reason: str = "") -> Booking:
    """Release reserved seats automatically when a payment fails or is cancelled."""
    with transaction.atomic():
        txn = (
            PaymentTransaction.objects.select_for_update()
            .select_related("booking")
            .get(gateway_order_id=order_id)
        )
        booking = Booking.objects.select_for_update().get(id=txn.booking_id)

        if booking.status == "confirmed":
            return booking

        txn.status = status if status in ("failed", "cancelled") else "failed"
        txn.failure_reason = reason[:255]
        txn.save(update_fields=["status", "failure_reason", "updated_at"])

        booking.status = "failed" if txn.status == "failed" else "cancelled"
        booking.save(update_fields=["status", "updated_at"])

        # Immediately release reserved seats so other users can book them
        SeatReservation.objects.filter(booking=booking, status="reserved").delete()
        return booking
