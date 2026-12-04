import logging
import smtplib
from email.message import EmailMessage

from arcade import setting

log = logging.getLogger("gateway.mailer")

TIMEOUT_SECONDS = 10


def send_mail(to, subject, body):
    message = EmailMessage()
    message["From"] = setting("MAIL_FROM", "AI Arcade <no-reply@arcade.local>")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    host = setting("SMTP_HOST", "127.0.0.1")
    port = int(setting("SMTP_PORT", "1025"))
    user = setting("SMTP_USER", "")
    try:
        with smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS) as server:
            if user:
                server.starttls()
                server.login(user, setting("SMTP_PASSWORD"))
            server.send_message(message)
        log.info("mail sent: %s", subject)
        return True
    except Exception as error:
        log.warning("mail not sent (%s): %s", subject, type(error).__name__)
        return False


def send_reset_link(to, link):
    body = (
        "Someone asked to reset the password for your AI Arcade account.\n\n"
        f"Open this link within 30 minutes to choose a new password:\n{link}\n\n"
        "The link works once. If you did not ask for this, ignore this email: your password stays the same.\n"
    )
    return send_mail(to, "Reset your AI Arcade password", body)
