"""
Email service module for FAMS (Face Attendance Management System)
Handles email notifications and SMTP operations
"""

import smtplib
import ssl
import threading
import logging
from email.message import EmailMessage
from typing import Optional
from config import (
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, 
    SMTP_FROM, SMTP_USE_SSL, SMTP_TIMEOUT, SMTP_DEBUG
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EmailService:
    """Handles email operations and SMTP functionality"""
    
    def __init__(self):
        self.host = SMTP_HOST
        self.port = SMTP_PORT
        self.user = SMTP_USER
        self.password = SMTP_PASS
        self.from_email = SMTP_FROM
        self.use_ssl = SMTP_USE_SSL
        self.timeout = SMTP_TIMEOUT
        self.debug_level = SMTP_DEBUG
    
    def is_configured(self) -> bool:
        """Check if SMTP is properly configured"""
        return bool(
            self.host and 
            self.port and 
            self.from_email and 
            (self.password is not None)
        )
    
    def send_email(self, to_email: str, subject: str, body: str) -> bool:
        """Send email synchronously"""
        if not self._validate_email_request(to_email):
            return False
        
        try:
            logger.info(f"Attempting to send email to: {to_email}")
            
            # Create email message
            msg = EmailMessage()
            msg["From"] = self.from_email
            msg["To"] = to_email
            msg["Subject"] = subject
            msg.set_content(body)
            
            # Send email based on configuration
            if self._send_with_ssl(msg):
                logger.info(f"Email sent successfully to {to_email}")
                return True
            else:
                logger.error(f"Failed to send email to {to_email}")
                return False
                
        except Exception as e:
            logger.error(f"Email send failed to {to_email}: {e}")
            return False
    
    def send_email_async(self, to_email: str, subject: str, body: str):
        """Send email asynchronously in a separate thread"""
        threading.Thread(
            target=self.send_email, 
            args=(to_email, subject, body), 
            daemon=True
        ).start()
    
    def _validate_email_request(self, to_email: str) -> bool:
        """Validate email request parameters"""
        if not self.is_configured():
            logger.warning("SMTP not configured - skipping email")
            return False
        
        if not to_email:
            logger.warning("No email address provided - skipping email")
            return False
        
        return True
    
    def _send_with_ssl(self, msg: EmailMessage) -> bool:
        """Send email using SSL/TLS"""
        try:
            logger.info(f"Connecting to SMTP server: {self.host}:{self.port} (SSL={self.use_ssl})")
            
            context = ssl.create_default_context()
            
            if self.use_ssl or int(self.port) == 465:
                # Use SMTP_SSL for port 465 or when SSL is explicitly enabled
                with smtplib.SMTP_SSL(
                    self.host, 
                    int(self.port), 
                    timeout=self.timeout, 
                    context=context
                ) as server:
                    server.set_debuglevel(self.debug_level)
                    if self.user:
                        logger.info(f"Logging in as: {self.user}")
                        server.login(self.user, self.password)
                    logger.info("Sending message...")
                    server.send_message(msg)
            else:
                # Use regular SMTP with STARTTLS
                with smtplib.SMTP(
                    self.host, 
                    int(self.port), 
                    timeout=self.timeout
                ) as server:
                    server.set_debuglevel(self.debug_level)
                    logger.info("Starting TLS...")
                    server.starttls(context=context)
                    if self.user:
                        logger.info(f"Logging in as: {self.user}")
                        server.login(self.user, self.password)
                    logger.info("Sending message...")
                    server.send_message(msg)
            
            return True
            
        except Exception as e:
            logger.error(f"SMTP error: {e}")
            return False
    
    def test_connection(self) -> dict:
        """Test SMTP connection and return status"""
        if not self.is_configured():
            return {
                "status": "not_configured",
                "message": "SMTP not configured",
                "details": {}
            }
        
        try:
            context = ssl.create_default_context()
            
            if self.use_ssl or int(self.port) == 465:
                with smtplib.SMTP_SSL(
                    self.host, 
                    int(self.port), 
                    timeout=self.timeout, 
                    context=context
                ) as server:
                    if self.user:
                        server.login(self.user, self.password)
            else:
                with smtplib.SMTP(
                    self.host, 
                    int(self.port), 
                    timeout=self.timeout
                ) as server:
                    server.starttls(context=context)
                    if self.user:
                        server.login(self.user, self.password)
            
            return {
                "status": "success",
                "message": "SMTP connection successful",
                "details": {
                    "host": self.host,
                    "port": self.port,
                    "user": self.user,
                    "ssl": self.use_ssl
                }
            }
            
        except Exception as e:
            return {
                "status": "error",
                "message": f"SMTP connection failed: {str(e)}",
                "details": {
                    "host": self.host,
                    "port": self.port,
                    "user": self.user,
                    "ssl": self.use_ssl,
                    "error": str(e)
                }
            }
    
    def get_config_info(self) -> dict:
        """Get SMTP configuration information"""
        return {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "from_email": self.from_email,
            "use_ssl": self.use_ssl,
            "timeout": self.timeout,
            "debug_level": self.debug_level,
            "configured": self.is_configured()
        }

class EmailTemplates:
    """Email templates for common notifications"""
    
    @staticmethod
    def attendance_marked(name: str, subject: str, date: str, time: str) -> tuple:
        """Template for attendance marked notification"""
        subject_line = f"Attendance Marked - {subject}"
        body = f"""Hello {name},

Your attendance has been marked for subject '{subject}'.
Date: {date}
Time: {time}

Regards,
FAMS (Face Attendance Management System)"""
        
        return subject_line, body
    
    @staticmethod
    def manual_attendance_marked(name: str, subject: str, date: str, time: str) -> tuple:
        """Template for manual attendance marked notification"""
        subject_line = f"Attendance Marked (Manual) - {subject}"
        body = f"""Hello {name},

Your attendance (manual entry) has been recorded for subject '{subject}'.
Date: {date}
Time: {time}

Regards,
FAMS (Face Attendance Management System)"""
        
        return subject_line, body
    
    @staticmethod
    def test_email() -> tuple:
        """Template for test email"""
        subject_line = "FAMS Test Email"
        body = """This is a test email from FAMS system. 

If you receive this, email notifications are working correctly!

Regards,
FAMS (Face Attendance Management System)"""
        
        return subject_line, body
    
    @staticmethod
    def student_removed(name: str, enrollment: str) -> tuple:
        """Template for student removal notification (if needed)"""
        subject_line = f"Student Account Removed - {name}"
        body = f"""Hello {name},

Your student account (Enrollment: {enrollment}) has been removed from the FAMS system.

If this was done in error, please contact your administrator immediately.

Regards,
FAMS (Face Attendance Management System)"""
        
        return subject_line, body

# Global email service instance
email_service = EmailService()

# Backward compatibility functions
def _smtp_configured() -> bool:
    """Check if SMTP is configured (for backward compatibility)"""
    return email_service.is_configured()

def _send_email(to_email: str, subject: str, body: str):
    """Send email (for backward compatibility)"""
    return email_service.send_email(to_email, subject, body)

def send_email_async(to_email: str, subject: str, body: str):
    """Send email asynchronously (for backward compatibility)"""
    email_service.send_email_async(to_email, subject, body) 