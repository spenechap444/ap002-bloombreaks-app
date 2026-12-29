from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class users(db.Model):
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    user_name = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    user_password = db.Column(db.String(64), nullable=False)
    bio = db.Column(db.String(300))
    account_id = db.Column(db.String(64), primary_key=True)
    notifications = db.Column(db.Boolean)
    join_date = db.Column(db.Date, nullable=False)
    phone_nbr = db.Column(db.String(15), nullable=False)
    admin_flag = db.Column(db.String(1), nullable=False) # 'Y' or 'N'

class user_address_map(db.Model):
    account_id = db.Column(db.String(64), primary_key=True)
    user_address = db.Column(db.String(300), primary_key=True)
    city = db.Column(db.String(50), nullable = False)
    state_cd = db.Column(db.String(2), nullable=False)
    zip_cd = db.Column(db.Integer, nullable=False)
    country = db.Column(db.String(30), nullable=False)
    active_ind = db.Column(db.Boolean, nullable=False)

class user_reset_code(db.Model):
    # SQLAlchemy refuses to load a model with no primary key, which stopped the
    # whole app from importing. email + insert_ts identifies a row; this only
    # affects the Python model, not the USER_RESET_CODES table.
    email = db.Column(db.String(100), primary_key=True)
    reset_code = db.Column(db.String(6), nullable=False)
    insert_ts = db.Column(db.DateTime, primary_key=True)
    expiry_ts = db.Column(db.DateTime, nullable=False)