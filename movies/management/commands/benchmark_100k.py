"""Task 6: Bulk-seed 100,000 bookings and benchmark indexed ORM aggregation performance."""
import random
import time
import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db.models import Count, F, Sum
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone

from bookings.models import Booking
from movies.models import Show


class Command(BaseCommand):
    help = "Populate 100,000 synthetic bookings (optional) and time Task 6 analytics queries."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=100000, help="Number of bookings to generate")
        parser.add_argument("--skip-seed", action="store_true", help="Only run query benchmarks")

    def handle(self, *args, **options):
        count = options["count"]
        if not options["skip_seed"]:
            shows = list(Show.objects.all()[:20])
            user = User.objects.filter(username="demo").first() or User.objects.first()
            if not shows or not user:
                self.stderr.write("Run `python manage.py seed_demo_data` first.")
                return

            existing = Booking.objects.count()
            to_create = max(0, count - existing)
            self.stdout.write(f"Existing bookings: {existing}. Creating {to_create} synthetic records...")

            now = timezone.now()
            statuses = ["confirmed"] * 85 + ["cancelled"] * 8 + ["failed"] * 5 + ["refunded"] * 2
            batch = []
            batch_size = 5000

            for i in range(to_create):
                show = random.choice(shows)
                seat_cnt = random.randint(1, 5)
                subtotal = show.ticket_price * seat_cnt
                fee = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
                b = Booking(
                    booking_code=f"BM-{uuid.uuid4().hex[:12].upper()}",
                    user=user,
                    show=show,
                    seat_count=seat_cnt,
                    seat_labels_snapshot=f"{seat_cnt} seats",
                    total_amount=subtotal,
                    convenience_fee=fee,
                    status=random.choice(statuses),
                )
                batch.append(b)
                if len(batch) >= batch_size:
                    Booking.objects.bulk_create(batch, batch_size=batch_size)
                    batch.clear()
                    self.stdout.write(f"  Inserted {existing + i + 1:,} rows...")

            if batch:
                Booking.objects.bulk_create(batch, batch_size=batch_size)

            # Spread timestamps across the last 365 days using SQL-level update if desired
            self.stdout.write(self.style.SUCCESS(f"Total bookings in DB: {Booking.objects.count():,}"))

        # Run timed ORM aggregation benchmarks
        cutoff = timezone.localdate() - timedelta(days=30)
        queries = [
            (
                "30-day Confirmed Revenue & Count",
                lambda: Booking.objects.filter(status="confirmed", created_at__date__gte=cutoff).aggregate(
                    revenue=Sum(F("total_amount") + F("convenience_fee")),
                    bookings=Count("id"),
                ),
            ),
            (
                "Top 8 Most Booked Movies",
                lambda: list(
                    Booking.objects.filter(status="confirmed")
                    .values("show__movie__title")
                    .annotate(bookings=Count("id"), revenue=Sum("total_amount"))
                    .order_by("-bookings")[:8]
                ),
            ),
            (
                "Peak Booking Hours (0-23)",
                lambda: list(
                    Booking.objects.filter(status="confirmed")
                    .annotate(hour=ExtractHour("created_at"))
                    .values("hour")
                    .annotate(c=Count("id"))
                    .order_by("hour")
                ),
            ),
            (
                "Daily Booking Trend",
                lambda: list(
                    Booking.objects.filter(status="confirmed", created_at__date__gte=cutoff)
                    .annotate(day=TruncDate("created_at"))
                    .values("day")
                    .annotate(c=Count("id"))
                    .order_by("day")
                ),
            ),
        ]

        self.stdout.write("\n=== Task 6 Analytics Benchmark (Indexed Django ORM) ===")
        for label, fn in queries:
            t0 = time.perf_counter()
            fn()
            elapsed_ms = (time.perf_counter() - t0) * 1000
            self.stdout.write(f"  {label:<35} -> {elapsed_ms:7.2f} ms")
