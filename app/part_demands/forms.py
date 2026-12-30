from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    DecimalField,
    HiddenField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional
from wtforms.widgets import HiddenInput

from app.models.part_demand import PART_DEMAND_PRIORITY_CHOICES, PART_DEMAND_STATUS_CHOICES


class PartDemandForm(FlaskForm):
    service_order_id = IntegerField("Zlecenie", widget=HiddenInput(), validators=[DataRequired(), NumberRange(min=1)])
    service_order_query = StringField("Nr zlecenia", validators=[Optional(), Length(max=255)])
    service_order_item_id = IntegerField("Pozycja zlecenia", widget=HiddenInput(), validators=[Optional(), NumberRange(min=1)])
    service_order_item_query = StringField("Pozycja zlecenia", validators=[Optional(), Length(max=255)])
    inventory_item_id = IntegerField("Część", widget=HiddenInput(), validators=[DataRequired(), NumberRange(min=1)])
    inventory_item_query = StringField("Część", validators=[Optional(), Length(max=255)])

    requested_quantity = DecimalField("Ilość wymagana", places=3, validators=[DataRequired(), NumberRange(min=0.001)])
    status = SelectField("Status", choices=PART_DEMAND_STATUS_CHOICES, validators=[DataRequired()])
    priority = SelectField("Priorytet", choices=PART_DEMAND_PRIORITY_CHOICES, validators=[DataRequired()])
    expected_date = DateField("Planowany termin", validators=[Optional()])
    notes = TextAreaField("Notatki", validators=[Optional(), Length(max=10000)])

    submit = SubmitField("Zapisz")


class PartDemandFilterForm(FlaskForm):
    status = SelectField("Status", validators=[Optional()])
    priority = SelectField("Priorytet", validators=[Optional()])
    branch_id = SelectField("Magazyn", coerce=int, validators=[Optional()])
    order_id = IntegerField("Zlecenie", validators=[Optional(), NumberRange(min=1)])
    inventory_item_id = SelectField("Część", coerce=int, validators=[Optional()])
    expected_date_from = DateField("Data od", validators=[Optional()])
    expected_date_to = DateField("Data do", validators=[Optional()])
    q = StringField("Szukaj", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Filtruj")


class PartDemandStatusForm(FlaskForm):
    status = SelectField("Status", choices=PART_DEMAND_STATUS_CHOICES, validators=[DataRequired()])
    expected_date = DateField("Planowany termin", validators=[Optional()])
    notes = TextAreaField("Notatka", validators=[Optional(), Length(max=5000)])
    submit = SubmitField("Aktualizuj")


class PartDemandFulfillForm(FlaskForm):
    reserve_quantity = DecimalField("Ilość do przypisania", places=3, validators=[DataRequired(), NumberRange(min=0.001)])
    submit = SubmitField("Oznacz jako zrealizowane")
