from flask import Flask, render_template, request, redirect, flash, session, url_for, Response
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_wtf import CSRFProtect
from datetime import datetime, timedelta
from cryptography.fernet import Fernet
from itsdangerous import URLSafeTimedSerializer
import cloudinary
import cloudinary.uploader
import requests
import os

app = Flask(__name__)

# ---------------- CONFIG ----------------
app.config['SECRET_KEY'] = 'casb-super-secret-2026'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///casb.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

csrf = CSRFProtect(app)
db = SQLAlchemy(app)

# ---------------- CLOUDINARY CONFIG ----------------
cloudinary.config(
    cloud_name='drjoy3c8w',
    api_key='954187499367468',
    api_secret='ECAU3cmnsPnWZMh693eeUYq65hg'
)

# ---------------- ENCRYPTION ----------------
KEY_FILE = "encryption.key"

if not os.path.exists(KEY_FILE):
    with open(KEY_FILE, "wb") as f:
        f.write(Fernet.generate_key())

with open(KEY_FILE, "rb") as f:
    ENCRYPTION_KEY = f.read()

cipher = Fernet(ENCRYPTION_KEY)
serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])

# ---------------- MODELS ----------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True)
    password_hash = db.Column(db.String(200))
    role = db.Column(db.String(20), default='user')
    failed_attempts = db.Column(db.Integer, default=0)
    lock_until = db.Column(db.DateTime, nullable=True)

class File(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200))
    file_url = db.Column(db.String(300))
    user_email = db.Column(db.String(120))

class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_email = db.Column(db.String(120))
    action = db.Column(db.String(50))
    details = db.Column(db.String(200))
    ip_address = db.Column(db.String(50))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

with app.app_context():
    db.create_all()

# ---------------- HELPERS ----------------
def log_activity(email, action, details):
    log = ActivityLog(
        user_email=email,
        action=action,
        details=details,
        ip_address=request.remote_addr
    )
    db.session.add(log)
    db.session.commit()

def check_account_lock(user):
    return user.lock_until and datetime.utcnow() < user.lock_until

def register_failed_attempt(user):
    user.failed_attempts += 1
    if user.failed_attempts >= 5:
        user.lock_until = datetime.utcnow() + timedelta(minutes=10)
    db.session.commit()

def reset_attempts(user):
    user.failed_attempts = 0
    user.lock_until = None
    db.session.commit()

# ---------------- ROUTES ----------------

@app.route('/')
def home():
    return render_template('index.html')

# ---------------- REGISTER ----------------
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])

        if User.query.filter_by(email=email).first():
            flash('Email already registered!', 'danger')
        else:
            role = 'admin' if email == 'admin@casb.com' else 'user'
            user = User(username=username, email=email,
                        password_hash=password, role=role)
            db.session.add(user)
            db.session.commit()
            flash('Registration successful!', 'success')
            return redirect(url_for('login'))

    return render_template('register.html')

# ---------------- LOGIN ----------------
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(email=request.form['email']).first()

        if user:
            if check_account_lock(user):
                flash('Account locked. Try later.', 'danger')
                return redirect(url_for('login'))

            if check_password_hash(user.password_hash, request.form['password']):
                reset_attempts(user)
                session['user_email'] = user.email
                session['username'] = user.username
                session['role'] = user.role
                log_activity(user.email,'login','User logged in')

                return redirect(url_for('dashboard'))
            else:
                register_failed_attempt(user)
                flash('Invalid password!', 'danger')
        else:
            flash('User not found!', 'danger')

    return render_template('login.html')

# ---------------- FORGOT PASSWORD ----------------
@app.route('/forgot_password', methods=['GET','POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        user = User.query.filter_by(email=email).first()

        if user:
            token = serializer.dumps(email, salt='reset-password')
            reset_url = url_for('reset_password', token=token, _external=True)
            flash(f'Reset link (demo): {reset_url}', 'info')
        else:
            flash('Email not found!', 'danger')

    return render_template('forgot_password.html')

@app.route('/reset_password/<token>', methods=['GET','POST'])
def reset_password(token):
    try:
        email = serializer.loads(token, salt='reset-password', max_age=600)
    except:
        flash('Invalid or expired token!', 'danger')
        return redirect(url_for('login'))

    if request.method == 'POST':
        user = User.query.filter_by(email=email).first()
        user.password_hash = generate_password_hash(request.form['password'])
        db.session.commit()
        flash('Password reset successful!', 'success')
        return redirect(url_for('login'))

    return render_template('reset_password.html')

# ---------------- DASHBOARD ----------------
@app.route('/dashboard')
def dashboard():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html')

# ---------------- FILE UPLOAD ----------------
@app.route('/files', methods=['GET','POST'])
def files():
    if 'user_email' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        file = request.files['file']

        if file:
            filename = secure_filename(file.filename)

            encrypted_data = cipher.encrypt(file.read())

            result = cloudinary.uploader.upload(
                encrypted_data,
                resource_type="raw",
                public_id=f"{session['user_email']}/{filename}"
            )

            new_file = File(
                filename=filename,
                file_url=result['secure_url'],
                user_email=session['user_email']
            )

            db.session.add(new_file)
            db.session.commit()

            log_activity(session['user_email'],'upload',f'Uploaded {filename}')
            flash('File uploaded to cloud successfully!', 'success')

    return render_template('files.html')

# ---------------- MY FILES ----------------
@app.route('/myfiles')
def myfiles():
    if 'user_email' not in session:
        return redirect(url_for('login'))

    files = File.query.filter_by(user_email=session['user_email']).all()
    return render_template('myfiles.html', files=files)

# ---------------- VIEW FILE ----------------
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    if 'user_email' not in session:
        return redirect(url_for('login'))

    file = File.query.filter_by(
        filename=filename,
        user_email=session['user_email']
    ).first()

    if not file:
        flash("File not found!", "danger")
        return redirect(url_for('myfiles'))

    response = requests.get(file.file_url)

    try:
        decrypted_data = cipher.decrypt(response.content)
    except:
        flash("⚠️ File cannot be decrypted (old or corrupted)", "danger")
        return redirect(url_for('myfiles'))

    return Response(
        decrypted_data,
        headers={"Content-Disposition": f"inline; filename={filename}"}
    )

# ---------------- DOWNLOAD ----------------
@app.route('/download/<filename>')
def download_file(filename):
    if 'user_email' not in session:
        return redirect(url_for('login'))

    file = File.query.filter_by(
        filename=filename,
        user_email=session['user_email']
    ).first()

    if not file:
        flash("File not found!", "danger")
        return redirect(url_for('myfiles'))

    response = requests.get(file.file_url)

    try:
        decrypted_data = cipher.decrypt(response.content)
    except:
        flash("⚠️ File cannot be decrypted", "danger")
        return redirect(url_for('myfiles'))

    return Response(
        decrypted_data,
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

# ---------------- DELETE ----------------
@app.route('/delete/<filename>', methods=['POST'])
def delete_file(filename):
    if 'user_email' not in session:
        return redirect(url_for('login'))

    file = File.query.filter_by(
        filename=filename,
        user_email=session['user_email']
    ).first()

    if file:
        public_id = f"{session['user_email']}/{filename}"
        cloudinary.uploader.destroy(public_id, resource_type="raw")

        db.session.delete(file)
        db.session.commit()

        flash("File deleted!", "success")

    return redirect(url_for('myfiles'))

# ---------------- LOGOUT ----------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# ---------------- RUN ----------------
if __name__ == '__main__':
    app.run(debug=True)