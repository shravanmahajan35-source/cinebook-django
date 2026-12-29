"""Task 6: Admin Analytics Dashboard using optimized Django ORM aggregations + CSV Export."""
import csv
import json
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Count, F, Sum
from django.db.models.functions import ExtractHour, TruncDate
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from bookings.models import Booking
from movies.models import Screen, Theater

User = get_user_model()


def is_admin_user(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


@user_passes_test(is_admin_user, login_url="accounts:login")
def analytics_dashboard(request):
    now = timezone.localtime(timezone.now())
    today = now.date()

    # Parse custom date range filter (defaults to last 30 days)
    start_str = request.GET.get("start_date", "")
    end_str = request.GET.get("end_date", "")
    try:
        start_date = datetime.strptime(start_str, "%Y-%m-%d").date() if start_str else today - timedelta(days=30)
    except ValueError:
        start_date = today - timedelta(days=30)
    try:
        end_date = datetime.strptime(end_str, "%Y-%m-%d").date() if end_str else today
    except ValueError:
        end_date = today

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    base_bookings = Booking.objects.filter(
        created_at__date__gte=start_date,
        created_at__date__lte=end_date,
    )
    confirmed_all = Booking.objects.filter(status="confirmed")
    confirmed_filtered = base_bookings.filter(status="confirmed")

    # CSV Export (Task 6)
    if request.GET.get("export") == "csv":
        return _export_analytics_csv(confirmed_filtered, start_date, end_date)

    # Revenue KPIs (daily, weekly, monthly, yearly — pure SQL SUM aggregations)
    def rev_since(dt_date):
        agg = confirmed_all.filter(created_at__date__gte=dt_date).aggregate(
            rev=Sum(F("total_amount") + F("convenience_fee"))
        )
        return agg["rev"] or Decimal("0.00")

    revenue_daily = rev_since(today)
    revenue_weekly = rev_since(today - timedelta(days=7))
    revenue_monthly = rev_since(today - timedelta(days=30))
    revenue_yearly = rev_since(today - timedelta(days=365))

    range_stats = confirmed_filtered.aggregate(
        total_revenue=Sum(F("total_amount") + F("convenience_fee")),
        total_bookings=Count("id"),
        total_seats=Sum("seat_count"),
    )

    # Cancellation & refund stats
    status_breakdown = dict(
        base_bookings.values("status").annotate(c=Count("id")).values_list("status", "c")
    )
    cancelled_count = status_breakdown.get("cancelled", 0)
    refunded_count = status_breakdown.get("refunded", 0)
    failed_count = status_breakdown.get("failed", 0)
    total_all_in_range = sum(status_breakdown.values()) or 1
    cancellation_rate = round(((cancelled_count + refunded_count) / total_all_in_range) * 100, 1)

    # Booking trends (daily series)
    daily_trend = list(
        confirmed_filtered.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(bookings=Count("id"), revenue=Sum(F("total_amount") + F("convenience_fee")))
        .order_by("day")
    )
    trend_labels = [row["day"].strftime("%d %b") for row in daily_trend]
    trend_bookings = [row["bookings"] for row in daily_trend]
    trend_revenue = [float(row["revenue"] or 0) for row in daily_trend]

    # Peak booking hours (0–23)
    hourly_qs = (
        confirmed_filtered.annotate(hour=ExtractHour("created_at"))
        .values("hour")
        .annotate(count=Count("id"))
        .order_by("hour")
    )
    hourly_map = {row["hour"]: row["count"] for row in hourly_qs}
    hour_labels = [f"{h:02d}:00" for h in range(24)]
    hour_counts = [hourly_map.get(h, 0) for h in range(24)]

    # Most booked movies
    top_movies = list(
        confirmed_filtered.values("show__movie__title")
        .annotate(
            bookings=Count("id"),
            seats_sold=Sum("seat_count"),
            revenue=Sum(F("total_amount") + F("convenience_fee")),
        )
        .order_by("-bookings")[:8]
    )

    # Top-performing theaters & occupancy percentage
    theater_stats = list(
        confirmed_filtered.values(
            "show__screen__theater__id",
            "show__screen__theater__name",
            "show__screen__theater__city__name",
        )
        .annotate(
            bookings=Count("id"),
            seats_sold=Sum("seat_count"),
            revenue=Sum(F("total_amount") + F("convenience_fee")),
        )
        .order_by("-revenue")[:8]
    )
    # Compute capacity per theater in a single aggregated query
    capacity_map = {
        row["theater_id"]: (row["total_cap"] or 0)
        for row in Screen.objects.values("theater_id").annotate(
            total_cap=Sum(F("rows") * F("seats_per_row"))
        )
    }
    show_count_map = {
        row["show__screen__theater_id"]: row["shows"]
        for row in confirmed_filtered.values("show__screen__theater_id").annotate(
            shows=Count("show_id", distinct=True)
        )
    }
    for row in theater_stats:
        tid = row["show__screen__theater__id"]
        num_shows = max(1, show_count_map.get(tid, 1))
        total_cap = max(1, capacity_map.get(tid, 60) * num_shows)
        row["occupancy_pct"] = round(min(100.0, (row["seats_sold"] or 0) / total_cap * 100), 1)

    # User growth (daily new signups in range)
    user_growth_qs = list(
        User.objects.filter(date_joined__date__gte=start_date, date_joined__date__lte=end_date)
        .annotate(day=TruncDate("date_joined"))
        .values("day")
        .annotate(new_users=Count("id"))
        .order_by("day")
    )
    user_labels = [row["day"].strftime("%d %b") for row in user_growth_qs]
    user_counts = [row["new_users"] for row in user_growth_qs]
    total_users = User.objects.count()

    context = {
        "start_date": start_date.strftime("%Y-%m-%d"),
        "end_date": end_date.strftime("%Y-%m-%d"),
        "revenue_daily": revenue_daily,
        "revenue_weekly": revenue_weekly,
        "revenue_monthly": revenue_monthly,
        "revenue_yearly": revenue_yearly,
        "range_revenue": range_stats["total_revenue"] or Decimal("0.00"),
        "range_bookings": range_stats["total_bookings"] or 0,
        "range_seats": range_stats["total_seats"] or 0,
        "total_users": total_users,
        "cancelled_count": cancelled_count,
        "refunded_count": refunded_count,
        "failed_count": failed_count,
        "cancellation_rate": cancellation_rate,
        "top_movies": top_movies,
        "theater_stats": theater_stats,
        "total_theaters": Theater.objects.filter(is_active=True).count(),
        "trend_labels_json": json.dumps(trend_labels),
        "trend_bookings_json": json.dumps(trend_bookings),
        "trend_revenue_json": json.dumps(trend_revenue),
        "hour_labels_json": json.dumps(hour_labels),
        "hour_counts_json": json.dumps(hour_counts),
        "user_labels_json": json.dumps(user_labels),
        "user_counts_json": json.dumps(user_counts),
    }
    return render(request, "dashboard/analytics.html", context)


def _export_analytics_csv(confirmed_qs, start_date, end_date):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="cinebook_analytics_{start_date}_to_{end_date}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(
        ["Booking Code", "Date", "Movie", "Theater", "City", "Seats", "Subtotal (INR)", "Fee (INR)", "Grand Total (INR)", "Status"]
    )
    rows = confirmed_qs.select_related(
        "show__movie", "show__screen__theater", "show__screen__theater__city"
    ).iterator(chunk_size=1000)
    for b in rows:
        writer.writerow(
            [
                b.booking_code,
                b.created_at.strftime("%Y-%m-%d %H:%M"),
                b.show.movie.title,
                b.show.screen.theater.name,
                b.show.screen.theater.city.name,
                b.seat_labels_snapshot,
                f"{b.total_amount:.2f}",
                f"{b.convenience_fee:.2f}",
                f"{b.grand_total:.2f}",
                b.status,
            ]
        )
    return response
