from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import redirect, render

from bookings.models import Booking, PaymentTransaction
from .forms import RegisterForm


def register_view(request):
    if request.user.is_authenticated:
        return redirect("movies:movie_list")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome to CineBook, {user.first_name or user.username}!")
            return redirect("movies:movie_list")
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("movies:movie_list")
    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Signed in as {user.username}.")
            next_url = request.GET.get("next")
            if next_url and "/reserve/" in next_url:
                next_url = next_url.replace("/reserve/", "/seats/")
            return redirect(next_url or "movies:movie_list")
    else:
        form = AuthenticationForm()
    for field in form.fields.values():
        field.widget.attrs["class"] = "form-control"
    return render(request, "accounts/login.html", {"form": form})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("movies:movie_list")


@login_required
def profile_view(request):
    """Profile showing user details, booking history, and complete payment transaction history."""
    bookings = (
        Booking.objects.filter(user=request.user)
        .select_related("show", "show__movie", "show__screen__theater", "show__screen__theater__city")
        .order_by("-created_at")[:20]
    )
    payments = (
        PaymentTransaction.objects.filter(user=request.user)
        .select_related("booking", "booking__show__movie")
        .order_by("-created_at")[:30]
    )
    return render(request, "accounts/profile.html", {"bookings": bookings, "payments": payments})
