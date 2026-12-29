from django.urls import path
from . import views

app_name = "movies"

urlpatterns = [
    path("", views.movie_list, name="movie_list"),
    path("movie/<slug:slug>/", views.movie_detail, name="movie_detail"),
    path("movie/<slug:slug>/review/", views.submit_review, name="submit_review"),
    path("review/<int:review_id>/report/", views.report_review, name="report_review"),
]
