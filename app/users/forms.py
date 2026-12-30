from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, SelectMultipleField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, Length, Optional


class CompanyUserForm(FlaskForm):
    login = StringField("Login", validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField("E-mail", validators=[Optional(), Email(), Length(max=120)])
    first_name = StringField("Imię", validators=[Optional(), Length(max=50)])
    last_name = StringField("Nazwisko", validators=[Optional(), Length(max=100)])
    phone = StringField("Telefon", validators=[Optional(), Length(max=50)])
    role_id = SelectField("Rola", coerce=int, validators=[DataRequired()])
    permission_codes = SelectMultipleField("Uprawnienia", choices=[])
    password = PasswordField("Hasło", validators=[Optional(), Length(min=8, max=255)])
    submit = SubmitField("Zapisz użytkownika")
