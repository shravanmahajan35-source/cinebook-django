# CineBook — Online Movie Ticket Booking Platform (Python Django)

A full-stack, mobile-responsive BookMyShow-style movie ticket booking web application built with **Python Django**, implementing all 6 Elevance Skills internship tasks inside a single unified project.

## Implemented Internship Tasks (1–6)

1. **Movie Discovery with Search, Filters & Recommendations** — Title/cast search, multi-facet filtering (genre, language, city, theater, release date, rating, show timing), sorting (popularity, newest, rating, ticket price), live result counter, pagination, and personalized **Recommended for You** section powered by booking history and recently viewed movies.
2. **Automated PDF Ticket Generation & Async Email (Celery)** — Generates A5 landscape PDF tickets with embedded **QR code** via ReportLab, emails tickets asynchronously using **Celery** with automatic retry on transient SMTP failures, and supports one-click PDF downloads from booking history.
3. **Movie Management, Trailers, Reviews & Ratings** — Full Django Admin CRUD for movies, genres, languages, cast, theaters, screens, posters, and shows; privacy-enhanced YouTube trailer embedding (`youtube-nocookie.com`); verified-viewer-only reviews & ratings (must have booked and watched a past show); review editing, abuse reporting, verified badges, and similar/trending/recent recommendations.
4. **Complete Payment Workflow & Idempotency** — Server-side **Razorpay** integration (plus built-in **Test Simulator** when API keys are omitted), HMAC-SHA256 signature verification, webhook endpoint (`/bookings/webhook/razorpay/`), automatic seat release on failure/cancellation, retry workflow, idempotent booking confirmation, and full transaction history in user profile.
5. **Smart Seat Reservation & Live Availability** — Interactive multi-seat grid with live availability polling (every 5s), **2-minute temporary seat lock** with countdown timer and auto-release, modify-before-payment support, and atomic concurrency safety using Django transactions (`select_for_update()`).
6. **Admin Analytics Dashboard (100k+ Ready)** — Admin-only dashboard (`/dashboard/`) with daily/weekly/monthly/yearly revenue, booking trends, theater occupancy %, most booked movies, top theaters, peak booking hours, cancellation/refund stats, user growth, custom date range filters, **CSV export**, and composite DB indexes benchmarked on 100,000 bookings.

## Demo Login Credentials

| Role | Username | Password | Access |
|------|----------|----------|--------|
| **Admin** | `admin` | `CineBook@Admin2026` | `/admin/` & `/dashboard/` |
| **Demo Viewer** | `demo` | `CineBook@Demo2026` | Booking, PDF Download, Verified Reviews |

## Quick Local Setup

```bash
# 1. Create and activate virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy environment template
cp .env.example .env

# 4. Run migrations & seed demo data
python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo_data

# 5. Start the Django server
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`.

### Optional: Run Celery Worker & Beat (with Redis)
```bash
# Set CELERY_TASK_ALWAYS_EAGER=False in .env first
celery -A cinebook worker --loglevel=info
celery -A cinebook beat --loglevel=info
```

### Run the 100,000-Booking Benchmark (Task 6)
```bash
python manage.py benchmark_100k --count 100000
```

## Deployment
- **Render (recommended for full Django + SQLite/Postgres + Gunicorn):** Push this repo to GitHub → New Web Service on Render → Connect repo → Render detects `render.yaml` & `build.sh` automatically.
- **Vercel:** Includes `vercel.json` and `app = application` alias in `cinebook/wsgi.py`. Note: For persistent databases on Vercel, set `DATABASE_URL` to a hosted PostgreSQL database (e.g., Neon or Supabase).
