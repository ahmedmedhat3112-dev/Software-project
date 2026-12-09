
import os
import smtplib
import ssl
import threading
from email.message import EmailMessage


def send_email(to_email, subject, body):
    message = EmailMessage()
    message["From"] = os.getenv("MAIL_USERNAME")
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)

    try:
        context = ssl.create_default_context()

        with smtplib.SMTP_SSL(
            os.getenv("MAIL_SERVER"),
            465,
            context=context,
            timeout=20
        ) as server:
            server.login(
                os.getenv("MAIL_USERNAME"),
                os.getenv("MAIL_PASSWORD")
            )
            server.send_message(message)

        return True

    except Exception as error:
        print(f"Email sending failed: {error}")
        return False


def send_email_async(to_email, subject, body):
    """Send in a background thread so the web request does not wait for SMTP."""
    thread = threading.Thread(
        target=send_email,
        args=(to_email, subject, body),
        daemon=True
    )
    thread.start()
