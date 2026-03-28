from flask import Flask, render_template, request, redirect, url_for, flash
import os, time, datetime, re, threading, uuid
import smtplib
import ssl
from email.message import EmailMessage
import cv2
import numpy as np
from PIL import Image
import pandas as pd
from pymongo import MongoClient
import secrets
import glob
# --- Config ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TRAINING_IMAGE_DIR = os.path.join(BASE_DIR, "TrainingImage")
TRAINING_LABEL_DIR = os.path.join(BASE_DIR, "TrainingImageLabel")

# Load .env from project root and from this folder if present
try:
    from dotenv import load_dotenv
    # Load default .env from CWD/project root
    load_dotenv()
    # Also try CS/.env specifically
    load_dotenv(os.path.join(BASE_DIR, ".env"))
    # Also try parent directory .env
    load_dotenv(os.path.join(os.path.dirname(BASE_DIR), ".env"))
except Exception:
    pass

# Read configuration from environment (now populated by .env if present)
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "fams")

# Email (SMTP) configuration via environment
SMTP_HOST = os.environ.get("SMTP_HOST")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASS = os.environ.get("SMTP_PASS")
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER or "")
SMTP_USE_SSL = os.environ.get("SMTP_USE_SSL", "false").strip().lower() in ("1", "true", "yes", "on")
SMTP_TIMEOUT = float(os.environ.get("SMTP_TIMEOUT", "12"))
SMTP_DEBUG = int(os.environ.get("SMTP_DEBUG", "0"))

for d in [TRAINING_IMAGE_DIR, TRAINING_LABEL_DIR]:
    os.makedirs(d, exist_ok=True)




app = Flask(__name__)
app.secret_key = secrets.token_hex(16)
_manual_memory = []   # for manual attendance
tasks = {}            # task_id -> status

# --- DB Connection (MongoDB) ---
def get_db():
    client = MongoClient(MONGO_URI)
    return client[MONGO_DB_NAME]

# --- Email Helpers ---
def _smtp_configured() -> bool:
    return bool(SMTP_HOST and SMTP_PORT and SMTP_FROM and (SMTP_PASS is not None))

# Replace your existing _send_email function with this enhanced version

def _send_email(to_email: str, subject: str, body: str):
    print(f"Attempting to send email to: {to_email}")  # Debug log
    
    if not _smtp_configured():
        print("SMTP not configured - skipping email")  # Debug log
        return
    
    if not to_email:
        print("No email address provided - skipping email")  # Debug log
        return
    
    try:
        print(f"Creating email message...")  # Debug log
        msg = EmailMessage()
        msg["From"] = SMTP_FROM
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        print(f"Connecting to SMTP server: {SMTP_HOST}:{SMTP_PORT} (SSL={SMTP_USE_SSL})")  # Debug log
        context = ssl.create_default_context()
        if SMTP_USE_SSL or int(SMTP_PORT) == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, int(SMTP_PORT), timeout=SMTP_TIMEOUT, context=context) as server:
                server.set_debuglevel(SMTP_DEBUG)
                if SMTP_USER:
                    print(f"Logging in as: {SMTP_USER}")  # Debug log
                    server.login(SMTP_USER, SMTP_PASS)
                print("Sending message...")  # Debug log
                server.send_message(msg)
        else:
            with smtplib.SMTP(SMTP_HOST, int(SMTP_PORT), timeout=SMTP_TIMEOUT) as server:
                server.set_debuglevel(SMTP_DEBUG)
                print("Starting TLS...")  # Debug log
                server.starttls(context=context)
                if SMTP_USER:
                    print(f"Logging in as: {SMTP_USER}")  # Debug log
                    server.login(SMTP_USER, SMTP_PASS)
                print("Sending message...")  # Debug log
                server.send_message(msg)
            print(f"Email sent successfully to {to_email}")  # Debug log
            
    except Exception as e:
        # Detailed error logging
        print(f"Email send failed to {to_email}: {e}")
        print(f"SMTP Config - Host: {SMTP_HOST}, Port: {SMTP_PORT}, User: {SMTP_USER}")
        import traceback
        traceback.print_exc()

def send_email_async(to_email: str, subject: str, body: str):
    threading.Thread(target=_send_email, args=(to_email, subject, body), daemon=True).start()

# --- Helpers ---
def safe_name(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_\- ]", "", s)
    return "_".join(s.strip().split())

def remove_student_data(enrollment):
    """Remove student data including photos and database records"""
    try:
        print(f"Starting removal process for enrollment: {enrollment}")
        db = get_db()
        
        # Get student name for photo deletion
        student_doc = db.students.find_one({"enrollment": str(enrollment)})
        if not student_doc:
            print(f"Student with enrollment {enrollment} not found in database")
            return False, "Student not found"
        
        student_name = student_doc.get("name", "")
        safe_n = safe_name(student_name)
        print(f"Found student: {student_name} (safe name: {safe_n})")
        
        # Remove training images
        image_pattern = f"{safe_n}.{enrollment}.*.jpg"
        image_files = glob.glob(os.path.join(TRAINING_IMAGE_DIR, image_pattern))
        print(f"Found {len(image_files)} training images to remove")
        
        for img_file in image_files:
            try:
                os.remove(img_file)
                print(f"Removed image: {img_file}")
            except Exception as e:
                print(f"Error removing image {img_file}: {e}")
        
        # Count records to be deleted
        attendance_count = db.attendance.count_documents({"enrollment": str(enrollment)})
        manual_count = db.manual_attendance.count_documents({"enrollment": str(enrollment)})
        print(f"Will delete {attendance_count} attendance records and {manual_count} manual attendance records")
        
        # Remove from database collections
        result_students = db.students.delete_one({"enrollment": str(enrollment)})
        result_attendance = db.attendance.delete_many({"enrollment": str(enrollment)})
        result_manual = db.manual_attendance.delete_many({"enrollment": str(enrollment)})
        
        print(f"Database deletion results - Students: {result_students.deleted_count}, Attendance: {result_attendance.deleted_count}, Manual: {result_manual.deleted_count}")
        
        # Retrain the model if images were removed
        if image_files:
            try:
                print("Starting model retraining...")
                recognizer = cv2.face.LBPHFaceRecognizer_create()
                detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
                faces, Id = getImagesAndLabels(TRAINING_IMAGE_DIR, detector)
                if len(faces) > 0:
                    recognizer.train(faces, np.array(Id))
                    trainer_path = os.path.join(TRAINING_LABEL_DIR, "Trainner.yml")
                    recognizer.save(trainer_path)
                    print(f"Model retrained successfully with {len(faces)} remaining faces")
                else:
                    print("No faces remaining for training - model file will be empty")
            except Exception as e:
                print(f"Error retraining model: {e}")
        
        summary = f"Student {student_name} (Enrollment: {enrollment}) removed successfully. Deleted {len(image_files)} images, {attendance_count} attendance records, and {manual_count} manual records."
        print(summary)
        return True, summary
        
    except Exception as e:
        error_msg = f"Error removing student: {e}"
        print(error_msg)
        import traceback
        traceback.print_exc()
        return False, error_msg

def getImagesAndLabels(path, detector):
    imagePaths = [os.path.join(path, f) for f in os.listdir(path) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
    faceSamples, Ids = [], []
    for imagePath in imagePaths:
        try:
            pilImage = Image.open(imagePath).convert('L')
            imageNp = np.array(pilImage, 'uint8')
            filename = os.path.split(imagePath)[-1]
            parts = filename.split('.')
            if len(parts) < 3:
                continue
            Id = int(parts[1])
            faces = detector.detectMultiScale(imageNp)
            for (x, y, w, h) in faces:
                faceSamples.append(imageNp[y:y+h, x:x+w])
                Ids.append(Id)
        except Exception as e:
            print(f"Error processing {imagePath}: {e}")
    return faceSamples, Ids

def run_in_background(task_id, target, *args, **kwargs):
    def wrapper():
        try:
            tasks[task_id] = "Running"
            target(*args, **kwargs)
            tasks[task_id] = "Completed"
        except Exception as e:
            tasks[task_id] = f"Error: {e}"
    threading.Thread(target=wrapper, daemon=True).start()

# --- Camera functions ---
def capture_images(enrollment, name, samples, email=None):
    safe_n = safe_name(name)
    cam = cv2.VideoCapture(0)
    if not cam.isOpened():
        raise Exception("Cannot open camera.")

    detector = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    sampleNum = 0
    start = time.time()
    timeout = max(10, samples // 2) + 10

    while sampleNum < samples and (time.time() - start) < timeout:
        ret, img = cam.read()
        if not ret:
            break
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = detector.detectMultiScale(gray, 1.3, 5)
        for (x, y, w, h) in faces:
            sampleNum += 1
            img_path = os.path.join(TRAINING_IMAGE_DIR, f"{safe_n}.{enrollment}.{sampleNum}.jpg")
            cv2.imwrite(img_path, gray[y:y+h, x:x+w])

    cam.release()
    ts = time.time()
    Date = datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d')
    Time = datetime.datetime.fromtimestamp(ts).strftime('%H:%M:%S')

    db = get_db()
    student_update = {"name": name, "date": Date, "time": Time}
    if email:
        student_update["email"] = email
    db.students.update_one(
        {"enrollment": str(enrollment)},
        {"$set": student_update},
        upsert=True
    )

def run_attendance(subject, duration):
    trainer_path = os.path.join(TRAINING_LABEL_DIR, "Trainner.yml")
    if not os.path.exists(trainer_path):
        raise Exception("Model not found.")

    db = get_db()
    students = list(db.students.find({}, {"_id": 0, "enrollment": 1, "name": 1, "email": 1}))

    df = pd.DataFrame(students)

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(trainer_path)
    faceCascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    cam = cv2.VideoCapture(0)
    if not cam.isOpened():
        raise Exception("Cannot open camera.")

    attendance = pd.DataFrame(columns=['Enrollment', 'Name', 'Date', 'Time'])
    start = time.time()
    while time.time() - start < duration:
        ret, im = cam.read()
        if not ret:
            break
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        faces = faceCascade.detectMultiScale(gray, 1.2, 5)
        for (x, y, w, h) in faces:
            Id, conf = recognizer.predict(gray[y:y+h, x:x+w])
            if conf < 70:
                try:
                    aa = df.loc[df['enrollment'] == str(Id)]['name'].values[0]
                    ts = time.time()
                    date = datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d')
                    timeStamp = datetime.datetime.fromtimestamp(ts).strftime('%H:%M:%S')
                    attendance.loc[len(attendance)] = [Id, aa, date, timeStamp]
                except Exception:
                    continue
    attendance = attendance.drop_duplicates(['Enrollment'], keep='first')

    db = get_db()
    for _, row in attendance.iterrows():
        enrollment_val = str(row['Enrollment'])
        name_val = str(row['Name'])
        date_val = str(row['Date'])
        time_val = str(row['Time'])
        db.attendance.insert_one({
            "enrollment": enrollment_val,
            "name": name_val,
            "subject": subject,
            "date": date_val,
            "time": time_val
        })
        # Notify student via email if available
        student_doc = db.students.find_one({"enrollment": enrollment_val}, {"_id": 0, "email": 1, "name": 1})
        if student_doc and student_doc.get("email"):
            email_to = student_doc.get("email")
            email_subject = f"Attendance Marked - {subject}"
            email_body = (
                f"Hello {name_val},\n\n"
                f"Your attendance has been marked for subject '{subject}'.\n"
                f"Date: {date_val}\nTime: {time_val}\n\n"
                f"Regards,\nFAMS"
            )
            send_email_async(email_to, email_subject, email_body)
    cam.release()

# --- Routes ---
@app.route("/")
def index():
    return render_template("index.html", page_class="index-page")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        enrollment = request.form.get("enrollment", "").strip()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        samples = int(request.form.get("samples") or 70)
        email_ok = (not email) or re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email)
        if not enrollment.isdigit() or not name or not email_ok:
            flash("Enrollment must be numeric, name required, and email must be valid if provided.")
            return redirect(url_for("register"))
        task_id = str(uuid.uuid4())
        run_in_background(task_id, capture_images, enrollment, name, samples, email)
        flash(f"Registration started. Check status at /status/{task_id}")
        return redirect(url_for("index"))
    return render_template("register.html", page_class="register-page")

@app.route("/train", methods=["GET", "POST"])
def train():
    if request.method == "POST":
        recognizer = cv2.face.LBPHFaceRecognizer_create()
        detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        try:
            faces, Id = getImagesAndLabels(TRAINING_IMAGE_DIR, detector)
            if len(faces) == 0:
                flash('No training images found.')
                return redirect(url_for("train"))
            recognizer.train(faces, np.array(Id))
            trainer_path = os.path.join(TRAINING_LABEL_DIR, "Trainner.yml")
            recognizer.save(trainer_path)
            flash("Model trained successfully.")
        except Exception as e:
            flash(f"Training error: {e}")
        return redirect(url_for("index"))
    return render_template("train.html", page_class="train-page")

@app.route("/auto_attendance", methods=["GET", "POST"])
def auto_attendance():
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        duration = int(request.form.get("duration") or 20)
        if not subject:
            flash("Subject required.")
            return redirect(url_for("auto_attendance"))
        task_id = str(uuid.uuid4())
        run_in_background(task_id, run_attendance, subject, duration)
        flash(f"Attendance started. Check status at /status/{task_id}")
        return redirect(url_for("index"))
    return render_template("auto_attendance.html", page_class="auto-attendance-page")

@app.route("/manual_attendance", methods=["GET", "POST"])
def manual_attendance():
    global _manual_memory
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        enrollment = request.form.get("enrollment", "").strip()
        student = request.form.get("student", "").strip()
        action = request.form.get("action")
        ts = time.time()
        Date = datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d')
        Time = datetime.datetime.fromtimestamp(ts).strftime('%H:%M:%S')
        if not subject:
            flash("Subject required.")
            return redirect(url_for("manual_attendance"))
        if action == "add":
            if not enrollment or not student:
                flash("Enrollment and student name required.")
            else:
                _manual_memory.append([enrollment, student, Date, Time, subject])
                flash("Row added.")
        elif action == "save":
            if not _manual_memory:
                flash("No rows to save.")
            else:
                db = get_db()
                for r in _manual_memory:
                    enrollment_val = str(r[0])
                    name_val = r[1]
                    date_val = r[2]
                    time_val = r[3]
                    subject_val = r[4]
                    db.manual_attendance.insert_one({
                        "enrollment": enrollment_val,
                        "name": name_val,
                        "date": date_val,
                        "time": time_val,
                        "subject": subject_val
                    })
                    # Email notification for manual entry
                    student_doc = db.students.find_one({"enrollment": enrollment_val}, {"_id": 0, "email": 1, "name": 1})
                    if student_doc and student_doc.get("email"):
                        email_subject = f"Attendance Marked (Manual) - {subject_val}"
                        email_body = (
                            f"Hello {name_val},\n\n"
                            f"Your attendance (manual entry) has been recorded for subject '{subject_val}'.\n"
                            f"Date: {date_val}\nTime: {time_val}\n\n"
                            f"Regards,\nFAMS"
                        )
                        send_email_async(student_doc.get("email"), email_subject, email_body)
                _manual_memory = []
                flash("Manual attendance saved to database.")
        return redirect(url_for("manual_attendance"))
    memory_display = [[r[0], r[1], r[2], r[3]] for r in _manual_memory]
    return render_template("manual_attendance.html", memory=memory_display, page_class="manual-page")

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if username == "admin" and password == "admin123":
            db = get_db()

            # Students
            students_docs = list(db.students.find({}, {"_id": 0, "enrollment": 1, "name": 1, "date": 1, "time": 1}))
            students = []
            for d in students_docs:
                # Count training images for this student
                safe_n = safe_name(d.get("name", ""))
                enrollment = d.get("enrollment", "")
                image_pattern = f"{safe_n}.{enrollment}.*.jpg"
                image_count = len(glob.glob(os.path.join(TRAINING_IMAGE_DIR, image_pattern)))
                
                students.append([
                    d.get("enrollment", ""), 
                    d.get("name", ""), 
                    d.get("date", ""), 
                    d.get("time", ""),
                    image_count
                ])

            # Auto Attendance
            auto_docs = list(db.attendance.find({}, {"_id": 0, "enrollment": 1, "name": 1, "subject": 1, "date": 1, "time": 1}).sort([("date", -1), ("time", -1)]))
            auto_attendance = [
                [d.get("enrollment", ""), d.get("name", ""), d.get("subject", ""), d.get("date", ""), d.get("time", "")]
                for d in auto_docs
            ]

            # Manual Attendance
            manual_docs = list(db.manual_attendance.find({}, {"_id": 0, "enrollment": 1, "name": 1, "subject": 1, "date": 1, "time": 1}).sort([("date", -1), ("time", -1)]))
            manual_attendance = [
                [d.get("enrollment", ""), d.get("name", ""), d.get("subject", ""), d.get("date", ""), d.get("time", "")]
                for d in manual_docs
            ]

            return render_template(
                "admin_dashboard.html",
                students=students,
                auto_attendance=auto_attendance,
                manual_attendance=manual_attendance,
                page_class="admin-page"
            )
        else:
            flash("Incorrect credentials.")
            return redirect(url_for("admin"))
    return render_template("admin.html", page_class="admin-page")

@app.route("/remove_student", methods=["POST"])
def remove_student():
    enrollment = request.form.get("enrollment", "").strip()
    if not enrollment:
        flash("Enrollment number is required.")
        return redirect(url_for("admin"))

    success, message = remove_student_data(enrollment)
    if success:
        flash(message)
    else:
        flash(f"Error removing student: {message}")
    return redirect(url_for("admin"))

@app.route("/test_email", methods=["GET", "POST"])
def test_email():
    if request.method == "POST":
        test_email = request.form.get("email", "").strip()
        if test_email:
            # Test email configuration
            if not _smtp_configured():
                flash("SMTP not configured. Check environment variables.")
                return redirect(url_for("test_email"))
            
            # Send test email
            subject = "FAMS Test Email"
            body = "This is a test email from FAMS system. If you receive this, email notifications are working!"
            
            try:
                send_email_async(test_email, subject, body)
                flash(f"Test email sent to {test_email}")
            except Exception as e:
                flash(f"Email failed: {e}")
        else:
            flash("Please enter an email address")
        return redirect(url_for("test_email"))
    
    # Show current SMTP configuration status
    smtp_status = {
        "SMTP_HOST": "✓" if SMTP_HOST else "✗",
        "SMTP_PORT": "✓" if SMTP_PORT else "✗", 
        "SMTP_USER": "✓" if SMTP_USER else "✗",
        "SMTP_PASS": "✓" if SMTP_PASS else "✗",
        "SMTP_FROM": "✓" if SMTP_FROM else "✗"
    }
    
    return render_template("test_email.html", smtp_status=smtp_status, page_class="test-email-page")

@app.route("/status/<task_id>")
def status(task_id):
    return tasks.get(task_id, "Unknown task")

if __name__ == "__main__":
    app.run(debug=True)
