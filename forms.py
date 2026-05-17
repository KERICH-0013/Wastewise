from flask_wtf import FlaskForm
from wtforms import StringField, EmailField, PasswordField, SelectField, RadioField, BooleanField, TextAreaField, SubmitField, DateField, TimeField, IntegerField
from wtforms.validators import DataRequired, Email, Length, EqualTo, ValidationError, NumberRange
from models import User

class RegistrationForm(FlaskForm):
    role = RadioField('Role', choices=[
        ('resident', 'Resident'),
        ('collector', 'Collector'),
        ('business', 'Business')
    ], validators=[DataRequired()], default='resident')
    
    full_name = StringField('Full Name', validators=[DataRequired(), Length(min=3, max=100)])
    email = EmailField('Email Address', validators=[DataRequired(), Email()])
    phone = StringField('Phone Number', validators=[DataRequired(), Length(min=10, max=15)])
    location = SelectField('Location (Juja Ward)', choices=[
        ('', 'Select Ward'),
        ('kalimoni', 'Kalimoni'),
        ('juja_town', 'Juja Town'),
        ('theta', 'Theta'),
        ('witethie', 'Witeithie'),
        ('murera', 'Murera')
    ], validators=[DataRequired()])
    
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    terms = BooleanField('I agree to the Terms of Service and Privacy Policy', validators=[DataRequired()])
    
    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('Email already registered. Please login.')

class LoginForm(FlaskForm):
    email = EmailField('Email Address', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember Me')

class WasteRequestForm(FlaskForm):
    waste_type = SelectField('Waste Type', choices=[
        ('household', 'Household Waste'),
        ('recyclable', 'Recyclable (plastic, glass, paper)'),
        ('electronic', 'Electronic Waste (e-waste)'),
        ('hazardous', 'Hazardous Materials')
    ], validators=[DataRequired()])
    
    location = StringField('Pickup Location', validators=[DataRequired()],
                           render_kw={"placeholder": "Full address or landmark"})
    
    preferred_date = DateField('Pickup Date', format='%Y-%m-%d', validators=[DataRequired()],
                               render_kw={"type": "date"})
    
    preferred_time = TimeField('Pickup Time', format='%H:%M', validators=[DataRequired()],
                               render_kw={"type": "time"})
    
    quantity = IntegerField('Quantity (bags / kg)', validators=[DataRequired(), NumberRange(min=1, max=100, message="Quantity must be between 1 and 100.")])
    
    notes = TextAreaField('Additional Notes (optional)',
                          render_kw={"rows": 3, "placeholder": "e.g., bulky items, special instructions..."})
    
    submit = SubmitField('Submit Request')

class ProfileForm(FlaskForm):
    full_name = StringField('Full Name', validators=[DataRequired(), Length(min=3, max=100)])
    phone = StringField('Phone Number', validators=[DataRequired(), Length(min=10, max=15)])
    location = SelectField('Location (Juja Ward)', choices=[
        ('kalimoni', 'Kalimoni'),
        ('juja_town', 'Juja Town'),
        ('theta', 'Theta'),
        ('witethie', 'Witeithie'),
        ('murera', 'Murera')
    ], validators=[DataRequired()])
    submit = SubmitField('Update Profile')