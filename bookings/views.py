"""Views for Task 2 (PDF download), Task 4 (Payment & Webhook), and Task 5 (Seat Selection & Live Availability)."""
import json
import uuid
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from movies.models import Show
from .models import Booking, PaymentTransaction, Seat, SeatReservation
from .services import (
    SeatUnavailableError,
    cleanup_expired_reservations,
    confirm_booking_payment,
    create_payment_order,
    fail_or_cancel_payment,
    reserve_seats_atomic,
    verify_razorpay_signature,
    verify_webhook_signature,
)
from .tasks import send_booking_confirmation_email
from .ticket_pdf import generate_ticket_pdf_bytes


def _build_seat_grid(show, user):
    cleanup_expired_reservations(show=show)
    seats = list(Seat.objects.filter(screen=show.screen).order_by("row_label", "seat_number"))
    now = timezone.now()
    locks = {
        r.seat_id: r
        for r in SeatReservation.objects.filter(show=show).select_related("user")
    }

    rows = {}
    my_reserved_ids = []
    my_expires_at = None

    for seat in seats:
        lock = locks.get(seat.id)
        if lock:
            if lock.status == "booked":
                state = "booked"
            elif user.is_authenticated and lock.user_id == user.id and lock.expires_at > now:
                state = "selected"
                my_reserved_ids.append(seat.id)
                if my_expires_at is None or lock.expires_at < my_expires_at:
                    my_expires_at = lock.expires_at
            elif lock.expires_at > now:
                state = "reserved"
            else:
                state = "available"
        else:
            state = "available"

        rows.setdefault(seat.row_label, []).append(
            {
                "id": seat.id,
                "label": seat.label,
                "number": seat.seat_number,
                "category": seat.category,
                "price": round(float(show.ticket_price * seat.price_multiplier), 2),
                "state": state,
            }
        )

    remaining_seconds = 0
    if my_expires_at:
        remaining_seconds = max(0, int((my_expires_at - now).total_seconds()))

    return rows, my_reserved_ids, remaining_seconds


def seat_selection(request, show_id):
    """Task 5: Visual seat selection with live availability & 2-minute hold timer."""
    show = get_object_or_404(
        Show.objects.select_related("movie", "language", "screen", "screen__theater", "screen__theater__city"),
        id=show_id,
        is_active=True,
    )
    rows, my_reserved_ids, remaining_seconds = _build_seat_grid(show, request.user)
    context = {
        "show": show,
        "rows": rows,
        "my_reserved_ids": my_reserved_ids,
        "remaining_seconds": remaining_seconds,
        "lock_duration": getattr(settings, "SEAT_LOCK_DURATION_SECONDS", 120),
    }
    return render(request, "bookings/seat_selection.html", context)


def seat_availability_api(request, show_id):
    """JSON endpoint polled by the seat selection UI for live availability updates."""
    show = get_object_or_404(Show, id=show_id, is_active=True)
    rows, my_reserved_ids, remaining_seconds = _build_seat_grid(show, request.user)
    flat_states = {}
    for seat_list in rows.values():
        for s in seat_list:
            flat_states[str(s["id"])] = s["state"]
    return JsonResponse(
        {
            "states": flat_states,
            "my_reserved_ids": my_reserved_ids,
            "remaining_seconds": remaining_seconds,
        }
    )


@login_required
@require_POST
def reserve_seats(request, show_id):
    """Task 5: Atomically hold selected seats for 2 minutes and redirect to checkout."""
    show = get_object_or_404(Show, id=show_id, is_active=True)
    raw_ids = request.POST.getlist("seat_ids")
    if not raw_ids and request.POST.get("seat_ids_csv"):
        raw_ids = [s.strip() for s in request.POST.get("seat_ids_csv", "").split(",") if s.strip().isdigit()]
    try:
        seat_ids = [int(x) for x in raw_ids if str(x).isdigit()]
        booking, _ = reserve_seats_atomic(request.user, show, seat_ids)
    except SeatUnavailableError as exc:
        messages.error(request, str(exc))
        return redirect("bookings:seat_selection", show_id=show.id)

    messages.success(
        request,
        f"Seats {booking.seat_labels_snapshot} are reserved for 2 minutes. Please complete payment.",
    )
    return redirect("bookings:checkout", booking_code=booking.booking_code)


@login_required
def checkout(request, booking_code):
    """Task 4: Order summary + Razorpay payment (with Test Simulator fallback when keys are blank)."""
    booking = get_object_or_404(
        Booking.objects.select_related(
            "show", "show__movie", "show__language", "show__screen", "show__screen__theater", "show__screen__theater__city"
        ),
        booking_code=booking_code,
        user=request.user,
    )
    if booking.status == "confirmed":
        return redirect("bookings:booking_success", booking_code=booking.booking_code)

    cleanup_expired_reservations(show=booking.show)
    active_lock = (
        SeatReservation.objects.filter(booking=booking, status="reserved")
        .order_by("expires_at")
        .first()
    )
    remaining_seconds = 0
    if active_lock:
        remaining_seconds = max(0, int((active_lock.expires_at - timezone.now()).total_seconds()))

    if not active_lock and booking.status == "pending":
        booking.status = "cancelled"
        booking.save(update_fields=["status", "updated_at"])
        messages.warning(request, "Your 2-minute seat hold expired. Please select your seats again.")
        return redirect("bookings:seat_selection", show_id=booking.show_id)

    # Reuse latest initiated order or create a fresh one (supports retry)
    txn = booking.payments.filter(status="initiated").order_by("-created_at").first()
    if not txn:
        txn = create_payment_order(booking, request.user)

    context = {
        "booking": booking,
        "txn": txn,
        "remaining_seconds": remaining_seconds,
        "razorpay_enabled": settings.RAZORPAY_ENABLED,
        "razorpay_key_id": settings.RAZORPAY_KEY_ID,
        "amount_paise": int(booking.grand_total * 100),
    }
    return render(request, "bookings/checkout.html", context)


@login_required
@require_POST
def verify_payment(request, booking_code):
    """Task 4: Server-side payment verification (Razorpay callback or Demo Test Simulator)."""
    booking = get_object_or_404(Booking, booking_code=booking_code, user=request.user)
    order_id = request.POST.get("razorpay_order_id", "")
    payment_id = request.POST.get("razorpay_payment_id", "")
    signature = request.POST.get("razorpay_signature", "")
    action = request.POST.get("action", "verify")

    if action == "fail":
        fail_or_cancel_payment(order_id, status="failed", reason="User simulated payment failure")
        messages.error(request, "Payment failed. Your reserved seats have been released.")
        return redirect("bookings:booking_history")

    if action == "cancel":
        fail_or_cancel_payment(order_id, status="cancelled", reason="Cancelled by user")
        messages.warning(request, "Payment cancelled. Reserved seats have been released.")
        return redirect("bookings:seat_selection", show_id=booking.show_id)

    if settings.RAZORPAY_ENABLED:
        if not verify_razorpay_signature(order_id, payment_id, signature):
            fail_or_cancel_payment(order_id, status="failed", reason="Invalid Razorpay signature")
            messages.error(request, "Payment signature verification failed. Seats released.")
            return redirect("bookings:booking_history")
    else:
        payment_id = payment_id or f"pay_demo_{uuid.uuid4().hex[:12]}"
        signature = signature or "demo_verified_signature"

    confirmed_booking, newly_confirmed = confirm_booking_payment(
        order_id=order_id,
        payment_id=payment_id,
        signature=signature,
        from_webhook=False,
    )

    if newly_confirmed:
        # Task 2: Queue non-blocking async email via Celery
        try:
            send_booking_confirmation_email.delay(confirmed_booking.id)
        except Exception:
            # Booking must NEVER fail or block waiting for email broker
            pass
        messages.success(request, "Payment verified! Your booking is confirmed and your PDF ticket is ready.")
    else:
        messages.info(request, "This booking was already confirmed (duplicate confirmation safely ignored).")

    return redirect("bookings:booking_success", booking_code=confirmed_booking.booking_code)


@csrf_exempt
@require_POST
def razorpay_webhook(request):
    """Task 4: Server-side Razorpay webhook verification & idempotent state update."""
    signature = request.headers.get("X-Razorpay-Signature", "")
    raw_body = request.body
    if settings.RAZORPAY_ENABLED and not verify_webhook_signature(raw_body, signature):
        return JsonResponse({"error": "Invalid webhook signature"}, status=400)

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)

    event = payload.get("event", "")
    payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    order_id = payment_entity.get("order_id", "")
    payment_id = payment_entity.get("id", "")

    if not order_id:
        return JsonResponse({"status": "ignored"})

    if event == "payment.captured":
        try:
            booking, newly_confirmed = confirm_booking_payment(
                order_id=order_id,
                payment_id=payment_id or f"wh_{order_id}",
                signature=signature,
                from_webhook=True,
            )
            if newly_confirmed:
                try:
                    send_booking_confirmation_email.delay(booking.id)
                except Exception:
                    pass
        except PaymentTransaction.DoesNotExist:
            return JsonResponse({"error": "Transaction not found"}, status=404)
    elif event == "payment.failed":
        try:
            fail_or_cancel_payment(
                order_id=order_id,
                status="failed",
                reason=payment_entity.get("error_description", "Webhook payment failure"),
            )
        except PaymentTransaction.DoesNotExist:
            return JsonResponse({"error": "Transaction not found"}, status=404)

    return JsonResponse({"status": "ok"})


@login_required
def retry_payment(request, booking_code):
    """Task 4: Retry payment for a failed/cancelled booking by re-locking seats if still free."""
    booking = get_object_or_404(Booking, booking_code=booking_code, user=request.user)
    if booking.status == "confirmed":
        return redirect("bookings:booking_success", booking_code=booking.booking_code)

    seat_ids = list(booking.seats.values_list("id", flat=True))
    try:
        new_booking, _ = reserve_seats_atomic(request.user, booking.show, seat_ids)
    except SeatUnavailableError as exc:
        messages.error(request, f"Cannot retry automatically: {exc}")
        return redirect("bookings:seat_selection", show_id=booking.show_id)

    create_payment_order(new_booking, request.user)
    return redirect("bookings:checkout", booking_code=new_booking.booking_code)


@login_required
def booking_success(request, booking_code):
    booking = get_object_or_404(
        Booking.objects.select_related(
            "show", "show__movie", "show__language", "show__screen", "show__screen__theater", "show__screen__theater__city"
        ),
        booking_code=booking_code,
        user=request.user,
    )
    latest_txn = booking.payments.filter(status="success").order_by("-created_at").first()
    return render(request, "bookings/booking_success.html", {"booking": booking, "txn": latest_txn})


@login_required
def booking_history(request):
    """Task 2 & Task 4: Complete booking & payment history with ticket PDF download and retry."""
    bookings = (
        Booking.objects.filter(user=request.user)
        .select_related("show", "show__movie", "show__language", "show__screen", "show__screen__theater", "show__screen__theater__city")
        .prefetch_related("payments")
        .order_by("-created_at")
    )
    return render(request, "bookings/booking_history.html", {"bookings": bookings})


@login_required
def download_ticket_pdf(request, booking_code):
    """Task 2: Download PDF ticket with QR code from booking history."""
    booking = get_object_or_404(
        Booking.objects.select_related(
            "user", "show", "show__movie", "show__language", "show__screen", "show__screen__theater", "show__screen__theater__city"
        ),
        booking_code=booking_code,
        user=request.user,
        status="confirmed",
    )
    pdf_bytes = generate_ticket_pdf_bytes(booking)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="CineBook_{booking.booking_code}.pdf"'
    return response
