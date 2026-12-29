from django.urls import path
from . import views

app_name = "bookings"

urlpatterns = [
    path("show/<int:show_id>/seats/", views.seat_selection, name="seat_selection"),
    path("show/<int:show_id>/availability/", views.seat_availability_api, name="seat_availability_api"),
    path("show/<int:show_id>/reserve/", views.reserve_seats, name="reserve_seats"),
    path("checkout/<str:booking_code>/", views.checkout, name="checkout"),
    path("verify/<str:booking_code>/", views.verify_payment, name="verify_payment"),
    path("retry/<str:booking_code>/", views.retry_payment, name="retry_payment"),
    path("webhook/razorpay/", views.razorpay_webhook, name="razorpay_webhook"),
    path("success/<str:booking_code>/", views.booking_success, name="booking_success"),
    path("history/", views.booking_history, name="booking_history"),
    path("ticket/<str:booking_code>/pdf/", views.download_ticket_pdf, name="download_ticket_pdf"),
]
