# Create this as test_email.py in your CS directory

import smtplib
import ssl
from email.message import EmailMessage

# Your Gmail settings
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USER = "sanjayk91940@gmail.com"
SMTP_PASS = "jqbc eqee witg otkj"  # Your app password
SMTP_FROM = "sanjayk91940@gmail.com"

def test_email():
    to_email = input("Enter test email address: ")
    
    try:
        print("Creating email message...")
        msg = EmailMessage()
        msg["From"] = SMTP_FROM
        msg["To"] = to_email
        msg["Subject"] = "FAMS Test Email"
        msg.set_content("This is a test email from FAMS system!")

        print(f"Connecting to {SMTP_HOST}:{SMTP_PORT}...")
        context = ssl.create_default_context()
        
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.set_debuglevel(1)  # Enable debug output
            print("Starting TLS...")
            server.starttls(context=context)
            print(f"Logging in as {SMTP_USER}...")
            server.login(SMTP_USER, SMTP_PASS)
            print("Sending message...")
            server.send_message(msg)
            print(f"✅ Email sent successfully to {to_email}!")
            
    except Exception as e:
        print(f"❌ Email failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_email()