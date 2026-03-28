"""
Configuration module for FAMS (Face Attendance Management System)
Centralizes all configuration settings and environment variables
"""

import os
from pathlib import Path

# Base directory configuration
BASE_DIR = Path(__file__).parent.absolute()
TRAINING_IMAGE_DIR = BASE_DIR / "TrainingImage"
TRAINING_LABEL_DIR = BASE_DIR / "TrainingImageLabel"

# Load environment variables
def load_environment():
    """Load environment variables from .env files"""
    try:
        from dotenv import load_dotenv
        # Load default .env from CWD/project root
        load_dotenv()
        # Also try CS/.env specifically
        load_dotenv(BASE_DIR / ".env")
        # Also try parent directory .env
        load_dotenv(BASE_DIR.parent / ".env")
    except Exception:
        pass

# Load environment variables
load_environment()

# MongoDB Configuration
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "fams")

# Email (SMTP) Configuration
SMTP_HOST = os.environ.get("SMTP_HOST")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASS = os.environ.get("SMTP_PASS")
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER or "")
SMTP_USE_SSL = os.environ.get("SMTP_USE_SSL", "false").strip().lower() in ("1", "true", "yes", "on")
SMTP_TIMEOUT = float(os.environ.get("SMTP_TIMEOUT", "12"))
SMTP_DEBUG = int(os.environ.get("SMTP_DEBUG", "0"))

# Flask Configuration
SECRET_KEY = os.environ.get("SECRET_KEY", "your-secret-key-change-this")
DEBUG = os.environ.get("FLASK_DEBUG", "True").lower() == "true"
HOST = os.environ.get("FLASK_HOST", "0.0.0.0")
PORT = int(os.environ.get("FLASK_PORT", "5000"))

# Face Recognition Configuration
FACE_DETECTION_SCALE_FACTOR = float(os.environ.get("FACE_DETECTION_SCALE_FACTOR", "1.3"))
FACE_DETECTION_MIN_NEIGHBORS = int(os.environ.get("FACE_DETECTION_MIN_NEIGHBORS", "5"))
FACE_RECOGNITION_CONFIDENCE_THRESHOLD = float(os.environ.get("FACE_RECOGNITION_CONFIDENCE_THRESHOLD", "70"))

# Training Configuration
DEFAULT_TRAINING_SAMPLES = int(os.environ.get("DEFAULT_TRAINING_SAMPLES", "70"))
DEFAULT_ATTENDANCE_DURATION = int(os.environ.get("DEFAULT_ATTENDANCE_DURATION", "20"))

# File Upload Configuration
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png'}
MAX_FILE_SIZE = int(os.environ.get("MAX_FILE_SIZE", "5242880"))  # 5MB (5 * 1024 * 1024)

# Security Configuration
SESSION_TIMEOUT = int(os.environ.get("SESSION_TIMEOUT", "3600"))  # 1 hour
MAX_LOGIN_ATTEMPTS = int(os.environ.get("MAX_LOGIN_ATTEMPTS", "5"))

# Logging Configuration
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
LOG_FILE = os.environ.get("LOG_FILE", BASE_DIR / "logs" / "fams.log")

# Create necessary directories
def create_directories():
    """Create necessary directories if they don't exist"""
    directories = [
        TRAINING_IMAGE_DIR,
        TRAINING_LABEL_DIR,
        BASE_DIR / "logs",
        BASE_DIR / "temp"
    ]
    
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

# Initialize directories
create_directories()

# Configuration validation
def validate_config():
    """Validate configuration settings"""
    errors = []
    
    if not MONGO_URI:
        errors.append("MONGO_URI is not configured")
    
    if SMTP_HOST and not SMTP_USER:
        errors.append("SMTP_USER is required when SMTP_HOST is configured")
    
    if SMTP_HOST and not SMTP_PASS:
        errors.append("SMTP_PASS is required when SMTP_HOST is configured")
    
    return errors

# Configuration info
def get_config_info():
    """Get configuration information for debugging"""
    return {
        "base_dir": str(BASE_DIR),
        "training_image_dir": str(TRAINING_IMAGE_DIR),
        "training_label_dir": str(TRAINING_LABEL_DIR),
        "mongo_uri": MONGO_URI,
        "mongo_db": MONGO_DB_NAME,
        "smtp_configured": bool(SMTP_HOST and SMTP_PORT and SMTP_FROM and SMTP_PASS),
        "debug": DEBUG,
        "host": HOST,
        "port": PORT
    } 