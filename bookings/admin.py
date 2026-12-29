from django.contrib import admin
from .models import Booking, PaymentTransaction, Seat, SeatReservation


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ("screen", "row_label", "seat_number", "category", "price_multiplier")
    list_filter = ("screen__theater", "category")


@admin.register(SeatReservation)
class SeatReservationAdmin(admin.ModelAdmin):
    list_display = ("show", "seat", "user", "status", "expires_at")
    list_filter = ("status", "expires_at")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("booking_code", "user", "show", "seat_labels_snapshot", "total_amount", "status", "email_sent", "created_at")
    list_filter = ("status", "email_sent", "created_at")
    search_fields = ("booking_code", "user__username", "show__movie__title")
    date_hierarchy = "created_at"


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ("gateway_order_id", "gateway_payment_id", "booking", "amount", "status", "gateway", "webhook_verified", "created_at")
    list_filter = ("status", "gateway", "webhook_verified")
    search_fields = ("gateway_order_id", "gateway_payment_id", "booking__booking_code")
