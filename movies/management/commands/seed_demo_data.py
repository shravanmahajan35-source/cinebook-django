"""Seeds realistic BookMyShow-style demo data for CineBook so the app works immediately."""
import random
import uuid
from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings.models import Booking, PaymentTransaction, Seat, SeatReservation
from movies.models import (
    CastMember,
    City,
    Genre,
    Language,
    Movie,
    MoviePoster,
    Review,
    Screen,
    Show,
    Theater,
)


class Command(BaseCommand):
    help = "Seed CineBook with admin account, demo user, cities, theaters, seats, 12 movies, shows & bookings."

    def handle(self, *args, **options):
        # 1. Admin & Demo User accounts
        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@cinebook.app",
                "first_name": "CineBook",
                "last_name": "Admin",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin_user.set_password("CineBook@Admin2026")
            admin_user.save()

        demo_user, created = User.objects.get_or_create(
            username="demo",
            defaults={
                "email": "demo@cinebook.app",
                "first_name": "Aarav",
                "last_name": "Sharma",
            },
        )
        if created:
            demo_user.set_password("CineBook@Demo2026")
            demo_user.save()

        # 2. Genres & Languages
        genre_names = ["Action", "Sci-Fi", "Drama", "Thriller", "Comedy", "Romance", "Animation", "Horror"]
        genres = {n: Genre.objects.get_or_create(name=n)[0] for n in genre_names}

        lang_defs = [
            ("Hindi", "hi"),
            ("English", "en"),
            ("Marathi", "mr"),
            ("Tamil", "ta"),
            ("Telugu", "te"),
        ]
        languages = {code: Language.objects.get_or_create(code=code, defaults={"name": name})[0] for name, code in lang_defs}

        # 3. Cast Members
        cast_defs = [
            ("Rohan Deshmukh", "actor"),
            ("Meera Nair", "actress"),
            ("Vikram Malhotra", "director"),
            ("Kabir Verma", "actor"),
            ("Ananya Kulkarni", "actress"),
            ("Siddharth Rao", "music"),
            ("Elena Carter", "actress"),
            ("Daniel Brooks", "actor"),
        ]
        cast_objs = [CastMember.objects.get_or_create(name=n, defaults={"role": r})[0] for n, r in cast_defs]

        # 4. Cities, Theaters, Screens & Seats
        city_defs = [
            ("Mumbai", "Maharashtra"),
            ("Pune", "Maharashtra"),
            ("Bengaluru", "Karnataka"),
            ("Delhi", "Delhi"),
        ]
        cities = {n: City.objects.get_or_create(name=n, defaults={"state": s})[0] for n, s in city_defs}

        theater_defs = [
            ("PVR Icon: Phoenix Palladium", "Mumbai", "Lower Parel, Mumbai", "IMAX, Dolby Atmos, M-Ticket"),
            ("INOX: Megaplex Malad", "Mumbai", "Inorbit Mall, Malad West", "4DX, Food Court, Recliner"),
            ("Cinepolis: Seasons Mall", "Pune", "Magarpatta City, Pune", "Dolby Atmos, M-Ticket"),
            ("PVR: Orion Mall", "Bengaluru", "Rajajinagar, Bengaluru", "IMAX, 3D, Recliner"),
            ("PVR Director's Cut", "Delhi", "Ambience Mall, Vasant Kunj", "Luxury Recliner, Dolby Atmos"),
        ]
        screens = []
        for t_name, c_name, addr, amen in theater_defs:
            theater, _ = Theater.objects.get_or_create(
                name=t_name,
                city=cities[c_name],
                defaults={"address": addr, "amenities": amen},
            )
            for sc_name, fmt in [("Audi 1", "IMAX"), ("Audi 2", "2D"), ("Audi 3", "4DX"), ("Audi 4", "3D")]:
                screen, _ = Screen.objects.get_or_create(
                    theater=theater,
                    name=sc_name,
                    defaults={"screen_format": fmt, "rows": 6, "seats_per_row": 10},
                )
                screens.append(screen)
                if not screen.seats.exists():
                    seats_to_create = []
                    for r_idx, row_label in enumerate(["A", "B", "C", "D", "E", "F"]):
                        if r_idx < 2:
                            cat, mult = "standard", Decimal("1.00")
                        elif r_idx < 5:
                            cat, mult = "premium", Decimal("1.25")
                        else:
                            cat, mult = "recliner", Decimal("1.60")
                        for s_num in range(1, 11):
                            seats_to_create.append(
                                Seat(
                                    screen=screen,
                                    row_label=row_label,
                                    seat_number=s_num,
                                    category=cat,
                                    price_multiplier=mult,
                                )
                            )
                    Seat.objects.bulk_create(seats_to_create)

        # 5. Movies (12 diverse titles with safe sample trailers & posters)
        movie_defs = [
            {
                "title": "Orbital Horizon",
                "tagline": "Beyond the atmosphere lies the last hope.",
                "description": "A daring crew of Indian and international scientists launches on a deep-space mission to rescue a failing solar station before Earth loses global communications.",
                "duration": 148,
                "release_offset": -10,
                "cert": "UA",
                "genres": ["Sci-Fi", "Action"],
                "langs": ["en", "hi"],
                "trailer": "https://www.youtube.com/watch?v=zSWdZVtXT7E",
                "poster": "https://placehold.co/400x600/0f172a/e11d48?text=Orbital+Horizon",
                "pop": 980,
                "featured": True,
            },
            {
                "title": "Mumbai Midnight",
                "tagline": "Every street hides an alibi.",
                "description": "Over one monsoon night in South Mumbai, a veteran detective and a young journalist uncover a city-wide heist spanning three decades.",
                "duration": 136,
                "release_offset": -5,
                "cert": "UA",
                "genres": ["Thriller", "Drama"],
                "langs": ["hi", "mr"],
                "trailer": "https://www.youtube.com/watch?v=EXeTwQWrcwY",
                "poster": "https://placehold.co/400x600/1e1b4b/f43f5e?text=Mumbai+Midnight",
                "pop": 910,
                "featured": True,
            },
            {
                "title": "Sahyadri Echoes",
                "tagline": "Roots that never break.",
                "description": "A heartwarming Marathi family drama about two siblings returning to their ancestral village in the Western Ghats to save a century-old theater.",
                "duration": 129,
                "release_offset": -18,
                "cert": "U",
                "genres": ["Drama", "Comedy"],
                "langs": ["mr", "hi"],
                "trailer": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "poster": "https://placehold.co/400x600/064e3b/34d399?text=Sahyadri+Echoes",
                "pop": 820,
                "featured": True,
            },
            {
                "title": "Velocity Protocol",
                "tagline": "Trust no signal. Beat the clock.",
                "description": "When an autonomous transit network is hijacked, a cybersecurity architect races across Bengaluru and Mumbai to regain control.",
                "duration": 142,
                "release_offset": -2,
                "cert": "UA",
                "genres": ["Action", "Thriller"],
                "langs": ["en", "ta", "te"],
                "trailer": "https://www.youtube.com/watch?v=YoHD9XEInc0",
                "poster": "https://placehold.co/400x600/172554/38bdf8?text=Velocity+Protocol",
                "pop": 885,
                "featured": True,
            },
            {
                "title": "Monsoon Letters",
                "tagline": "Some stories find us in the rain.",
                "description": "A chance exchange of misdelivered postcards between Pune and Kochi sparks an unexpected romance across a single rainy season.",
                "duration": 124,
                "release_offset": -25,
                "cert": "U",
                "genres": ["Romance", "Drama"],
                "langs": ["hi", "ta"],
                "trailer": "https://www.youtube.com/watch?v=zSWdZVtXT7E",
                "poster": "https://placehold.co/400x600/4c1d95/f472b6?text=Monsoon+Letters",
                "pop": 740,
                "featured": False,
            },
            {
                "title": "Chai & Chaos",
                "tagline": "Four roommates. Zero plans.",
                "description": "An ensemble comedy following four friends who accidentally turn their tiny hostel rooftop into the city's hottest pop-up cafe.",
                "duration": 118,
                "release_offset": -14,
                "cert": "UA",
                "genres": ["Comedy"],
                "langs": ["hi", "mr"],
                "trailer": "https://www.youtube.com/watch?v=EXeTwQWrcwY",
                "poster": "https://placehold.co/400x600/78350f/fbbf24?text=Chai+%26+Chaos",
                "pop": 690,
                "featured": False,
            },
            {
                "title": "Deccan Legends",
                "tagline": "Forged in stone and fire.",
                "description": "An epic historical action saga depicting the untold courage of coastal navigators defending the Deccan trade routes.",
                "duration": 162,
                "release_offset": -30,
                "cert": "UA",
                "genres": ["Action", "Drama"],
                "langs": ["te", "ta", "hi"],
                "trailer": "https://www.youtube.com/watch?v=YoHD9XEInc0",
                "poster": "https://placehold.co/400x600/7f1d1d/fb923c?text=Deccan+Legends",
                "pop": 860,
                "featured": False,
            },
            {
                "title": "Pixel Rangers",
                "tagline": "Save the arcade, save the world.",
                "description": "A vibrant animated adventure where two curious kids jump inside a retro console to restore lost colors to their town.",
                "duration": 102,
                "release_offset": -7,
                "cert": "U",
                "genres": ["Animation", "Comedy"],
                "langs": ["en", "hi"],
                "trailer": "https://www.youtube.com/watch?v=zSWdZVtXT7E",
                "poster": "https://placehold.co/400x600/0c4a6e/a78bfa?text=Pixel+Rangers",
                "pop": 610,
                "featured": False,
            },
            {
                "title": "The Silent Ward",
                "tagline": "Do not answer after 2 AM.",
                "description": "A chilling mystery thriller set inside a restored hillside sanatorium where archived voice tapes begin predicting the future.",
                "duration": 115,
                "release_offset": -12,
                "cert": "A",
                "genres": ["Horror", "Thriller"],
                "langs": ["en", "hi"],
                "trailer": "https://www.youtube.com/watch?v=EXeTwQWrcwY",
                "poster": "https://placehold.co/400x600/09090b/dc2626?text=The+Silent+Ward",
                "pop": 575,
                "featured": False,
            },
            {
                "title": "Codebreaker 99",
                "tagline": "Every equation leaves a trail.",
                "description": "A brilliant mathematician discovers a hidden cipher inside satellite weather broadcasts that changes global finance forever.",
                "duration": 134,
                "release_offset": -3,
                "cert": "UA",
                "genres": ["Thriller", "Sci-Fi"],
                "langs": ["en", "te"],
                "trailer": "https://www.youtube.com/watch?v=YoHD9XEInc0",
                "poster": "https://placehold.co/400x600/111827/2dd4bf?text=Codebreaker+99",
                "pop": 790,
                "featured": False,
            },
            {
                "title": "Kaveri Skies",
                "tagline": "One flight changes everything.",
                "description": "A young pilot defies tradition to open regional air routes connecting remote hill towns across southern India.",
                "duration": 140,
                "release_offset": -40,
                "cert": "U",
                "genres": ["Drama"],
                "langs": ["ta", "te", "en"],
                "trailer": "https://www.youtube.com/watch?v=zSWdZVtXT7E",
                "poster": "https://placehold.co/400x600/1e3a8a/93c5fd?text=Kaveri+Skies",
                "pop": 640,
                "featured": False,
            },
            {
                "title": "Neon Bazaar",
                "tagline": "High stakes in Old Delhi.",
                "description": "A slick caper comedy blending street food, fast chases, and an heirloom diamond gone missing before a grand wedding.",
                "duration": 127,
                "release_offset": -1,
                "cert": "UA",
                "genres": ["Comedy", "Action"],
                "langs": ["hi"],
                "trailer": "https://www.youtube.com/watch?v=EXeTwQWrcwY",
                "poster": "https://placehold.co/400x600/312e81/facc15?text=Neon+Bazaar",
                "pop": 830,
                "featured": False,
            },
        ]

        today = timezone.localdate()
        movies = []
        for idx, md in enumerate(movie_defs):
            movie, created = Movie.objects.get_or_create(
                title=md["title"],
                defaults={
                    "tagline": md["tagline"],
                    "description": md["description"],
                    "duration_minutes": md["duration"],
                    "release_date": today + timedelta(days=md["release_offset"]),
                    "certification": md["cert"],
                    "poster_url": md["poster"],
                    "trailer_youtube_url": md["trailer"],
                    "popularity_score": md["pop"],
                    "is_featured": md["featured"],
                },
            )
            movie.genres.set([genres[g] for g in md["genres"]])
            movie.languages.set([languages[l] for l in md["langs"]])
            movie.cast.set(random.sample(cast_objs, k=4))
            if created:
                MoviePoster.objects.create(
                    movie=movie, image_url=md["poster"], caption="Official Poster", is_primary=True, order=0
                )
                MoviePoster.objects.create(
                    movie=movie,
                    image_url=f"https://placehold.co/800x450/0f172a/ffffff?text={md['title'].replace(' ', '+')}+Still",
                    caption="Behind the Scenes",
                    is_primary=False,
                    order=1,
                )
            movies.append(movie)

        # 6. Shows (past 2 days for verified reviews + today & next 3 days for booking)
        times = [time(10, 30), time(14, 15), time(18, 0), time(21, 30)]
        prices = [Decimal("180.00"), Decimal("240.00"), Decimal("320.00"), Decimal("390.00")]

        if not Show.objects.exists():
            for movie in movies:
                first_lang = movie.languages.first()
                for day_offset in [-2, 0, 1, 2]:
                    show_date = today + timedelta(days=day_offset)
                    for screen in random.sample(screens, k=2):
                        t_idx = random.randint(0, len(times) - 1)
                        Show.objects.get_or_create(
                            movie=movie,
                            screen=screen,
                            language=first_lang,
                            show_date=show_date,
                            start_time=times[t_idx],
                            defaults={"ticket_price": prices[t_idx]},
                        )

        # 7. Sample confirmed bookings (including a past show for demo user so verified review works!)
        if not Booking.objects.exists():
            past_shows = list(Show.objects.filter(show_date__lt=today)[:4])
            for show in past_shows:
                picked = list(Seat.objects.filter(screen=show.screen)[:2])
                subtotal = show.ticket_price * len(picked)
                fee = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
                b = Booking.objects.create(
                    user=demo_user,
                    show=show,
                    seat_count=len(picked),
                    seat_labels_snapshot=", ".join(s.label for s in picked),
                    total_amount=subtotal,
                    convenience_fee=fee,
                    status="confirmed",
                    email_sent=True,
                    email_sent_at=timezone.now(),
                )
                b.seats.set(picked)
                for s in picked:
                    SeatReservation.objects.create(
                        show=show,
                        seat=s,
                        user=demo_user,
                        booking=b,
                        status="booked",
                        expires_at=timezone.now() + timedelta(days=365),
                    )
                PaymentTransaction.objects.create(
                    booking=b,
                    user=demo_user,
                    gateway="demo",
                    gateway_order_id=f"order_seed_{uuid.uuid4().hex[:10]}",
                    gateway_payment_id=f"pay_seed_{uuid.uuid4().hex[:10]}",
                    idempotency_key=f"idem_seed_{uuid.uuid4().hex[:10]}",
                    amount=subtotal + fee,
                    status="success",
                    webhook_verified=True,
                )
                Review.objects.get_or_create(
                    movie=show.movie,
                    user=demo_user,
                    defaults={
                        "rating": random.choice([4, 5]),
                        "title": "Worth watching on the big screen!",
                        "comment": "Crisp sound, engaging pacing, and seamless booking through CineBook.",
                        "is_verified_viewer": True,
                    },
                )

        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully!"))
        self.stdout.write("  Admin Login -> username: admin | password: CineBook@Admin2026")
        self.stdout.write("  Demo User   -> username: demo  | password: CineBook@Demo2026")
