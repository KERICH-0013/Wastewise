import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'wastewise-secret-key-change-this'
    
    # Using SQLite for simplicity (no MySQL setup needed now)
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///wastewise.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Mail settings (for notifications later)
    MAIL_SERVER = 'smtp.gmail.com'
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')