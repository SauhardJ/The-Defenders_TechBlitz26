from datetime import datetime, timedelta
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'doctor' or 'receptionist'
    full_name = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_doctor(self):
        return self.role == "doctor"

    def is_receptionist(self):
        return self.role == "receptionist"


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(120), nullable=True)
    date_of_birth = db.Column(db.Date, nullable=True)
    gender = db.Column(db.String(10), nullable=True)
    address = db.Column(db.Text, nullable=True)
    medical_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    appointments = db.relationship("Appointment", backref="patient", lazy=True,
                                   order_by="Appointment.date.desc()")

    def __repr__(self):
        return f"<Patient {self.full_name}>"


class Appointment(db.Model):
    __tablename__ = "appointments"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(20), default="scheduled")
    # scheduled, completed, cancelled, no_show
    reason = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    doctor = db.relationship("User", foreign_keys=[doctor_id], backref="doctor_appointments")
    creator = db.relationship("User", foreign_keys=[created_by])

    __table_args__ = (
        db.Index("idx_doctor_date", "doctor_id", "date"),
    )

    @staticmethod
    def has_conflict(doctor_id, date, start_time, end_time, exclude_id=None):
        """Check if the proposed slot conflicts with any existing appointment."""
        query = Appointment.query.filter(
            Appointment.doctor_id == doctor_id,
            Appointment.date == date,
            Appointment.status.in_(["scheduled"]),
            Appointment.start_time < end_time,
            Appointment.end_time > start_time,
        )
        if exclude_id:
            query = query.filter(Appointment.id != exclude_id)
        return query.first() is not None

    @staticmethod
    def get_available_slots(doctor_id, date, duration_minutes=30):
        """Return available time slots for a given doctor on a given date."""
        from datetime import time as dt_time

        clinic_open = dt_time(9, 0)
        clinic_close = dt_time(18, 0)
        slot_duration = timedelta(minutes=duration_minutes)

        booked = (
            Appointment.query
            .filter_by(doctor_id=doctor_id, date=date)
            .filter(Appointment.status.in_(["scheduled"]))
            .order_by(Appointment.start_time)
            .all()
        )

        booked_ranges = [(a.start_time, a.end_time) for a in booked]
        slots = []
        current = datetime.combine(date, clinic_open)
        end_boundary = datetime.combine(date, clinic_close)

        while current + slot_duration <= end_boundary:
            slot_start = current.time()
            slot_end = (current + slot_duration).time()
            conflict = any(
                slot_start < be and slot_end > bs for bs, be in booked_ranges
            )
            if not conflict:
                slots.append((slot_start, slot_end))
            current += slot_duration

        return slots

    def __repr__(self):
        return f"<Appointment {self.id} | {self.date} {self.start_time}-{self.end_time}>"