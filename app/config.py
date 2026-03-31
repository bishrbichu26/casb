import os
from dotenv import load_dotenv
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'casb-secret-2026'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///casb.db'  # Easy for now
    SQLALCHEMY_TRACK_MODIFICATIONS = False
