"""Models for Task 1 (Discovery & Filtering) and Task 3 (Movie Management, Trailers & Reviews)."""
import re
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.utils.text import slugify


def extract_youtube_id(url_or_id: str) -> str:
    """Safely extract an 11-character YouTube video ID for secure iframe embedding."""
    if not url_or_id:
        return ""
    value = url_or_id.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value
    patterns = [
        r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([A-Za-z0-9_-]{11})",
        r"youtube\.com/shorts/([A-Za-z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, value)
        if match:
            return match.group(1)
    return ""


class Genre(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Language(models.Model):
    name = models.CharField(max_length=50, unique=True)
    code = models.CharField(max_length=10, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class CastMember(models.Model):
    ROLE_CHOICES = [
        ("actor", "Actor"),
        ("actress", "Actress"),
        ("director", "Director"),
        ("producer", "Producer"),
        ("music", "Music Director"),
    ]
    name = models.CharField(max_length=120, db_index=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="actor")
    photo_url = models.URLField(blank=True)
    bio = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_role_display()})"


class City(models.Model):
    name = models.CharField(max_length=80, unique=True, db_index=True)
    state = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Cities"

    def __str__(self):
        return self.name


class Theater(models.Model):
    name = models.CharField(max_length=150, db_index=True)
    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name="theaters")
    address = models.CharField(max_length=255)
    amenities = models.CharField(
        max_length=200,
        blank=True,
        help_text="Comma-separated amenities, e.g. Dolby Atmos, IMAX, M-Ticket, Food Court",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["city__name", "name"]
        indexes = [
            models.Index(fields=["city", "is_active"], name="idx_theater_city_active"),
        ]

    def __str__(self):
        return f"{self.name} — {self.city.name}"


class Screen(models.Model):
    FORMAT_CHOICES = [
        ("2D", "2D"),
        ("3D", "3D"),
        ("IMAX", "IMAX"),
        ("4DX", "4DX"),
    ]
    theater = models.ForeignKey(Theater, on_delete=models.CASCADE, related_name="screens")
    name = models.CharField(max_length=50)
    screen_format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default="2D")
    rows = models.PositiveSmallIntegerField(default=6)
    seats_per_row = models.PositiveSmallIntegerField(default=10)

    class Meta:
        unique_together = ("theater", "name")
        ordering = ["theater__name", "name"]

    @property
    def total_capacity(self):
        return self.rows * self.seats_per_row

    def __str__(self):
        return f"{self.theater.name} | {self.name} ({self.screen_format})"


class Movie(models.Model):
    CERTIFICATION_CHOICES = [
        ("U", "U (Universal)"),
        ("UA", "U/A (Parental Guidance)"),
        ("A", "A (Adults Only)"),
        ("S", "S (Restricted)"),
    ]

    title = models.CharField(max_length=200, db_index=True)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField()
    duration_minutes = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    release_date = models.DateField(db_index=True)
    certification = models.CharField(max_length=4, choices=CERTIFICATION_CHOICES, default="UA")
    poster_url = models.URLField(blank=True, help_text="Primary poster URL (fallback if no uploaded image)")
    trailer_youtube_url = models.CharField(
        max_length=255,
        blank=True,
        help_text="YouTube watch URL, short URL, or 11-character video ID",
    )
    genres = models.ManyToManyField(Genre, related_name="movies")
    languages = models.ManyToManyField(Language, related_name="movies")
    cast = models.ManyToManyField(CastMember, related_name="movies", blank=True)
    average_rating = models.DecimalField(
        max_digits=3, decimal_places=2, default=0.00, db_index=True
    )
    review_count = models.PositiveIntegerField(default=0)
    popularity_score = models.PositiveIntegerField(default=0, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-popularity_score", "-release_date"]
        indexes = [
            models.Index(fields=["is_active", "-release_date"], name="idx_movie_active_release"),
            models.Index(fields=["is_active", "-average_rating"], name="idx_movie_active_rating"),
            models.Index(fields=["is_active", "-popularity_score"], name="idx_movie_active_pop"),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:200]
            candidate = base
            counter = 1
            while Movie.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def youtube_embed_url(self):
        vid = extract_youtube_id(self.trailer_youtube_url)
        if not vid:
            return ""
        return f"https://www.youtube-nocookie.com/embed/{vid}?rel=0&modestbranding=1"

    @property
    def duration_display(self):
        hours, mins = divmod(self.duration_minutes, 60)
        return f"{hours}h {mins}m" if hours else f"{mins}m"

    def recalculate_rating(self):
        agg = self.reviews.filter(is_hidden=False).aggregate(avg=Avg("rating"))
        self.average_rating = round(float(agg["avg"] or 0.0), 2)
        self.review_count = self.reviews.filter(is_hidden=False).count()
        self.save(update_fields=["average_rating", "review_count"])

    def __str__(self):
        return f"{self.title} ({self.release_date.year})"


class MoviePoster(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="posters")
    image = models.ImageField(upload_to="posters/", blank=True, null=True)
    image_url = models.URLField(blank=True, help_text="External poster image URL")
    caption = models.CharField(max_length=120, blank=True)
    is_primary = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-is_primary", "order", "id"]

    @property
    def display_url(self):
        if self.image:
            return self.image.url
        return self.image_url or self.movie.poster_url

    def __str__(self):
        return f"{self.movie.title} Poster #{self.id}"


class Show(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="shows")
    screen = models.ForeignKey(Screen, on_delete=models.CASCADE, related_name="shows")
    language = models.ForeignKey(Language, on_delete=models.PROTECT, related_name="shows")
    show_date = models.DateField(db_index=True)
    start_time = models.TimeField(db_index=True)
    ticket_price = models.DecimalField(max_digits=8, decimal_places=2, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["show_date", "start_time"]
        indexes = [
            models.Index(fields=["movie", "show_date", "is_active"], name="idx_show_movie_date"),
            models.Index(fields=["show_date", "start_time", "is_active"], name="idx_show_date_time"),
            models.Index(fields=["ticket_price"], name="idx_show_price"),
        ]

    @property
    def slot_bucket(self):
        hour = self.start_time.hour
        if hour < 12:
            return "morning"
        if hour < 16:
            return "afternoon"
        if hour < 20:
            return "evening"
        return "night"

    def __str__(self):
        return f"{self.movie.title} @ {self.screen.theater.name} ({self.show_date} {self.start_time.strftime('%H:%M')})"


class Review(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=120, blank=True)
    comment = models.TextField()
    is_verified_viewer = models.BooleanField(default=True)
    is_hidden = models.BooleanField(default=False, help_text="Hidden by admin after moderation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("movie", "user")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["movie", "is_hidden", "-created_at"], name="idx_review_movie_vis"),
        ]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.movie.recalculate_rating()

    def delete(self, *args, **kwargs):
        movie = self.movie
        super().delete(*args, **kwargs)
        movie.recalculate_rating()

    def __str__(self):
        return f"{self.user.username} — {self.movie.title} ({self.rating}/5)"


class ReviewReport(models.Model):
    REASON_CHOICES = [
        ("spam", "Spam or advertising"),
        ("spoiler", "Unmarked spoilers"),
        ("abuse", "Abusive or inappropriate language"),
        ("fake", "Misleading or fake review"),
        ("other", "Other"),
    ]
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="reports")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reason = models.CharField(max_length=20, choices=REASON_CHOICES)
    details = models.TextField(blank=True)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("review", "reported_by")
        ordering = ["-created_at"]

    def __str__(self):
        return f"Report on Review #{self.review_id} ({self.get_reason_display()})"


class RecentlyViewed(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recently_viewed")
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="recent_views")
    viewed_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        unique_together = ("user", "movie")
        ordering = ["-viewed_at"]

    def __str__(self):
        return f"{self.user.username} viewed {self.movie.title}"
