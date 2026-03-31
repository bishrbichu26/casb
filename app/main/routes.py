from flask import render_template
from . import main_bp  # Import from __init__.py

@main_bp.route('/')
def index():
    return render_template('base.html')

@main_bp.route('/dashboard')
def dashboard():
    return "<h1 class='text-center mt-5'>🎉 CASB Dashboard<br>Cloud Access Security Broker</h1>"
