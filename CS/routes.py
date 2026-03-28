"""
Routes module for FAMS (Face Attendance Management System)
Organizes all Flask routes and endpoint handlers
"""

import time
import datetime
import threading
import uuid
import re
from flask import render_template, request, redirect, url_for, flash
from database import get_db, StudentManager, AttendanceManager
from student_manager import StudentManagementService
from face_recognition_service import FaceRecognitionService
from email_service import EmailService, EmailTemplates
from config import DEFAULT_TRAINING_SAMPLES, DEFAULT_ATTENDANCE_DURATION

# Global variables for manual attendance
_manual_memory = []
tasks = {}

# Create service instances
face_service = FaceRecognitionService()
email_service = EmailService()

def run_in_background(task_id, target, *args, **kwargs):
    """Run a function in background thread"""
    def wrapper():
        try:
            tasks[task_id] = "Running"
            target(*args, **kwargs)
            tasks[task_id] = "Completed"
        except Exception as e:
            tasks[task_id] = f"Error: {e}"
    
    threading.Thread(target=wrapper, daemon=True).start()

# Route handlers
def index():
    """Home page route"""
    return render_template("index.html", page_class="index-page")

def register():
    """Student registration route"""
    if request.method == "POST":
        enrollment = request.form.get("enrollment", "").strip()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        samples = int(request.form.get("samples") or DEFAULT_TRAINING_SAMPLES)
        
        # Validate input
        email_ok = (not email) or re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email)
        if not enrollment.isdigit() or not name or not email_ok:
            flash("Enrollment must be numeric, name required, and email must be valid if provided.")
            return redirect(url_for("register"))
        
        # Start registration in background
        task_id = str(uuid.uuid4())
        run_in_background(task_id, _register_student_background, enrollment, name, samples, email)
        
        flash(f"Registration started. Check status at /status/{task_id}")
        return redirect(url_for("index"))
    
    return render_template("register.html", page_class="register-page")

def _register_student_background(enrollment, name, samples, email):
    """Background registration process"""
    try:
        db = get_db()
        service = StudentManagementService(db)
        
        result = service.register_student(enrollment, name, email, samples)
        
        if result["success"]:
            # Send welcome email if configured
            if email and email_service.is_configured():
                try:
                    subject = f"Welcome to FAMS - {name}"
                    body = f"""Hello {name},

Welcome to the Face Attendance Management System (FAMS)!

Your registration has been completed successfully.
Enrollment: {enrollment}
Training Images: {result['images_captured']}

You can now use the system for attendance marking.

Regards,
FAMS Team"""
                    
                    email_service.send_email_async(email, subject, body)
                except Exception as e:
                    print(f"Failed to send welcome email: {e}")
        else:
            print(f"Registration failed: {result.get('error', 'Unknown error')}")
            
    except Exception as e:
        print(f"Background registration error: {e}")

def train():
    """Model training route"""
    if request.method == "POST":
        try:
            result = face_service.train_model()
            
            if result["success"]:
                flash(f"Model trained successfully with {result['faces_count']} faces.")
            else:
                flash(f"Training error: {result.get('error', 'Unknown error')}")
                
        except Exception as e:
            flash(f"Training error: {e}")
        
        return redirect(url_for("index"))
    
    return render_template("train.html", page_class="train-page")

def auto_attendance():
    """Automatic attendance route"""
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        duration = int(request.form.get("duration") or DEFAULT_ATTENDANCE_DURATION)
        
        if not subject:
            flash("Subject required.")
            return redirect(url_for("auto_attendance"))
        
        # Start attendance in background
        task_id = str(uuid.uuid4())
        run_in_background(task_id, _run_auto_attendance_background, subject, duration)
        
        flash(f"Attendance started. Check status at /status/{task_id}")
        return redirect(url_for("index"))
    
    return render_template("auto_attendance.html", page_class="auto-attendance-page")

def _run_auto_attendance_background(subject, duration):
    """Background automatic attendance process"""
    try:
        # Run face recognition
        result = face_service.run_attendance_recognition(subject, duration)
        
        if result["success"]:
            # Save attendance records to database
            db = get_db()
            attendance_manager = AttendanceManager(db)
            student_manager = StudentManager(db)
            
            for record in result["attendance_records"]:
                enrollment = record["enrollment"]
                
                # Get student name
                student = student_manager.get_student(str(enrollment))
                if student:
                    name = student.get("name", "")
                    
                    # Save attendance
                    attendance_manager.add_auto_attendance(
                        enrollment=str(enrollment),
                        name=name,
                        subject=subject,
                        date=record["date"],
                        time=record["time"]
                    )
                    
                    # Send email notification
                    student_email = student.get("email")
                    if student_email and email_service.is_configured():
                        try:
                            subject_line, body = EmailTemplates.attendance_marked(
                                name, subject, record["date"], record["time"]
                            )
                            email_service.send_email_async(student_email, subject_line, body)
                        except Exception as e:
                            print(f"Failed to send attendance email: {e}")
            
            print(f"Auto attendance completed. {len(result['attendance_records'])} students marked.")
        else:
            print(f"Auto attendance failed: {result.get('error', 'Unknown error')}")
            
    except Exception as e:
        print(f"Background auto attendance error: {e}")

def manual_attendance():
    """Manual attendance route"""
    global _manual_memory
    
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        enrollment = request.form.get("enrollment", "").strip()
        student = request.form.get("student", "").strip()
        action = request.form.get("action")
        
        if not subject:
            flash("Subject required.")
            return redirect(url_for("manual_attendance"))
        
        if action == "add":
            if not enrollment or not student:
                flash("Enrollment and student name required.")
            else:
                timestamp = time.time()
                date = datetime.datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d')
                time_str = datetime.datetime.fromtimestamp(timestamp).strftime('%H:%M:%S')
                
                _manual_memory.append([enrollment, student, date, time_str, subject])
                flash("Row added.")
                
        elif action == "save":
            if not _manual_memory:
                flash("No rows to save.")
            else:
                # Save to database
                db = get_db()
                attendance_manager = AttendanceManager(db)
                student_manager = StudentManager(db)
                
                for record in _manual_memory:
                    enrollment_val, name_val, date_val, time_val, subject_val = record
                    
                    # Save attendance
                    attendance_manager.add_manual_attendance(
                        enrollment=enrollment_val,
                        name=name_val,
                        subject=subject_val,
                        date=date_val,
                        time=time_val
                    )
                    
                    # Send email notification
                    student_doc = student_manager.get_student(enrollment_val)
                    if student_doc and student_doc.get("email"):
                        try:
                            subject_line, body = EmailTemplates.manual_attendance_marked(
                                name_val, subject_val, date_val, time_val
                            )
                            email_service.send_email_async(student_doc["email"], subject_line, body)
                        except Exception as e:
                            print(f"Failed to send manual attendance email: {e}")
                
                _manual_memory = []
                flash("Manual attendance saved to database.")
        
        return redirect(url_for("manual_attendance"))
    
    memory_display = [[r[0], r[1], r[2], r[3]] for r in _manual_memory]
    return render_template("manual_attendance.html", memory=memory_display, page_class="manual-page")

def admin():
    """Admin dashboard route"""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        
        if username == "admin" and password == "admin123":
            db = get_db()
            service = StudentManagementService(db)
            attendance_manager = AttendanceManager(db)
            
            # Get students with stats
            students_result = service.get_all_students_with_stats()
            students = []
            
            if students_result["success"]:
                for student in students_result["students"]:
                    students.append([
                        student["enrollment"],
                        student["name"],
                        student["date"],
                        student["time"],
                        student["training_images"]
                    ])
            
            # Get attendance records
            auto_attendance = attendance_manager.get_auto_attendance()
            manual_attendance = attendance_manager.get_manual_attendance()
            
            # Format attendance data
            auto_formatted = []
            for record in auto_attendance:
                auto_formatted.append([
                    record.get("enrollment", ""),
                    record.get("name", ""),
                    record.get("subject", ""),
                    record.get("date", ""),
                    record.get("time", "")
                ])
            
            manual_formatted = []
            for record in manual_attendance:
                manual_formatted.append([
                    record.get("enrollment", ""),
                    record.get("name", ""),
                    record.get("subject", ""),
                    record.get("date", ""),
                    record.get("time", "")
                ])
            
            return render_template(
                "admin_dashboard.html",
                students=students,
                auto_attendance=auto_formatted,
                manual_attendance=manual_formatted,
                page_class="admin-page"
            )
        else:
            flash("Incorrect credentials.")
            return redirect(url_for("admin"))
    
    return render_template("admin.html", page_class="admin-page")

def remove_student():
    """Student removal route"""
    enrollment = request.form.get("enrollment", "").strip()
    
    if not enrollment:
        flash("Enrollment number is required.")
        return redirect(url_for("admin"))
    
    try:
        db = get_db()
        service = StudentManagementService(db)
        
        result = service.remove_student(enrollment)
        
        if result["success"]:
            flash(result["message"])
        else:
            flash(f"Error removing student: {result.get('error', 'Unknown error')}")
            
    except Exception as e:
        flash(f"Error removing student: {e}")
    
    return redirect(url_for("admin"))

def test_email():
    """Email testing route"""
    if request.method == "POST":
        test_email_addr = request.form.get("email", "").strip()
        
        if test_email_addr:
            if not email_service.is_configured():
                flash("SMTP not configured. Check environment variables.")
                return redirect(url_for("test_email"))
            
            # Send test email
            subject, body = EmailTemplates.test_email()
            
            try:
                email_service.send_email_async(test_email_addr, subject, body)
                flash(f"Test email sent to {test_email_addr}")
            except Exception as e:
                flash(f"Email failed: {e}")
        else:
            flash("Please enter an email address")
        
        return redirect(url_for("test_email"))
    
    # Show SMTP configuration status
    smtp_config = email_service.get_config_info()
    smtp_status = {
        "SMTP_HOST": "✓" if smtp_config["host"] else "✗",
        "SMTP_PORT": "✓" if smtp_config["port"] else "✗",
        "SMTP_USER": "✓" if smtp_config["user"] else "✗",
        "SMTP_PASS": "✓" if smtp_config["password"] else "✗",
        "SMTP_FROM": "✓" if smtp_config["from_email"] else "✗"
    }
    
    return render_template("test_email.html", smtp_status=smtp_status, page_class="test-email-page")

def status(task_id):
    """Task status route"""
    return tasks.get(task_id, "Unknown task")

def test_camera():
    """Test camera access route"""
    try:
        result = face_service.test_camera_access()
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}

def system_info():
    """System information route"""
    try:
        result = face_service.get_system_info()
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}

# Route registration function
def register_routes(app):
    """Register all routes with the Flask app"""
    app.add_url_rule("/", "index", index)
    app.add_url_rule("/register", "register", register, methods=["GET", "POST"])
    app.add_url_rule("/train", "train", train, methods=["GET", "POST"])
    app.add_url_rule("/auto_attendance", "auto_attendance", auto_attendance, methods=["GET", "POST"])
    app.add_url_rule("/manual_attendance", "manual_attendance", manual_attendance, methods=["GET", "POST"])
    app.add_url_rule("/admin", "admin", admin, methods=["GET", "POST"])
    app.add_url_rule("/remove_student", "remove_student", remove_student, methods=["POST"])
    app.add_url_rule("/test_email", "test_email", test_email, methods=["GET", "POST"])
    app.add_url_rule("/status/<task_id>", "status", status)
    app.add_url_rule("/test_camera", "test_camera", test_camera)
    app.add_url_rule("/system_info", "system_info", system_info) 