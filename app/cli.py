from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import random

import click
from flask import current_app

from app.extensions import db
from app.models import (
    Attendance,
    Booking,
    ClassSession,
    DietPlan,
    EmailTemplate,
    GalleryImage,
    GymClass,
    Lead,
    MembershipPlan,
    Payment,
    Role,
    SiteSetting,
    Subscription,
    Testimonial,
    Trainer,
    User,
    WorkoutLog,
)


def _get_or_create_role(name: str, description: str) -> Role:
    role = Role.query.filter_by(name=name).first()
    if not role:
        role = Role(name=name, description=description)
        db.session.add(role)
        db.session.flush()
    return role


def _get_or_create_user(email: str, password: str, full_name: str, phone: str, role: Role, qr_token: str | None = None) -> User:
    user = User.query.filter_by(email=email.lower()).first()
    if not user:
        user = User(
            email=email.lower(),
            full_name=full_name,
            phone=phone,
            role_id=role.id,
        )
        if qr_token:
            user.qr_token = qr_token
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
    return user


def seed_database() -> None:
    """Idempotent seed function creating realistic FITCORE demo data."""
    rng = random.Random(42)
    today = date.today()

    # 1. Roles
    admin_role = _get_or_create_role("admin", "Full system & analytics access")
    staff_role = _get_or_create_role("staff", "Front-desk payments, check-in, and member support")
    trainer_role = _get_or_create_role("trainer", "Class management, workout & diet plan assignment")
    member_role = _get_or_create_role("member", "FITCORE gym member")

    # 2. Core Staff / Admin Accounts
    admin_user = _get_or_create_user(
        "admin@fitcore.local", "FitcoreAdmin@2026", "Vikram Rathore", "+919800000001", admin_role, "FC-ADMIN00000001"
    )
    staff_user = _get_or_create_user(
        "staff@fitcore.local", "FitcoreStaff@2026", "Priya Nair", "+919800000002", staff_role, "FC-STAFF00000002"
    )
    trainer_user = _get_or_create_user(
        "trainer@fitcore.local", "FitcoreTrainer@2026", "Arjun Khanna", "+919800000003", trainer_role, "FC-TRAIN00000003"
    )

    # 3. Membership Plans (4 plans)
    plans_data = [
        {
            "name": "Monthly",
            "slug": "monthly",
            "duration_days": 30,
            "price_inr": Decimal("2499.00"),
            "description": "Full access to weight floor, cardio zone, and locker rooms with zero long-term lock-in.",
            "features": [
                "Unlimited Weight Floor & Cardio Zone",
                "Locker & Shower Access",
                "2 Group Classes per Week",
                "QR Digital Member Pass",
            ],
            "is_popular": False,
            "sort_order": 1,
        },
        {
            "name": "Quarterly",
            "slug": "quarterly",
            "duration_days": 90,
            "price_inr": Decimal("6499.00"),
            "description": "Our most popular transformation pass with unlimited classes and monthly body composition tracking.",
            "features": [
                "Unlimited Weight Floor & Cardio Zone",
                "Unlimited HIIT, Yoga, Zumba & CrossFit",
                "Monthly InBody / Goal Assessment",
                "Waitlist Priority & Freeze Option",
            ],
            "is_popular": True,
            "sort_order": 2,
        },
        {
            "name": "Annual",
            "slug": "annual",
            "duration_days": 365,
            "price_inr": Decimal("19999.00"),
            "description": "Best value year-round commitment for dedicated lifters and athletes.",
            "features": [
                "Everything in Quarterly Plan",
                "2 Complimentary PT Sessions",
                "Custom Diet & Workout Blueprint",
                "Guest Pass (2 per Month)",
            ],
            "is_popular": False,
            "sort_order": 3,
        },
        {
            "name": "Personal Training",
            "slug": "personal-training",
            "duration_days": 30,
            "price_inr": Decimal("8999.00"),
            "description": "1-on-1 elite coaching, custom macro programming, and biomechanical form correction.",
            "features": [
                "12 Dedicated 1-on-1 Coaching Sessions",
                "Custom Nutrition & Supplement Plan",
                "Full Gym & Unlimited Class Access",
                "Weekly Progress & Strength Audits",
            ],
            "is_popular": False,
            "sort_order": 4,
        },
    ]

    plans: list[MembershipPlan] = []
    for pdata in plans_data:
        plan = MembershipPlan.query.filter_by(slug=pdata["slug"]).first()
        if not plan:
            plan = MembershipPlan(**pdata)
            db.session.add(plan)
            db.session.flush()
        plans.append(plan)

    # 4. Trainers (4 trainers)
    trainers_data = [
        {
            "user_id": trainer_user.id,
            "name": "Arjun Khanna",
            "bio": "Former national-level powerlifter specializing in strength periodization and CrossFit conditioning.",
            "photo_url": "https://images.unsplash.com/photo-1534438327276-14e5300c3a48?auto=format&fit=crop&w=800&q=80",
            "certifications": "CSCS, CrossFit Level 2, Precision Nutrition L1",
            "specialties": "CrossFit, Barbell Strength, Fat Loss",
            "availability": "Mon-Sat | 6:00 AM - 12:00 PM & 5:00 PM - 8:00 PM",
        },
        {
            "user_id": None,
            "name": "Meera Deshmukh",
            "bio": "Dynamic mobility and vinyasa specialist focused on injury resilience, core control, and recovery.",
            "photo_url": "https://images.unsplash.com/photo-1518611012118-696072aa579a?auto=format&fit=crop&w=800&q=80",
            "certifications": "RYT-500 Yoga Alliance, FRC Mobility Specialist",
            "specialties": "Power Yoga, Mobility, Breathwork",
            "availability": "Mon-Sun | 7:00 AM - 11:00 AM & 6:00 PM - 8:00 PM",
        },
        {
            "user_id": None,
            "name": "Rohan Kulkarni",
            "bio": "High-octane metabolic conditioning coach built to push cardiovascular thresholds and athletic speed.",
            "photo_url": "https://images.unsplash.com/photo-1583454110551-21f2fa2afe61?auto=format&fit=crop&w=800&q=80",
            "certifications": "ACE CPT, TRX Suspension, HIIT Performance Pro",
            "specialties": "HIIT, Athletic Conditioning, Plyometrics",
            "availability": "Tue-Sun | 6:00 AM - 10:00 AM & 5:30 PM - 9:30 PM",
        },
        {
            "user_id": None,
            "name": "Zoya Siddiqui",
            "bio": "High-energy dance fitness and endurance choreographer making fat-burn sessions electric.",
            "photo_url": "https://images.unsplash.com/photo-1571019614242-c5c5dee9f50b?auto=format&fit=crop&w=800&q=80",
            "certifications": "ZIN Licensed Instructor, NASM Group Fitness",
            "specialties": "Zumba, Cardio Dance, Core Sculpt",
            "availability": "Mon-Sat | 8:00 AM - 11:00 AM & 6:00 PM - 8:30 PM",
        },
    ]

    trainers: list[Trainer] = []
    for tdata in trainers_data:
        trainer = Trainer.query.filter_by(name=tdata["name"]).first()
        if not trainer:
            trainer = Trainer(**tdata)
            db.session.add(trainer)
            db.session.flush()
        trainers.append(trainer)

    # 5. Gym Classes & Weekly Timetable
    classes_data = [
        {
            "name": "Inferno HIIT",
            "category": "HIIT",
            "description": "45 minutes of all-out intervals, sled pushes, battle ropes, and metabolic finishers.",
            "duration_minutes": 45,
            "default_capacity": 16,
        },
        {
            "name": "Iron Flow Yoga",
            "category": "Yoga",
            "description": "Athletic vinyasa and deep joint mobility designed for lifters and runners.",
            "duration_minutes": 60,
            "default_capacity": 18,
        },
        {
            "name": "Pulse Zumba",
            "category": "Zumba",
            "description": "High-BPM rhythm cardio session burning 600+ kcal in a neon-lit studio.",
            "duration_minutes": 50,
            "default_capacity": 20,
        },
        {
            "name": "FITCORE WOD (CrossFit)",
            "category": "CrossFit",
            "description": "Olympic lifts, gymnastics skill work, and timed metabolic WODs.",
            "duration_minutes": 60,
            "default_capacity": 14,
        },
    ]

    gym_classes: dict[str, GymClass] = {}
    for cdata in classes_data:
        gc = GymClass.query.filter_by(name=cdata["name"]).first()
        if not gc:
            gc = GymClass(**cdata)
            db.session.add(gc)
            db.session.flush()
        gym_classes[cdata["category"]] = gc

    # Create weekly sessions for the upcoming 7 days starting today if none exist yet
    if ClassSession.query.count() == 0:
        schedule_template = [
            (0, "CrossFit", 0, 7, 0, "Rig Arena"),
            (0, "HIIT", 2, 18, 30, "Turf Zone"),
            (1, "Yoga", 1, 7, 30, "Mind Studio"),
            (1, "Zumba", 3, 19, 0, "Pulse Studio"),
            (2, "CrossFit", 0, 18, 0, "Rig Arena"),
            (2, "HIIT", 2, 7, 0, "Turf Zone"),
            (3, "Yoga", 1, 18, 30, "Mind Studio"),
            (3, "Zumba", 3, 19, 30, "Pulse Studio"),
            (4, "HIIT", 2, 7, 0, "Turf Zone"),
            (4, "CrossFit", 0, 19, 0, "Rig Arena"),
            (5, "CrossFit", 0, 8, 0, "Rig Arena"),
            (5, "Zumba", 3, 10, 0, "Pulse Studio"),
            (6, "Yoga", 1, 8, 30, "Mind Studio"),
        ]
        # Map each day_offset (0..6) to the matching weekday
        for offset in range(7):
            session_date = today + timedelta(days=offset)
            dow = session_date.weekday()
            for t_dow, cat, trainer_idx, hour, minute, room in schedule_template:
                if t_dow == dow:
                    gc = gym_classes[cat]
                    start_dt = datetime.combine(session_date, time(hour, minute), tzinfo=timezone.utc)
                    end_dt = start_dt + timedelta(minutes=gc.duration_minutes)
                    db.session.add(
                        ClassSession(
                            gym_class_id=gc.id,
                            trainer_id=trainers[trainer_idx].id,
                            day_of_week=dow,
                            start_time=start_dt,
                            end_time=end_dt,
                            capacity=gc.default_capacity,
                            room=room,
                        )
                    )
        db.session.flush()

    # 6. 30 Demo Members (mixed active, expiring-soon, expired, pending) + Payments
    first_names = [
        "Aarav", "Vivaan", "Aditya", "Kabir", "Ishaan", "Riya", "Ananya", "Sana", "Diya", "Karan",
        "Nikhil", "Siddharth", "Pooja", "Neha", "Tanya", "Dev", "Harsh", "Manish", "Sneha", "Kavya",
        "Rahul", "Shreya", "Varun", "Megha", "Nitin", "Simran", "Yash", "Aditi", "Gaurav", "Nandini",
    ]
    last_names = [
        "Sharma", "Verma", "Patel", "Reddy", "Menon", "Iyer", "Kapoor", "Joshi", "Malhotra", "Bhat",
    ]
    methods = ["Cash", "UPI at desk", "Card at desk"]

    members: list[User] = []
    for idx in range(1, 31):
        email = f"member{idx}@fitcore.local"
        full_name = f"{first_names[idx - 1]} {last_names[(idx - 1) % len(last_names)]}"
        phone = f"+9198100{10000 + idx}"
        qr_tok = f"FC-MEM{idx:010d}"
        user = _get_or_create_user(email, "FitcoreMember@2026", full_name, phone, member_role, qr_tok)
        members.append(user)

        if Subscription.query.filter_by(user_id=user.id).count() == 0:
            plan = plans[(idx - 1) % len(plans)]
            # Mix statuses so renewal reminders, active, expired, pending all exist
            if idx <= 16:
                # Active members, including exact 7, 3, 1, 0 days remaining for demo alerts
                if idx == 2:
                    end_dt = today + timedelta(days=7)
                elif idx == 3:
                    end_dt = today + timedelta(days=3)
                elif idx == 4:
                    end_dt = today + timedelta(days=1)
                elif idx == 5:
                    end_dt = today
                else:
                    end_dt = today + timedelta(days=rng.randint(12, 85))
                start_dt = end_dt - timedelta(days=plan.duration_days)
                status = "active"
            elif idx <= 25:
                # Expired members
                end_dt = today - timedelta(days=rng.randint(2, 45))
                start_dt = end_dt - timedelta(days=plan.duration_days)
                status = "expired"
            else:
                # Pending desk payment members
                start_dt = today
                end_dt = today + timedelta(days=plan.duration_days)
                status = "pending"

            sub = Subscription(
                user_id=user.id,
                plan_id=plan.id,
                status=status,
                start_date=start_dt,
                end_date=end_dt,
                renewal_requested=(idx in (3, 4, 17)),
            )
            db.session.add(sub)
            db.session.flush()

            # Sample payments across last 6 months for non-pending members
            if status in ("active", "expired"):
                months_ago = (idx - 1) % 6
                paid_dt = datetime.now(timezone.utc) - timedelta(days=months_ago * 28 + rng.randint(0, 10))
                receipt_no = f"FC-SEED-{paid_dt.strftime('%Y%m%d')}-{idx:04d}"
                if not Payment.query.filter_by(receipt_number=receipt_no).first():
                    db.session.add(
                        Payment(
                            user_id=user.id,
                            subscription_id=sub.id,
                            plan_id=plan.id,
                            recorded_by_id=staff_user.id if idx % 2 == 0 else admin_user.id,
                            amount_inr=plan.price_inr,
                            method=methods[idx % len(methods)],
                            receipt_number=receipt_no,
                            notes="Seeded front-desk payment",
                            paid_at=paid_dt,
                        )
                    )

    # Seed sample bookings, attendance, workout logs, and diet plan for member1
    demo_member = members[0]
    first_session = ClassSession.query.order_by(ClassSession.start_time.asc()).first()
    if first_session and Booking.query.count() == 0:
        db.session.add(Booking(user_id=demo_member.id, session_id=first_session.id, status="confirmed"))

    if Attendance.query.count() == 0:
        for i in range(1, 15):
            checkin_dt = datetime.now(timezone.utc) - timedelta(days=rng.randint(0, 14), hours=rng.randint(6, 20))
            db.session.add(
                Attendance(
                    user_id=members[i].id,
                    checked_in_at=checkin_dt,
                    method="qr" if i % 2 == 0 else "manual",
                    recorded_by_id=staff_user.id,
                )
            )

    if WorkoutLog.query.filter_by(user_id=demo_member.id).count() == 0:
        for w_idx, wt in enumerate([60, 65, 70, 72.5, 75], start=1):
            db.session.add(
                WorkoutLog(
                    user_id=demo_member.id,
                    logged_at=today - timedelta(days=(6 - w_idx) * 7),
                    exercise_name="Barbell Bench Press",
                    sets=4,
                    reps=8,
                    weight_kg=wt,
                    notes="Controlled eccentric",
                )
            )

    if DietPlan.query.filter_by(user_id=demo_member.id).count() == 0:
        db.session.add(
            DietPlan(
                user_id=demo_member.id,
                trainer_id=trainer_user.id,
                title="Lean Hypertrophy 2600 kcal",
                daily_calories=2600,
                protein_g=180,
                carbs_g=290,
                fats_g=75,
                meals_text=(
                    "Meal 1: 4 whole eggs + 60g oats + berries\n"
                    "Meal 2: 200g grilled chicken + 200g brown rice + greens\n"
                    "Pre-Workout: Banana + black coffee\n"
                    "Post-Workout: 1 scoop whey + creatine\n"
                    "Dinner: 200g paneer/fish + quinoa + sautéed veggies"
                ),
                workout_notes="4-day Upper/Lower split. Progressive overload on compound lifts.",
            )
        )

    # 7. Testimonials & Transformations
    if Testimonial.query.count() == 0:
        db.session.add_all(
            [
                Testimonial(
                    member_name="Siddharth Rao",
                    story_type="transformation",
                    quote="Dropped 14 kg in 16 weeks with Arjun's programming and zero crash dieting.",
                    rating=5,
                    before_image_url="https://images.unsplash.com/photo-1571019613454-1cb2f99b2d8b?auto=format&fit=crop&w=600&q=80",
                    after_image_url="https://images.unsplash.com/photo-1581009146145-b5ef050c2e1e?auto=format&fit=crop&w=600&q=80",
                    result_summary="-14 KG | 16 Weeks",
                    is_featured=True,
                    sort_order=1,
                ),
                Testimonial(
                    member_name="Ananya Nair",
                    story_type="transformation",
                    quote="Went from zero pull-ups to 8 strict reps and my posture completely changed.",
                    rating=5,
                    before_image_url="https://images.unsplash.com/photo-1518310383802-640c2de311b2?auto=format&fit=crop&w=600&q=80",
                    after_image_url="https://images.unsplash.com/photo-1548690312-e3b507d8c110?auto=format&fit=crop&w=600&q=80",
                    result_summary="+45% Strength | 12 Weeks",
                    is_featured=True,
                    sort_order=2,
                ),
                Testimonial(
                    member_name="Karthik Iyer",
                    story_type="review",
                    quote="Cleanest calibrated plates in the city. The 6 AM CrossFit crew keeps me locked in.",
                    rating=5,
                    is_featured=True,
                    sort_order=3,
                ),
                Testimonial(
                    member_name="Neha Kapoor",
                    story_type="review",
                    quote="Booking classes and tracking my lifts right in the member portal is super fast.",
                    rating=5,
                    is_featured=True,
                    sort_order=4,
                ),
            ]
        )

    # 8. Facility Gallery Images
    if GalleryImage.query.count() == 0:
        db.session.add_all(
            [
                GalleryImage(
                    title="Olympic Lifting Platforms",
                    category="weight_floor",
                    image_url="https://images.unsplash.com/photo-1534438327276-14e5300c3a48?auto=format&fit=crop&w=1000&q=80",
                    caption="Calibrated competition racks, Eleiko bars, and heavy dumbbell racks up to 60 kg.",
                    sort_order=1,
                ),
                GalleryImage(
                    title="Turf & Conditioning Lane",
                    category="weight_floor",
                    image_url="https://images.unsplash.com/photo-1517836357463-d25dfeac3438?auto=format&fit=crop&w=1000&q=80",
                    caption="30-meter sprint turf with competition sleds and kettlebell wall.",
                    sort_order=2,
                ),
                GalleryImage(
                    title="Assault Cardio & Row Zone",
                    category="cardio_zone",
                    image_url="https://images.unsplash.com/photo-1576678927484-cc907957088c?auto=format&fit=crop&w=1000&q=80",
                    caption="Concept2 rowers, curved treadmills, and assault air bikes.",
                    sort_order=3,
                ),
                GalleryImage(
                    title="Recovery Locker Suites",
                    category="locker_rooms",
                    image_url="https://images.unsplash.com/photo-1540497077202-7c8a3999166f?auto=format&fit=crop&w=1000&q=80",
                    caption="Digital lockers, rain showers, and post-session recovery space.",
                    sort_order=4,
                ),
            ]
        )

    # 9. Leads
    if Lead.query.count() == 0:
        db.session.add(
            Lead(
                name="Rishabh Mehta",
                phone="+919822334455",
                email="rishabh.lead@example.com",
                goal="Strength & Muscle Gain",
                message="Interested in the Quarterly plan and 7 AM batch.",
                source="trial",
                status="new",
            )
        )

    # 10. Site Settings
    default_settings = {
        "gym_hours": current_app.config.get("GYM_HOURS", "Mon-Sat: 5:00 AM - 11:00 PM | Sun: 6:00 AM - 9:00 PM"),
        "gym_address": current_app.config.get("GYM_ADDRESS", "42 Iron District, MG Road, Bengaluru, Karnataka 560001"),
        "gym_phone": current_app.config.get("GYM_PHONE", "+919876543210"),
        "gym_whatsapp": current_app.config.get("GYM_WHATSAPP", "919876543210"),
        "map_embed_url": "https://maps.google.com/maps?q=MG%20Road%20Bengaluru&t=&z=14&ie=UTF8&iwloc=&output=embed",
        "walkthrough_video_url": "https://www.youtube.com/embed/tUykoP30Gb0",
        "google_rating": "4.9",
        "google_review_count": "420+",
    }
    for k, v in default_settings.items():
        if not SiteSetting.query.filter_by(key=k).first():
            db.session.add(SiteSetting(key=k, value=v))

    # 11. Editable Renewal Email Templates
    templates_data = [
        {
            "template_key": "reminder_7d",
            "name": "7 Days Before Expiry",
            "subject": "FITCORE: 7 days left on your {{plan_name}} membership",
            "body_html": (
                "<p>Hey <strong>{{member_name}}</strong>,</p>"
                "<p>Your <strong>{{plan_name}}</strong> membership expires on <strong>{{end_date}}</strong> (in 7 days).</p>"
                "<p>Tap <em>Request Renewal</em> in your FITCORE portal or pay at the front desk to stay uninterrupted.</p>"
            ),
        },
        {
            "template_key": "reminder_3d",
            "name": "3 Days Before Expiry",
            "subject": "FITCORE: Only 3 days left before your membership expires",
            "body_html": (
                "<p>Hey <strong>{{member_name}}</strong>,</p>"
                "<p>Only <strong>3 days remaining</strong> on your {{plan_name}} pass (ends {{end_date}}).</p>"
                "<p>Visit the front desk before your next workout to extend your streak.</p>"
            ),
        },
        {
            "template_key": "reminder_1d",
            "name": "1 Day Before Expiry",
            "subject": "URGENT: Your FITCORE membership expires tomorrow",
            "body_html": (
                "<p>Hey <strong>{{member_name}}</strong>,</p>"
                "<p>Your {{plan_name}} membership expires <strong>tomorrow ({{end_date}})</strong>.</p>"
                "<p>Renew at the front desk to keep booking classes and QR check-in active.</p>"
            ),
        },
        {
            "template_key": "reminder_0d",
            "name": "Expiry Day Alert",
            "subject": "FITCORE: Your membership expires today",
            "body_html": (
                "<p>Hey <strong>{{member_name}}</strong>,</p>"
                "<p>Your {{plan_name}} membership expires <strong>today ({{end_date}})</strong>.</p>"
                "<p>Stop by the FITCORE front desk or request renewal from your portal to reactivate immediately.</p>"
            ),
        },
    ]
    for tpl in templates_data:
        if not EmailTemplate.query.filter_by(template_key=tpl["template_key"]).first():
            db.session.add(EmailTemplate(**tpl))

    db.session.commit()


def register_cli(app) -> None:
    @app.cli.command("seed")
    def seed_command():
        """Seed FITCORE database with demo plans, trainers, classes, members, and payments."""
        seed_database()
        click.echo("")
        click.echo("=== FITCORE SEED COMPLETE ===")
        click.echo("Demo Accounts:")
        click.echo("  Admin   : admin@fitcore.local   / FitcoreAdmin@2026")
        click.echo("  Staff   : staff@fitcore.local   / FitcoreStaff@2026")
        click.echo("  Trainer : trainer@fitcore.local / FitcoreTrainer@2026")
        click.echo("  Member  : member1@fitcore.local / FitcoreMember@2026 (active)")
        click.echo("  Member2 : member2@fitcore.local / FitcoreMember@2026 (7d expiry)")
        click.echo("  Member17: member17@fitcore.local / FitcoreMember@2026 (expired)")
        click.echo("=============================")
        click.echo("")
