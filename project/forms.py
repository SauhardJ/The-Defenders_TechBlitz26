from flask_wtf import FlaskForm
from wtforms import (
    StringField, PasswordField, SelectField, DateField,
    TimeField, TextAreaField, SubmitField, HiddenField,
)
from wtforms.validators import DataRequired, Email, Optional, Length, ValidationError
from datetime import date as dt_date, time as dt_time


class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Sign In")


class PatientForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    phone = StringField("Phone Number", validators=[DataRequired(), Length(max=20)])
    email = StringField("Email", validators=[Optional(), Email()])
    date_of_birth = DateField("Date of Birth", validators=[Optional()])
    gender = SelectField("Gender", choices=[
        ("", "-- Select --"), ("male", "Male"), ("female", "Female"), ("other", "Other")
    ], validators=[Optional()])
    address = TextAreaField("Address", validators=[Optional()])
    medical_notes = TextAreaField("Medical Notes", validators=[Optional()])
    submit = SubmitField("Save Patient")


class AppointmentForm(FlaskForm):
    patient_id = SelectField("Patient", coerce=int, validators=[DataRequired()])
    doctor_id = SelectField("Doctor", coerce=int, validators=[DataRequired()])
    date = DateField("Appointment Date", validators=[DataRequired()])
    start_time = TimeField("Start Time", validators=[DataRequired()])
    duration = SelectField("Duration", coerce=int, choices=[
        (15, "15 minutes"), (30, "30 minutes"), (45, "45 minutes"), (60, "60 minutes")
    ], validators=[DataRequired()])
    reason = StringField("Reason for Visit", validators=[Optional(), Length(max=255)])
    notes = TextAreaField("Notes", validators=[Optional()])
    submit = SubmitField("Book Appointment")

    def validate_date(self, field):
        if field.data < dt_date.today():
            raise ValidationError("Cannot book appointments in the past.")

    def validate_start_time(self, field):
        if field.data < dt_time(9, 0) or field.data >= dt_time(18, 0):
            raise ValidationError("Appointments must be between 09:00 and 18:00.")


class RescheduleForm(FlaskForm):
    appointment_id = HiddenField()
    date = DateField("New Date", validators=[DataRequired()])
    start_time = TimeField("New Start Time", validators=[DataRequired()])
    duration = SelectField("Duration", coerce=int, choices=[
        (15, "15 minutes"), (30, "30 minutes"), (45, "45 minutes"), (60, "60 minutes")
    ], validators=[DataRequired()])
    submit = SubmitField("Reschedule")

    def validate_date(self, field):
        if field.data < dt_date.today():
            raise ValidationError("Cannot reschedule to a past date.")

    def validate_start_time(self, field):
        if field.data < dt_time(9, 0) or field.data >= dt_time(18, 0):
            raise ValidationError("Appointments must be between 09:00 and 18:00.")