"""
Student management module for FAMS (Face Attendance Management System)
Handles student operations including registration, removal, and data cleanup
"""

import os
import time
import datetime
import logging
import glob
from typing import Dict, Any, Optional, Tuple
from pathlib import Path
from config import TRAINING_IMAGE_DIR
from database import StudentManager, AttendanceManager
# Import classes, not instances
from face_recognition_service import FaceRecognitionService
from email_service import EmailService, EmailTemplates

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class StudentManagementService:
    """Handles student management operations"""
    
    def __init__(self, db):
        self.student_manager = StudentManager(db)
        self.attendance_manager = AttendanceManager(db)
        self.face_service = FaceRecognitionService()
        self.email_service = EmailService()
    
    def register_student(self, enrollment: str, name: str, email: str = None, 
                        samples: int = 70) -> dict:
        """Register a new student with face capture"""
        try:
            logger.info(f"Starting student registration: {name} (Enrollment: {enrollment})")
            
            # Validate input
            if not enrollment or not name:
                return {
                    "success": False,
                    "error": "Enrollment and name are required"
                }
            
            if not enrollment.isdigit():
                return {
                    "success": False,
                    "error": "Enrollment must be numeric"
                }
            
            # Capture training images
            capture_result = self.face_service.capture_training_images(enrollment, name, samples)
            
            if not capture_result["success"]:
                return {
                    "success": False,
                    "error": f"Image capture failed: {capture_result.get('error', 'Unknown error')}"
                }
            
            # Add student to database
            timestamp = time.time()
            date = datetime.datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d')
            time_str = datetime.datetime.fromtimestamp(timestamp).strftime('%H:%M:%S')
            
            db_success = self.student_manager.add_student(
                enrollment=enrollment,
                name=name,
                email=email,
                date=date,
                time=time_str
            )
            
            if not db_success:
                return {
                    "success": False,
                    "error": "Failed to add student to database"
                }
            
            # Train the model with new images
            train_result = self.face_service.train_model()
            
            logger.info(f"Student {name} registered successfully")
            return {
                "success": True,
                "student_name": name,
                "enrollment": enrollment,
                "images_captured": capture_result["images_captured"],
                "model_trained": train_result["success"],
                "email": email
            }
            
        except Exception as e:
            logger.error(f"Error registering student {enrollment}: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def remove_student(self, enrollment: str) -> dict:
        """Remove student and all associated data"""
        try:
            logger.info(f"Starting removal process for enrollment: {enrollment}")
            
            # Get student information
            student = self.student_manager.get_student(enrollment)
            if not student:
                return {
                    "success": False,
                    "error": "Student not found"
                }
            
            student_name = student.get("name", "")
            student_email = student.get("email")
            
            logger.info(f"Found student: {student_name} (Enrollment: {enrollment})")
            
            # Remove training images
            cleanup_result = self.face_service.cleanup_student_images(enrollment, student_name)
            
            if not cleanup_result["success"]:
                logger.warning(f"Image cleanup failed: {cleanup_result.get('error', 'Unknown error')}")
            
            # Remove attendance records
            attendance_removal = self.attendance_manager.remove_student_attendance(enrollment)
            
            # Remove student from database
            student_removal = self.student_manager.remove_student(enrollment)
            
            if not student_removal:
                return {
                    "success": False,
                    "error": "Failed to remove student from database"
                }
            
            # Send notification email if configured
            if student_email and self.email_service.is_configured():
                try:
                    subject, body = EmailTemplates.student_removed(student_name, enrollment)
                    self.email_service.send_email_async(student_email, subject, body)
                    logger.info(f"Removal notification sent to {student_email}")
                except Exception as e:
                    logger.warning(f"Failed to send removal notification: {e}")
            
            # Prepare summary
            summary = {
                "student_name": student_name,
                "enrollment": enrollment,
                "images_removed": cleanup_result.get("images_removed", 0),
                "attendance_records_removed": attendance_removal.get("total", 0),
                "model_retrained": cleanup_result.get("model_retrained", False),
                "notification_sent": bool(student_email and self.email_service.is_configured())
            }
            
            logger.info(f"Student {student_name} (Enrollment: {enrollment}) removed successfully")
            return {
                "success": True,
                "message": f"Student {student_name} (Enrollment: {enrollment}) removed successfully",
                "summary": summary
            }
            
        except Exception as e:
            logger.error(f"Error removing student {enrollment}: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def get_student_info(self, enrollment: str) -> dict:
        """Get comprehensive student information"""
        try:
            # Get basic student info
            student = self.student_manager.get_student(enrollment)
            if not student:
                return {
                    "success": False,
                    "error": "Student not found"
                }
            
            # Get attendance records
            attendance_info = self.attendance_manager.get_attendance_by_student(enrollment)
            
            # Count training images
            image_count = self._count_training_images(enrollment, student.get("name", ""))
            
            return {
                "success": True,
                "student": student,
                "attendance": attendance_info,
                "training_images": image_count
            }
            
        except Exception as e:
            logger.error(f"Error getting student info for {enrollment}: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def get_all_students_with_stats(self) -> dict:
        """Get all students with their statistics"""
        try:
            students = self.student_manager.get_all_students()
            students_with_stats = []
            
            for student in students:
                enrollment = student.get("enrollment", "")
                name = student.get("name", "")
                
                # Count training images
                image_count = self._count_training_images(enrollment, name)
                
                # Count attendance records
                attendance_info = self.attendance_manager.get_attendance_by_student(enrollment)
                
                student_stats = {
                    "enrollment": enrollment,
                    "name": name,
                    "date": student.get("date", ""),
                    "time": student.get("time", ""),
                    "email": student.get("email", ""),
                    "training_images": image_count,
                    "total_attendance": attendance_info.get("total_records", 0),
                    "auto_attendance": len(attendance_info.get("auto_attendance", [])),
                    "manual_attendance": len(attendance_info.get("manual_attendance", []))
                }
                
                students_with_stats.append(student_stats)
            
            return {
                "success": True,
                "students": students_with_stats,
                "total_count": len(students_with_stats)
            }
            
        except Exception as e:
            logger.error(f"Error getting students with stats: {e}")
            return {
                "success": False,
                "error": str(e),
                "students": [],
                "total_count": 0
            }
    
    def update_student(self, enrollment: str, update_data: Dict[str, Any]) -> dict:
        """Update student information"""
        try:
            success = self.student_manager.update_student(enrollment, update_data)
            
            if success:
                logger.info(f"Student {enrollment} updated successfully")
                return {
                    "success": True,
                    "message": "Student updated successfully"
                }
            else:
                return {
                    "success": False,
                    "error": "Student not found or no changes made"
                }
                
        except Exception as e:
            logger.error(f"Error updating student {enrollment}: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def search_students(self, query: str) -> dict:
        """Search students by name or enrollment"""
        try:
            if not query:
                return self.get_all_students_with_stats()
            
            students = self.student_manager.get_all_students()
            filtered_students = []
            
            query_lower = query.lower()
            
            for student in students:
                name = student.get("name", "").lower()
                enrollment = student.get("enrollment", "").lower()
                
                if query_lower in name or query_lower in enrollment:
                    # Count training images
                    image_count = self._count_training_images(
                        student.get("enrollment", ""), 
                        student.get("name", "")
                    )
                    
                    # Count attendance records
                    attendance_info = self.attendance_manager.get_attendance_by_student(
                        student.get("enrollment", "")
                    )
                    
                    student_stats = {
                        "enrollment": student.get("enrollment", ""),
                        "name": student.get("name", ""),
                        "date": student.get("date", ""),
                        "time": student.get("time", ""),
                        "email": student.get("email", ""),
                        "training_images": image_count,
                        "total_attendance": attendance_info.get("total_records", 0)
                    }
                    
                    filtered_students.append(student_stats)
            
            return {
                "success": True,
                "students": filtered_students,
                "total_count": len(filtered_students),
                "query": query
            }
            
        except Exception as e:
            logger.error(f"Error searching students: {e}")
            return {
                "success": False,
                "error": str(e),
                "students": [],
                "total_count": 0
            }
    
    def _count_training_images(self, enrollment: str, name: str) -> int:
        """Count training images for a student"""
        try:
            if not name:
                return 0
            
            # Create safe name for pattern matching
            safe_name = self._create_safe_name(name)
            image_pattern = f"{safe_name}.{enrollment}.*.jpg"
            
            # Count matching images
            image_files = glob.glob(os.path.join(TRAINING_IMAGE_DIR, image_pattern))
            return len(image_files)
            
        except Exception as e:
            logger.error(f"Error counting training images for {enrollment}: {e}")
            return 0
    
    def _create_safe_name(self, name: str) -> str:
        """Create a safe filename from student name"""
        import re
        safe_name = re.sub(r"[^A-Za-z0-9_\- ]", "", name)
        return "_".join(safe_name.strip().split())
    
    def get_system_stats(self) -> dict:
        """Get overall system statistics"""
        try:
            students = self.student_manager.get_all_students()
            
            total_images = 0
            total_attendance = 0
            
            for student in students:
                enrollment = student.get("enrollment", "")
                name = student.get("name", "")
                
                # Count images
                image_count = self._count_training_images(enrollment, name)
                total_images += image_count
                
                # Count attendance
                attendance_info = self.attendance_manager.get_attendance_by_student(enrollment)
                total_attendance += attendance_info.get("total_records", 0)
            
            return {
                "success": True,
                "total_students": len(students),
                "total_training_images": total_images,
                "total_attendance_records": total_attendance,
                "average_images_per_student": total_images / len(students) if students else 0,
                "average_attendance_per_student": total_attendance / len(students) if students else 0
            }
            
        except Exception as e:
            logger.error(f"Error getting system stats: {e}")
            return {
                "success": False,
                "error": str(e)
            }

# Backward compatibility functions
def remove_student_data(enrollment):
    """Remove student data (for backward compatibility)"""
    from database import get_db
    db = get_db()
    service = StudentManagementService(db)
    result = service.remove_student(enrollment)
    
    if result["success"]:
        return True, result["message"]
    else:
        return False, result["error"]

def safe_name(s: str) -> str:
    """Create safe filename (for backward compatibility)"""
    import re
    s = re.sub(r"[^A-Za-z0-9_\- ]", "", s)
    return "_".join(s.strip().split()) 