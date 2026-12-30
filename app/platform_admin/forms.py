from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import BooleanField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, Length, Optional, Regexp


class CompanyForm(FlaskForm):
    name = StringField("Nazwa firmy", validators=[DataRequired(), Length(max=200)])
    short_name = StringField("Nazwa skrócona", validators=[Optional(), Length(max=100)])
    prefix = StringField(
        "Prefix firmy",
        validators=[DataRequired(), Length(min=2, max=10), Regexp(r"^[A-Za-z0-9_-]+$")],
    )
    nip = StringField("NIP", validators=[Optional(), Length(max=20)])
    address = StringField("Adres", validators=[Optional(), Length(max=255)])
    postal_code = StringField("Kod pocztowy", validators=[Optional(), Length(max=20)])
    city = StringField("Miejscowość", validators=[Optional(), Length(max=120)])
    email = StringField("E-mail", validators=[Optional(), Email(), Length(max=120)])
    phone = StringField("Telefon", validators=[Optional(), Length(max=50)])
    is_active = BooleanField("Firma aktywna", default=True)
    submit = SubmitField("Zapisz firmę")
