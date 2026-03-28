"""
Database module for FAMS (Face Attendance Management System)
Handles MongoDB operations and database connections
"""

from pymongo import MongoClient
from typing import List, Dict, Any, Optional
import logging
from config import MONGO_URI, MONGO_DB_NAME

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManager:
    """Manages database connections and operations"""
    
    def __init__(self):
        self.client = None
        self.db = None
        self._connect()
    
    def _connect(self):
        """Establish database connection"""
        try:
            self.client = MongoClient(MONGO_URI)
            self.db = self.client[MONGO_DB_NAME]
            # Test connection
            self.client.admin.command('ping')
            logger.info(f"Connected to MongoDB: {MONGO_DB_NAME}")
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
    
    def get_db(self):
        """Get database instance"""
        return self.db
    
    def close(self):
        """Close database connection"""
        if self.client:
            self.client.close()
            logger.info("Database connection closed")

class StudentManager:
    """Manages student-related database operations"""
    
    def __init__(self, db):
        self.db = db
        self.collection = db.students
    
    def add_student(self, enrollment: str, name: str, email: str = None, 
                    date: str = None, time: str = None) -> bool:
        """Add a new student to the database"""
        try:
            student_data = {
                "enrollment": str(enrollment),
                "name": name,
                "email": email,
                "date": date,
                "time": time
            }
            
            # Remove None values
            student_data = {k: v for k, v in student_data.items() if v is not None}
            
            result = self.collection.update_one(
                {"enrollment": str(enrollment)},
                {"$set": student_data},
                upsert=True
            )
            
            logger.info(f"Student {name} (Enrollment: {enrollment}) added/updated")
            return True
            
        except Exception as e:
            logger.error(f"Error adding student {enrollment}: {e}")
            return False
    
    def get_student(self, enrollment: str) -> Optional[Dict[str, Any]]:
        """Get student by enrollment number"""
        try:
            return self.collection.find_one({"enrollment": str(enrollment)})
        except Exception as e:
            logger.error(f"Error getting student {enrollment}: {e}")
            return None
    
    def get_all_students(self) -> List[Dict[str, Any]]:
        """Get all students"""
        try:
            return list(self.collection.find({}, {"_id": 0}))
        except Exception as e:
            logger.error(f"Error getting all students: {e}")
            return []
    
    def remove_student(self, enrollment: str) -> bool:
        """Remove student from database"""
        try:
            result = self.collection.delete_one({"enrollment": str(enrollment)})
            if result.deleted_count > 0:
                logger.info(f"Student {enrollment} removed from database")
                return True
            else:
                logger.warning(f"Student {enrollment} not found in database")
                return False
        except Exception as e:
            logger.error(f"Error removing student {enrollment}: {e}")
            return False
    
    def update_student(self, enrollment: str, update_data: Dict[str, Any]) -> bool:
        """Update student information"""
        try:
            result = self.collection.update_one(
                {"enrollment": str(enrollment)},
                {"$set": update_data}
            )
            
            if result.modified_count > 0:
                logger.info(f"Student {enrollment} updated")
                return True
            else:
                logger.warning(f"Student {enrollment} not found or no changes made")
                return False
                
        except Exception as e:
            logger.error(f"Error updating student {enrollment}: {e}")
            return False

class AttendanceManager:
    """Manages attendance-related database operations"""
    
    def __init__(self, db):
        self.db = db
        self.auto_collection = db.attendance
        self.manual_collection = db.manual_attendance
    
    def add_auto_attendance(self, enrollment: str, name: str, subject: str, 
                           date: str, time: str) -> bool:
        """Add automatic attendance record"""
        try:
            attendance_data = {
                "enrollment": str(enrollment),
                "name": name,
                "subject": subject,
                "date": date,
                "time": time
            }
            
            result = self.auto_collection.insert_one(attendance_data)
            logger.info(f"Auto attendance added for {name} ({enrollment}) - {subject}")
            return True
            
        except Exception as e:
            logger.error(f"Error adding auto attendance for {enrollment}: {e}")
            return False
    
    def add_manual_attendance(self, enrollment: str, name: str, subject: str,
                             date: str, time: str) -> bool:
        """Add manual attendance record"""
        try:
            attendance_data = {
                "enrollment": str(enrollment),
                "name": name,
                "subject": subject,
                "date": date,
                "time": time
            }
            
            result = self.manual_collection.insert_one(attendance_data)
            logger.info(f"Manual attendance added for {name} ({enrollment}) - {subject}")
            return True
            
        except Exception as e:
            logger.error(f"Error adding manual attendance for {enrollment}: {e}")
            return False
    
    def get_auto_attendance(self, limit: int = None) -> List[Dict[str, Any]]:
        """Get automatic attendance records"""
        try:
            query = self.auto_collection.find({}, {"_id": 0}).sort([("date", -1), ("time", -1)])
            if limit:
                query = query.limit(limit)
            return list(query)
        except Exception as e:
            logger.error(f"Error getting auto attendance: {e}")
            return []
    
    def get_manual_attendance(self, limit: int = None) -> List[Dict[str, Any]]:
        """Get manual attendance records"""
        try:
            query = self.manual_collection.find({}, {"_id": 0}).sort([("date", -1), ("time", -1)])
            if limit:
                query = query.limit(limit)
            return list(query)
        except Exception as e:
            logger.error(f"Error getting manual attendance: {e}")
            return []
    
    def remove_student_attendance(self, enrollment: str) -> Dict[str, int]:
        """Remove all attendance records for a student"""
        try:
            auto_result = self.auto_collection.delete_many({"enrollment": str(enrollment)})
            manual_result = self.manual_collection.delete_many({"enrollment": str(enrollment)})
            
            total_removed = auto_result.deleted_count + manual_result.deleted_count
            logger.info(f"Removed {total_removed} attendance records for student {enrollment}")
            
            return {
                "auto_attendance": auto_result.deleted_count,
                "manual_attendance": manual_result.deleted_count,
                "total": total_removed
            }
            
        except Exception as e:
            logger.error(f"Error removing attendance for student {enrollment}: {e}")
            return {"auto_attendance": 0, "manual_attendance": 0, "total": 0}
    
    def get_attendance_by_student(self, enrollment: str) -> Dict[str, List]:
        """Get all attendance records for a specific student"""
        try:
            auto_records = list(self.auto_collection.find(
                {"enrollment": str(enrollment)}, {"_id": 0}
            ).sort([("date", -1), ("time", -1)]))
            
            manual_records = list(self.manual_collection.find(
                {"enrollment": str(enrollment)}, {"_id": 0}
            ).sort([("date", -1), ("time", -1)]))
            
            return {
                "auto_attendance": auto_records,
                "manual_attendance": manual_records,
                "total_records": len(auto_records) + len(manual_records)
            }
            
        except Exception as e:
            logger.error(f"Error getting attendance for student {enrollment}: {e}")
            return {"auto_attendance": [], "manual_attendance": [], "total_records": 0}

# Global database manager instance
db_manager = None

def get_db():
    """Get database instance (for backward compatibility)"""
    global db_manager
    if db_manager is None:
        db_manager = DatabaseManager()
    return db_manager.get_db()

def close_db():
    """Close database connection"""
    global db_manager
    if db_manager:
        db_manager.close()
        db_manager = None 