"""Run once: python seed.py  — creates default doctor & receptionist accounts."""
from app import create_app
from models import db, User

app = create_app()

with app.app_context():
    db.create_all()

    if not User.query.filter_by(username="doctor").first():
        doc = User(
            username="doctor",
            email="doctor@clinic.com",
            role="doctor",
            full_name="Dr. Sharma",
        )
        doc.set_password("doctor123")
        db.session.add(doc)

    if not User.query.filter_by(username="receptionist").first():
        rec = User(
            username="receptionist",
            email="reception@clinic.com",
            role="receptionist",
            full_name="Priya (Front Desk)",
        )
        rec.set_password("reception123")
        db.session.add(rec)

    db.session.commit()
    print("✅  Seed complete.")
    print("   Doctor      → username: doctor       | password: doctor123")
    print("   Receptionist→ username: receptionist  | password: reception123")