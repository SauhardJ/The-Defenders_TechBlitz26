import os
from datetime import datetime, timedelta, date as dt_date, time as dt_time
from functools import wraps

from flask import (
    Flask, render_template, redirect, url_for, flash, request, jsonify, abort,
)
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user,
)

from models import db, User, Patient, Appointment
from forms import LoginForm, PatientForm, AppointmentForm, RescheduleForm

# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-me-in-production")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
        "DATABASE_URL", "sqlite:///clinic.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    login_manager = LoginManager(app)
    login_manager.login_view = "login"
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # ------------------------------------------------------------------
    # Role decorators
    # ------------------------------------------------------------------
    def role_required(*roles):
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                if current_user.role not in roles:
                    abort(403)
                return f(*args, **kwargs)
            return decorated_function
        return decorator

    # ------------------------------------------------------------------
    # Context processor — inject helpers into all templates
    # ------------------------------------------------------------------
    @app.context_processor
    def utility_processor():
        return dict(today=dt_date.today(), now=datetime.utcnow)

    # ------------------------------------------------------------------
    # AUTH ROUTES
    # ------------------------------------------------------------------
    @app.route("/", methods=["GET"])
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = LoginForm()
        if form.validate_on_submit():
            user = User.query.filter_by(username=form.username.data).first()
            if user and user.check_password(form.password.data):
                login_user(user)
                flash(f"Welcome back, {user.full_name}!", "success")
                return redirect(url_for("dashboard"))
            flash("Invalid username or password.", "danger")
        return render_template("login.html", form=form)

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        flash("Logged out.", "info")
        return redirect(url_for("login"))

    # ------------------------------------------------------------------
    # DASHBOARD
    # ------------------------------------------------------------------
    @app.route("/dashboard")
    @login_required
    def dashboard():
        today = dt_date.today()
        if current_user.is_doctor():
            appointments_today = (
                Appointment.query
                .filter_by(doctor_id=current_user.id, date=today)
                .filter(Appointment.status.in_(["scheduled"]))
                .order_by(Appointment.start_time)
                .all()
            )
            upcoming = (
                Appointment.query
                .filter_by(doctor_id=current_user.id)
                .filter(Appointment.date > today, Appointment.status.in_(["scheduled"]))
                .order_by(Appointment.date, Appointment.start_time)
                .limit(10)
                .all()
            )
            stats = {
                "today": len(appointments_today),
                "upcoming": Appointment.query.filter(
                    Appointment.doctor_id == current_user.id,
                    Appointment.date >= today,
                    Appointment.status == "scheduled",
                ).count(),
                "completed": Appointment.query.filter_by(
                    doctor_id=current_user.id, status="completed"
                ).count(),
                "total_patients": Patient.query.count(),
            }
            return render_template(
                "dashboard_doctor.html",
                appointments_today=appointments_today,
                upcoming=upcoming,
                stats=stats,
            )
        else:
            appointments_today = (
                Appointment.query
                .filter_by(date=today)
                .filter(Appointment.status.in_(["scheduled"]))
                .order_by(Appointment.start_time)
                .all()
            )
            recent_patients = (
                Patient.query.order_by(Patient.created_at.desc()).limit(5).all()
            )
            stats = {
                "today": len(appointments_today),
                "total_scheduled": Appointment.query.filter_by(status="scheduled").count(),
                "total_patients": Patient.query.count(),
                "cancelled_today": Appointment.query.filter_by(
                    date=today, status="cancelled"
                ).count(),
            }
            return render_template(
                "dashboard_receptionist.html",
                appointments_today=appointments_today,
                recent_patients=recent_patients,
                stats=stats,
            )

    # ------------------------------------------------------------------
    # PATIENT MANAGEMENT
    # ------------------------------------------------------------------
    @app.route("/patients")
    @login_required
    def patients_list():
        search = request.args.get("q", "").strip()
        if search:
            patients = Patient.query.filter(
                Patient.full_name.ilike(f"%{search}%")
                | Patient.phone.ilike(f"%{search}%")
            ).order_by(Patient.full_name).all()
        else:
            patients = Patient.query.order_by(Patient.full_name).all()
        return render_template("manage_patients.html", patients=patients, search=search)

    @app.route("/patients/add", methods=["GET", "POST"])
    @login_required
    @role_required("receptionist")
    def add_patient():
        form = PatientForm()
        if form.validate_on_submit():
            patient = Patient(
                full_name=form.full_name.data,
                phone=form.phone.data,
                email=form.email.data or None,
                date_of_birth=form.date_of_birth.data,
                gender=form.gender.data or None,
                address=form.address.data or None,
                medical_notes=form.medical_notes.data or None,
            )
            db.session.add(patient)
            db.session.commit()
            flash(f"Patient '{patient.full_name}' added successfully.", "success")
            return redirect(url_for("patients_list"))
        return render_template("book_appointment.html", form=form, mode="add_patient")

    @app.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
    @login_required
    @role_required("receptionist")
    def edit_patient(patient_id):
        patient = Patient.query.get_or_404(patient_id)
        form = PatientForm(obj=patient)
        if form.validate_on_submit():
            form.populate_obj(patient)
            db.session.commit()
            flash("Patient updated.", "success")
            return redirect(url_for("patients_list"))
        return render_template("book_appointment.html", form=form, mode="edit_patient",
                               patient=patient)

    # ------------------------------------------------------------------
    # APPOINTMENT BOOKING
    # ------------------------------------------------------------------
    @app.route("/appointments/book", methods=["GET", "POST"])
    @login_required
    @role_required("receptionist")
    def book_appointment():
        form = AppointmentForm()
        form.patient_id.choices = [
            (p.id, f"{p.full_name} ({p.phone})") for p in Patient.query.order_by(Patient.full_name).all()
        ]
        doctors = User.query.filter_by(role="doctor").all()
        form.doctor_id.choices = [(d.id, d.full_name) for d in doctors]

        if form.validate_on_submit():
            end_time_dt = datetime.combine(dt_date.today(), form.start_time.data) + timedelta(
                minutes=form.duration.data
            )
            end_time = end_time_dt.time()

            if end_time > dt_time(18, 0):
                flash("Appointment would end after clinic hours (18:00).", "danger")
                return render_template("book_appointment.html", form=form, mode="book")

            if Appointment.has_conflict(
                form.doctor_id.data, form.date.data, form.start_time.data, end_time
            ):
                flash("Time slot conflict! That slot is already booked.", "danger")
                return render_template("book_appointment.html", form=form, mode="book")

            appt = Appointment(
                patient_id=form.patient_id.data,
                doctor_id=form.doctor_id.data,
                date=form.date.data,
                start_time=form.start_time.data,
                end_time=end_time,
                reason=form.reason.data,
                notes=form.notes.data,
                created_by=current_user.id,
            )
            db.session.add(appt)
            db.session.commit()
            flash("Appointment booked successfully!", "success")
            return redirect(url_for("dashboard"))

        return render_template("book_appointment.html", form=form, mode="book")

    # ------------------------------------------------------------------
    # AVAILABLE SLOTS API (AJAX)
    # ------------------------------------------------------------------
    @app.route("/api/available-slots")
    @login_required
    def available_slots():
        doctor_id = request.args.get("doctor_id", type=int)
        date_str = request.args.get("date")
        duration = request.args.get("duration", 30, type=int)
        if not doctor_id or not date_str:
            return jsonify([])
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return jsonify([])
        slots = Appointment.get_available_slots(doctor_id, target_date, duration)
        return jsonify([
            {"start": s.strftime("%H:%M"), "end": e.strftime("%H:%M")} for s, e in slots
        ])

    # ------------------------------------------------------------------
    # CANCEL APPOINTMENT
    # ------------------------------------------------------------------
    @app.route("/appointments/<int:appt_id>/cancel", methods=["POST"])
    @login_required
    def cancel_appointment(appt_id):
        appt = Appointment.query.get_or_404(appt_id)
        if current_user.is_doctor() and appt.doctor_id != current_user.id:
            abort(403)
        appt.status = "cancelled"
        db.session.commit()
        flash("Appointment cancelled.", "warning")
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------------
    # COMPLETE APPOINTMENT (Doctor only)
    # ------------------------------------------------------------------
    @app.route("/appointments/<int:appt_id>/complete", methods=["POST"])
    @login_required
    @role_required("doctor")
    def complete_appointment(appt_id):
        appt = Appointment.query.get_or_404(appt_id)
        if appt.doctor_id != current_user.id:
            abort(403)
        appt.status = "completed"
        notes = request.form.get("notes", "").strip()
        if notes:
            appt.notes = notes
        db.session.commit()
        flash("Appointment marked as completed.", "success")
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------------
    # MARK NO-SHOW
    # ------------------------------------------------------------------
    @app.route("/appointments/<int:appt_id>/noshow", methods=["POST"])
    @login_required
    def mark_noshow(appt_id):
        appt = Appointment.query.get_or_404(appt_id)
        appt.status = "no_show"
        db.session.commit()
        flash("Marked as no-show.", "info")
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------------
    # RESCHEDULE
    # ------------------------------------------------------------------
    @app.route("/appointments/<int:appt_id>/reschedule", methods=["GET", "POST"])
    @login_required
    @role_required("receptionist")
    def reschedule_appointment(appt_id):
        appt = Appointment.query.get_or_404(appt_id)
        form = RescheduleForm(appointment_id=appt.id)

        if form.validate_on_submit():
            end_time_dt = datetime.combine(dt_date.today(), form.start_time.data) + timedelta(
                minutes=form.duration.data
            )
            end_time = end_time_dt.time()

            if end_time > dt_time(18, 0):
                flash("Appointment would end after clinic hours.", "danger")
                return render_template("reschedule_appointment.html", form=form, appt=appt)

            if Appointment.has_conflict(
                appt.doctor_id, form.date.data, form.start_time.data, end_time,
                exclude_id=appt.id,
            ):
                flash("Time slot conflict!", "danger")
                return render_template("reschedule_appointment.html", form=form, appt=appt)

            appt.date = form.date.data
            appt.start_time = form.start_time.data
            appt.end_time = end_time
            db.session.commit()
            flash("Appointment rescheduled.", "success")
            return redirect(url_for("dashboard"))

        form.date.data = appt.date
        form.start_time.data = appt.start_time
        diff = datetime.combine(dt_date.today(), appt.end_time) - datetime.combine(
            dt_date.today(), appt.start_time
        )
        form.duration.data = int(diff.total_seconds() // 60)
        return render_template("reschedule_appointment.html", form=form, appt=appt)

    # ------------------------------------------------------------------
    # SCHEDULE VIEW (Calendar-like daily view)
    # ------------------------------------------------------------------
    @app.route("/schedule")
    @login_required
    def schedule_view():
        date_str = request.args.get("date")
        if date_str:
            try:
                view_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                view_date = dt_date.today()
        else:
            view_date = dt_date.today()

        doctors = User.query.filter_by(role="doctor").all()
        doctor_id = request.args.get("doctor_id", type=int)
        if not doctor_id and doctors:
            doctor_id = doctors[0].id

        appointments = (
            Appointment.query
            .filter_by(doctor_id=doctor_id, date=view_date)
            .order_by(Appointment.start_time)
            .all()
        )

        # Build hour grid 9-18
        hours = []
        for h in range(9, 18):
            hours.append(dt_time(h, 0))

        return render_template(
            "schedule_view.html",
            view_date=view_date,
            doctors=doctors,
            selected_doctor=doctor_id,
            appointments=appointments,
            hours=hours,
            prev_date=(view_date - timedelta(days=1)).isoformat(),
            next_date=(view_date + timedelta(days=1)).isoformat(),
        )

    # ------------------------------------------------------------------
    # ERROR HANDLERS
    # ------------------------------------------------------------------
    @app.errorhandler(403)
    def forbidden(e):
        flash("Access denied.", "danger")
        return redirect(url_for("dashboard"))

    @app.errorhandler(404)
    def not_found(e):
        flash("Resource not found.", "warning")
        return redirect(url_for("dashboard"))

    return app


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
app = create_app()

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)