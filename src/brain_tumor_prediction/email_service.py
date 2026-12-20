import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote

from .config import get_settings


def send_password_reset_email(email: str, token: str) -> None:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from:
        raise RuntimeError(
            "Password reset email is not configured. Set SMTP_HOST and SMTP_FROM."
        )
    if settings.smtp_username and settings.smtp_password is None:
        raise RuntimeError(
            "SMTP_PASSWORD must be set when SMTP_USERNAME is configured."
        )

    # Use URL fragment so the reset token is never sent in HTTP request logs or Referer headers.
    reset_url = f"{settings.app_base_url}/#reset_token={quote(token)}"
    message = EmailMessage()
    message["Subject"] = "Reset your NeuroScan AI password"
    message["From"] = settings.smtp_from
    message["To"] = email
    message.set_content(
        "A password reset was requested for your NeuroScan AI account.\n\n"
        f"Use this link within 30 minutes to choose a new password:\n{reset_url}\n\n"
        "If you did not request this change, you can ignore this email."
    )

    context = ssl.create_default_context()
    if settings.smtp_use_ssl:
        smtp = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, context=context, timeout=15
        )
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
    with smtp:
        if settings.smtp_starttls and not settings.smtp_use_ssl:
            smtp.starttls(context=context)
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(message)


__all__ = ["send_password_reset_email"]
