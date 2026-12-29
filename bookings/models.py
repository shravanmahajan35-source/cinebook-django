"""Models for Task 2 (PDF/Email Tickets), Task 4 (Payments & Idempotency), and Task 5 (Atomic Seat Reservation)."""
import uuid
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone

from movies.models import Screen, Show


def default_lock_expiry():
    return timezone.now() + timedelta(seconds=getattr(settings, "SEAT_LOCK_DURATION_SECONDS", 120))


class Seat(models.Model):
    CATEGORY_CHOICES = [
        ("standard", "Standard"),
        ("premium", "Premium"),
        ("recliner", "Recliner"),
    ]
    screen = models.ForeignKey(Screen, on_delete=models.CASCADE, related_name="seats")
    row_label = models.CharField(max_length=2)
    seat_number = models.PositiveSmallIntegerField()
    category = models.CharField(max_length=15, choices=CATEGORY_CHOICES, default="standard")
    price_multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=1.00)

    class Meta:
        unique_together = ("screen", "row_label", "seat_number")
        ordering = ["row_label", "seat_number"]

    @property
    def label(self):
        return f"{self.row_label}{self.seat_number}"

    def __str__(self):
        return f"{self.screen.name} — {self.label} ({self.category})"


class Booking(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending Payment"),
        ("confirmed", "Confirmed"),
        ("failed", "Payment Failed"),
        ("cancelled", "Cancelled"),
        ("refunded", "Refunded"),
    ]

    booking_code = models.CharField(max_length=24, unique=True, db_index=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    show = models.ForeignKey(Show, on_delete=models.PROTECT, related_name="bookings")
    seats = models.ManyToManyField(Seat, related_name="bookings")
    seat_count = models.PositiveSmallIntegerField(default=0)
    seat_labels_snapshot = models.CharField(max_length=255, blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    convenience_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default="pending", db_index=True)
    email_sent = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_booking_status_created"),
            models.Index(fields=["show", "status"], name="idx_booking_show_status"),
            models.Index(fields=["user", "status", "-created_at"], name="idx_booking_user_hist"),
            models.Index(fields=["created_at", "total_amount"], name="idx_booking_rev_date"),
        ]

    def save(self, *args, **kwargs):
        if not self.booking_code:
            self.booking_code = f"CB-{uuid.uuid4().hex[:10].upper()}"
        super().save(*args, **kwargs)

    @property
    def grand_total(self):
        return self.total_amount + self.convenience_fee

    def __str__(self):
        return f"{self.booking_code} — {self.user.username} ({self.status})"


class SeatReservation(models.Model):
    """Task 5: Temporary 2-minute seat hold or permanently booked seat lock per show."""
    STATUS_CHOICES = [
        ("reserved", "Temporarily Reserved"),
        ("booked", "Booked"),
    ]
    show = models.ForeignKey(Show, on_delete=models.CASCADE, related_name="seat_reservations")
    seat = models.ForeignKey(Seat, on_delete=models.CASCADE, related_name="reservations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="seat_reservations")
    booking = models.ForeignKey(
        Booking, on_delete=models.SET_NULL, null=True, blank=True, related_name="seat_locks"
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="reserved", db_index=True)
    expires_at = models.DateTimeField(default=default_lock_expiry, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("show", "seat")
        indexes = [
            models.Index(fields=["show", "status", "expires_at"], name="idx_res_show_stat_exp"),
        ]

    @property
    def is_expired(self):
        return self.status == "reserved" and self.expires_at <= timezone.now()

    def __str__(self):
        return f"{self.show_id} | {self.seat.label} — {self.status}"


class PaymentTransaction(models.Model):
    """Task 4: Server-side payment tracking with idempotency protection."""
    GATEWAY_CHOICES = [
        ("razorpay", "Razorpay"),
        ("demo", "Razorpay Test Simulator"),
    ]
    STATUS_CHOICES = [
        ("initiated", "Initiated"),
        ("success", "Success"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
        ("refunded", "Refunded"),
    ]

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="payments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments")
    gateway = models.CharField(max_length=20, choices=GATEWAY_CHOICES, default="demo")
    gateway_order_id = models.CharField(max_length=100, unique=True, db_index=True)
    gateway_payment_id = models.CharField(max_length=100, blank=True, null=True, unique=True)
    gateway_signature = models.CharField(max_length=255, blank=True)
    idempotency_key = models.CharField(max_length=100, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=5, default="INR")
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default="initiated", db_index=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    webhook_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="idx_pay_status_created"),
        ]

    def __str__(self):
        return f"{self.gateway_order_id} — {self.status} (₹{self.amount})"
