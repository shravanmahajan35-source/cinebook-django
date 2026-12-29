"""Views for Task 1 (Discovery, Filters, Pagination, Recommendations) and Task 3 (Details, Trailer, Verified Reviews)."""
from datetime import datetime, time
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from bookings.models import Booking
from .forms import ReviewForm, ReviewReportForm
from .models import (
    City,
    Genre,
    Language,
    Movie,
    RecentlyViewed,
    Review,
    ReviewReport,
    Show,
    Theater,
)


SHOW_TIME_RANGES = {
    "morning": (time(5, 0), time(11, 59)),
    "afternoon": (time(12, 0), time(15, 59)),
    "evening": (time(16, 0), time(19, 59)),
    "night": (time(20, 0), time(23, 59)),
}


def get_personalized_recommendations(user, exclude_ids=None, limit=6):
    """Recommend movies based on user booking history and recently viewed movies."""
    if not user.is_authenticated:
        return Movie.objects.filter(is_active=True).order_by("-popularity_score", "-average_rating")[:limit]

    booked_movie_ids = list(
        Booking.objects.filter(user=user, status="confirmed")
        .values_list("show__movie_id", flat=True)
        .distinct()
    )
    viewed_movie_ids = list(
        RecentlyViewed.objects.filter(user=user)
        .order_by("-viewed_at")
        .values_list("movie_id", flat=True)[:10]
    )

    seed_ids = set(booked_movie_ids) | set(viewed_movie_ids)
    exclude_set = set(booked_movie_ids)
    if exclude_ids:
        exclude_set.update(exclude_ids)

    if not seed_ids:
        return Movie.objects.filter(is_active=True).order_by("-popularity_score", "-average_rating")[:limit]

    preferred_genres = (
        Genre.objects.filter(movies__id__in=seed_ids).values_list("id", flat=True).distinct()
    )
    preferred_languages = (
        Language.objects.filter(movies__id__in=seed_ids).values_list("id", flat=True).distinct()
    )

    recs = (
        Movie.objects.filter(is_active=True)
        .exclude(id__in=exclude_set)
        .filter(Q(genres__id__in=preferred_genres) | Q(languages__id__in=preferred_languages))
        .annotate(
            match_score=Count("genres", filter=Q(genres__id__in=preferred_genres), distinct=True)
            + Count("languages", filter=Q(languages__id__in=preferred_languages), distinct=True)
        )
        .prefetch_related("genres", "languages")
        .order_by("-match_score", "-average_rating", "-popularity_score")
        .distinct()[:limit]
    )

    recs_list = list(recs)
    if len(recs_list) < limit:
        existing_ids = {m.id for m in recs_list} | exclude_set
        fallback = (
            Movie.objects.filter(is_active=True)
            .exclude(id__in=existing_ids)
            .prefetch_related("genres", "languages")
            .order_by("-popularity_score", "-average_rating")[: limit - len(recs_list)]
        )
        recs_list.extend(list(fallback))
    return recs_list


def movie_list(request):
    """Task 1: Movie Discovery with Search, Multi-Facet Filters, Sorting, Live Count & Pagination."""
    qs = Movie.objects.filter(is_active=True).prefetch_related("genres", "languages")

    # Read filter params
    q = request.GET.get("q", "").strip()
    genre_slug = request.GET.get("genre", "").strip()
    lang_code = request.GET.get("language", "").strip()
    city_id = request.GET.get("city", "").strip()
    theater_id = request.GET.get("theater", "").strip()
    release_date = request.GET.get("release_date", "").strip()
    min_rating = request.GET.get("rating", "").strip()
    show_timing = request.GET.get("timing", "").strip()
    sort_by = request.GET.get("sort", "popularity").strip()

    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(cast__name__icontains=q))
    if genre_slug:
        qs = qs.filter(genres__slug=genre_slug)
    if lang_code:
        qs = qs.filter(languages__code=lang_code)
    if city_id.isdigit():
        qs = qs.filter(shows__screen__theater__city_id=int(city_id), shows__is_active=True)
    if theater_id.isdigit():
        qs = qs.filter(shows__screen__theater_id=int(theater_id), shows__is_active=True)
    if release_date:
        try:
            parsed_date = datetime.strptime(release_date, "%Y-%m-%d").date()
            qs = qs.filter(release_date__gte=parsed_date)
        except ValueError:
            pass
    if min_rating:
        try:
            qs = qs.filter(average_rating__gte=float(min_rating))
        except ValueError:
            pass
    if show_timing in SHOW_TIME_RANGES:
        t_start, t_end = SHOW_TIME_RANGES[show_timing]
        qs = qs.filter(shows__start_time__range=(t_start, t_end), shows__is_active=True)

    # Annotate minimum ticket price efficiently for price sorting & display
    qs = qs.annotate(min_price=Min("shows__ticket_price", filter=Q(shows__is_active=True))).distinct()

    sort_map = {
        "popularity": ("-popularity_score", "-average_rating"),
        "newest": ("-release_date", "-popularity_score"),
        "rating": ("-average_rating", "-review_count"),
        "price_low": (F("min_price").asc(nulls_last=True), "-popularity_score"),
        "price_high": (F("min_price").desc(nulls_last=True), "-popularity_score"),
    }
    qs = qs.order_by(*sort_map.get(sort_by, sort_map["popularity"]))

    matching_count = qs.count()
    paginator = Paginator(qs, 8)
    page_obj = paginator.get_page(request.GET.get("page"))

    featured_movies = (
        Movie.objects.filter(is_active=True, is_featured=True)
        .prefetch_related("genres", "languages")
        .order_by("-popularity_score")[:4]
    )
    recommended_movies = get_personalized_recommendations(request.user, limit=4)

    theaters_qs = Theater.objects.filter(is_active=True).select_related("city")
    if city_id.isdigit():
        theaters_qs = theaters_qs.filter(city_id=int(city_id))

    context = {
        "page_obj": page_obj,
        "matching_count": matching_count,
        "featured_movies": featured_movies,
        "recommended_movies": recommended_movies,
        "genres": Genre.objects.all(),
        "languages": Language.objects.all(),
        "cities": City.objects.all(),
        "theaters": theaters_qs,
        "filters": {
            "q": q,
            "genre": genre_slug,
            "language": lang_code,
            "city": city_id,
            "theater": theater_id,
            "release_date": release_date,
            "rating": min_rating,
            "timing": show_timing,
            "sort": sort_by,
        },
        "has_active_filters": any([q, genre_slug, lang_code, city_id, theater_id, release_date, min_rating, show_timing]),
    }
    return render(request, "movies/movie_list.html", context)


def user_can_review_movie(user, movie) -> bool:
    """Task 3: Only registered users who have booked AND watched (show time passed) may review."""
    if not user.is_authenticated:
        return False
    now = timezone.localtime(timezone.now())
    return Booking.objects.filter(
        user=user,
        show__movie=movie,
        status="confirmed",
    ).filter(
        Q(show__show_date__lt=now.date())
        | Q(show__show_date=now.date(), show__start_time__lte=now.time())
    ).exists()


def movie_detail(request, slug):
    """Task 3: Full movie details with secure trailer, multi-posters, shows, verified reviews & similar movies."""
    movie = get_object_or_404(
        Movie.objects.prefetch_related("genres", "languages", "cast", "posters"),
        slug=slug,
        is_active=True,
    )

    if request.user.is_authenticated:
        RecentlyViewed.objects.update_or_create(
            user=request.user,
            movie=movie,
            defaults={"viewed_at": timezone.now()},
        )

    today = timezone.localdate()
    selected_city = request.GET.get("city", "").strip()
    shows_qs = (
        Show.objects.filter(movie=movie, is_active=True, show_date__gte=today)
        .select_related("screen", "screen__theater", "screen__theater__city", "language")
        .order_by("show_date", "start_time")
    )
    if selected_city.isdigit():
        shows_qs = shows_qs.filter(screen__theater__city_id=int(selected_city))

    # Group shows by (date, theater) for BookMyShow-style schedule layout
    grouped_shows = {}
    for show in shows_qs:
        key = (show.show_date, show.screen.theater)
        grouped_shows.setdefault(key, []).append(show)
    schedule_groups = [
        {"date": d, "theater": t, "shows": s_list} for (d, t), s_list in grouped_shows.items()
    ]

    # Reviews & eligibility
    reviews = movie.reviews.filter(is_hidden=False).select_related("user")
    can_review = user_can_review_movie(request.user, movie)
    user_review = None
    if request.user.is_authenticated:
        user_review = Review.objects.filter(movie=movie, user=request.user).first()

    review_form = ReviewForm(instance=user_review) if can_review else None
    report_form = ReviewReportForm()

    # Recommendations: similar (genre + language), trending, recently released
    genre_ids = list(movie.genres.values_list("id", flat=True))
    lang_ids = list(movie.languages.values_list("id", flat=True))

    similar_movies = (
        Movie.objects.filter(is_active=True)
        .exclude(id=movie.id)
        .filter(Q(genres__id__in=genre_ids) | Q(languages__id__in=lang_ids))
        .annotate(
            overlap=Count("genres", filter=Q(genres__id__in=genre_ids), distinct=True)
            + Count("languages", filter=Q(languages__id__in=lang_ids), distinct=True)
        )
        .order_by("-overlap", "-average_rating")
        .distinct()[:4]
    )
    trending_movies = (
        Movie.objects.filter(is_active=True)
        .exclude(id=movie.id)
        .order_by("-popularity_score", "-average_rating")[:4]
    )
    recent_movies = (
        Movie.objects.filter(is_active=True)
        .exclude(id=movie.id)
        .order_by("-release_date")[:4]
    )

    context = {
        "movie": movie,
        "schedule_groups": schedule_groups,
        "cities": City.objects.all(),
        "selected_city": selected_city,
        "reviews": reviews,
        "can_review": can_review,
        "user_review": user_review,
        "review_form": review_form,
        "report_form": report_form,
        "similar_movies": similar_movies,
        "trending_movies": trending_movies,
        "recent_movies": recent_movies,
    }
    return render(request, "movies/movie_detail.html", context)


@login_required
def submit_review(request, slug):
    movie = get_object_or_404(Movie, slug=slug, is_active=True)
    if request.method != "POST":
        return redirect("movies:movie_detail", slug=slug)

    if not user_can_review_movie(request.user, movie):
        messages.error(
            request,
            "Only verified viewers who have booked and watched this movie can submit a review.",
        )
        return redirect("movies:movie_detail", slug=slug)

    existing = Review.objects.filter(movie=movie, user=request.user).first()
    form = ReviewForm(request.POST, instance=existing)
    if form.is_valid():
        review = form.save(commit=False)
        review.movie = movie
        review.user = request.user
        review.is_verified_viewer = True
        review.save()
        action = "updated" if existing else "submitted"
        messages.success(request, f"Your verified review has been {action}.")
    else:
        messages.error(request, "Please correct the errors in your review.")
    return redirect("movies:movie_detail", slug=slug)


@login_required
def report_review(request, review_id):
    review = get_object_or_404(Review, id=review_id)
    if request.method == "POST":
        if review.user == request.user:
            messages.warning(request, "You cannot report your own review.")
        else:
            form = ReviewReportForm(request.POST)
            if form.is_valid():
                _, created = ReviewReport.objects.get_or_create(
                    review=review,
                    reported_by=request.user,
                    defaults={
                        "reason": form.cleaned_data["reason"],
                        "details": form.cleaned_data.get("details", ""),
                    },
                )
                if created:
                    messages.info(request, "Thank you — this review has been reported for moderation.")
                else:
                    messages.info(request, "You have already reported this review.")
    return redirect("movies:movie_detail", slug=review.movie.slug)
