from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import pytz



app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# User model
from flask_login import UserMixin

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)

    @property
    def is_active(self):
        return True


from flask_wtf import FlaskForm
from wtforms import StringField, FloatField, IntegerField, SubmitField
from wtforms.validators import DataRequired

class ParkingLotForm(FlaskForm):
    name = StringField('Lot Name', validators=[DataRequired()])
    address = StringField('Address', validators=[DataRequired()])
    pin_code = StringField('Pin Code', validators=[DataRequired()])
    price_per_hour = FloatField('Price per Hour', validators=[DataRequired()])
    max_spots = IntegerField('Number of Spots', validators=[DataRequired()])
    submit = SubmitField('Create Parking Lot')

class ParkingLot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(200), nullable=False)
    pin_code = db.Column(db.String(10), nullable=False)
    price_per_hour = db.Column(db.Float, nullable=False)
    max_spots = db.Column(db.Integer, nullable=False)
    spots = db.relationship('ParkingSpot', backref='lot', lazy=True)

class ParkingSpot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lot_id = db.Column(db.Integer, db.ForeignKey('parking_lot.id'), nullable=False)
    status = db.Column(db.String(1), default='A')  # A = Available, O = Occupied

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    spot_id = db.Column(db.Integer, db.ForeignKey('parking_spot.id'))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

    user = db.relationship('User', backref='bookings')
    spot = db.relationship('ParkingSpot', backref='bookings')


@app.context_processor
def inject_pytz():
    return dict(pytz=pytz)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Home redirects to login
@app.route('/')
def home():
    return redirect(url_for('login'))

# Register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        hashed_pw = generate_password_hash(password)
        user = User(username=username, password=hashed_pw)
        db.session.add(user)
        db.session.commit()
        flash('Registration successful. Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html')

# Logout
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# Dashboard
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_admin:
        lots = ParkingLot.query.all()
        return render_template('dashboard.html', user=current_user, lots=lots)
    else:
        return render_template('dashboard.html', user=current_user)

@app.route('/lots')
@login_required
def view_lots():
    lots = ParkingLot.query.all()
    return render_template('view_lots.html', lots=lots)

@app.route('/admin/create_lot', methods=['GET', 'POST'])
@login_required
def create_lot():
    if not current_user.is_admin:
        flash('Access denied: Admins only.', 'danger')
        return redirect(url_for('dashboard'))

    form = ParkingLotForm()
    if form.validate_on_submit():
        lot = ParkingLot(
            name=form.name.data,
            address=form.address.data,
            pin_code=form.pin_code.data,
            price_per_hour=form.price_per_hour.data,
            max_spots=form.max_spots.data
        )
        db.session.add(lot)
        db.session.commit()

        # Create parking spots for this lot
        for _ in range(lot.max_spots):
            spot = ParkingSpot(lot_id=lot.id, status='A')
            db.session.add(spot)

        db.session.commit()
        flash('Parking lot created successfully!', 'success')
        return redirect(url_for('dashboard'))

    return render_template('create_lot.html', form=form)

@app.route('/book/<int:lot_id>')
@login_required
def book_spot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    available_spot = ParkingSpot.query.filter_by(lot_id=lot.id, status='A').first()

    if not available_spot:
        flash('No available spots in this lot.', 'warning')
        return redirect(url_for('view_lots'))

    # Mark spot as occupied
    available_spot.status = 'O'
    db.session.commit()

    # Create a booking record
    new_booking = Booking(user_id=current_user.id, spot_id=available_spot.id)
    db.session.add(new_booking)
    db.session.commit()

    flash(f'Booking confirmed! Spot ID: {available_spot.id} at {lot.name}', 'success')
    return redirect(url_for('dashboard'))

@app.route('/my_bookings')
@login_required
def my_bookings():
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.timestamp.desc()).all()
    return render_template('my_bookings.html', bookings=bookings)

@app.route('/admin/bookings')
@login_required
def admin_bookings():
    if not current_user.is_admin:
        flash('Access denied: Admins only.', 'danger')
        return redirect(url_for('dashboard'))

    bookings = Booking.query.order_by(Booking.timestamp.desc()).all()
    return render_template('admin_bookings.html', bookings=bookings)





if __name__ == '__main__':
    app.run(debug=True)

