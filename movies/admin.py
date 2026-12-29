from django.contrib import admin
from .models import (
    CastMember,
    City,
    Genre,
    Language,
    Movie,
    MoviePoster,
    RecentlyViewed,
    Review,
    ReviewReport,
    Screen,
    Show,
    Theater,
)


class MoviePosterInline(admin.TabularInline):
    model = MoviePoster
    extra = 1
    fields = ("image", "image_url", "caption", "is_primary", "order")


class ShowInline(admin.TabularInline):
    model = Show
    extra = 1
    fields = ("screen", "language", "show_date", "start_time", "ticket_price", "is_active")


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "release_date",
        "certification",
        "duration_display",
        "average_rating",
        "review_count",
        "popularity_score",
        "is_featured",
        "is_active",
    )
    list_filter = ("certification", "genres", "languages", "is_featured", "is_active", "release_date")
    search_fields = ("title", "description", "cast__name")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("genres", "languages", "cast")
    inlines = [MoviePosterInline, ShowInline]
    list_editable = ("is_featured", "is_active", "popularity_score")


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ("name", "code")


@admin.register(CastMember)
class CastMemberAdmin(admin.ModelAdmin):
    list_display = ("name", "role")
    list_filter = ("role",)
    search_fields = ("name",)


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "state")
    search_fields = ("name", "state")


class ScreenInline(admin.TabularInline):
    model = Screen
    extra = 1


@admin.register(Theater)
class TheaterAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "is_active")
    list_filter = ("city", "is_active")
    search_fields = ("name", "address")
    inlines = [ScreenInline]


@admin.register(Screen)
class ScreenAdmin(admin.ModelAdmin):
    list_display = ("name", "theater", "screen_format", "rows", "seats_per_row", "total_capacity")
    list_filter = ("screen_format", "theater__city")


@admin.register(Show)
class ShowAdmin(admin.ModelAdmin):
    list_display = ("movie", "screen", "language", "show_date", "start_time", "ticket_price", "is_active")
    list_filter = ("show_date", "language", "screen__theater__city", "is_active")
    search_fields = ("movie__title", "screen__theater__name")
    date_hierarchy = "show_date"


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("movie", "user", "rating", "is_verified_viewer", "is_hidden", "created_at")
    list_filter = ("rating", "is_verified_viewer", "is_hidden", "created_at")
    search_fields = ("movie__title", "user__username", "comment")
    actions = ["hide_reviews", "restore_reviews"]

    @admin.action(description="Hide selected reviews")
    def hide_reviews(self, request, queryset):
        for review in queryset:
            review.is_hidden = True
            review.save(update_fields=["is_hidden"])
            review.movie.recalculate_rating()

    @admin.action(description="Restore selected reviews")
    def restore_reviews(self, request, queryset):
        for review in queryset:
            review.is_hidden = False
            review.save(update_fields=["is_hidden"])
            review.movie.recalculate_rating()


@admin.register(ReviewReport)
class ReviewReportAdmin(admin.ModelAdmin):
    list_display = ("review", "reported_by", "reason", "resolved", "created_at")
    list_filter = ("reason", "resolved")
    list_editable = ("resolved",)


@admin.register(RecentlyViewed)
class RecentlyViewedAdmin(admin.ModelAdmin):
    list_display = ("user", "movie", "viewed_at")
