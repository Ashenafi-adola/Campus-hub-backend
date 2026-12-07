import logging
import secrets

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)


def generate_otp():
    return 100000 + secrets.randbelow(900000)


def _send_polished_email(subject, text_body, html_body, email):
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[email],
    )
    message.attach_alternative(html_body, "text/html")
    message.send(fail_silently=False)


def send_otp(email, code):
    try:
        text_body = (
            "Hello!\n\n"
            "Thank you for joining CampusHub. We are excited to have you with us.\n\n"
            f"Your one-time password (OTP) is: {code}\n\n"
            "Please use this code to verify your email address.\n\n"
            "Best regards,\nThe CampusHub Team"
        )
        html_body = f"""
        <html>
          <body style="margin:0; padding:0; background-color:#f4f7fb; font-family:Arial,sans-serif; color:#1f2937;">
            <div style="max-width:600px; margin:32px auto; background:#ffffff; border-radius:12px; overflow:hidden; border:1px solid #e5e7eb;">
              <div style="background:linear-gradient(135deg,#2563eb,#7c3aed); padding:24px 32px; color:#ffffff;">
                <h2 style="margin:0; font-size:28px;">Welcome to CampusHub!</h2>
              </div>
              <div style="padding:32px 24px;">
                <p style="margin:0 0 16px; font-size:16px; line-height:1.6;">Thank you for joining CampusHub. We are excited to have you with us.</p>
                <p style="margin:0 0 16px; font-size:16px; line-height:1.6;">Your one-time password (OTP) is:</p>
                <div style="margin:20px 0; background:#eef2ff; border:1px solid #c7d2fe; border-radius:10px; padding:18px; text-align:center; font-size:32px; letter-spacing:4px; font-weight:bold; color:#1e3a8a;">{code}</div>
                <p style="margin:0; font-size:16px; line-height:1.6;">Please use this code to verify your email address.</p>
                <p style="margin-top:28px; margin-bottom:0; font-size:16px; line-height:1.6; color:#4b5563;">Best regards,<br><strong>The CampusHub Team</strong></p>
              </div>
            </div>
          </body>
        </html>
        """
        _send_polished_email("Welcome to CampusHub!", text_body, html_body, email)
        return True
    except Exception:
        logger.exception("Failed to send email to %s", email)
        return False


def send_password_reset_link(email, token):
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-pwd?token={token}"
    try:
        text_body = (
            "Hello!\n\n"
            "You requested a password reset for your CampusHub account.\n\n"
            f"Reset your password here: {reset_url}\n\n"
            "If you did not request this, please ignore this message.\n\n"
            "Best regards,\nThe CampusHub Team"
        )
        html_body = f"""
        <html>
          <body style="margin:0; padding:0; background-color:#f4f7fb; font-family:Arial,sans-serif; color:#1f2937;">
            <div style="max-width:600px; margin:32px auto; background:#ffffff; border-radius:12px; overflow:hidden; border:1px solid #e5e7eb;">
              <div style="background:linear-gradient(135deg,#0f766e,#14b8a6); padding:24px 32px; color:#ffffff;">
                <h2 style="margin:0; font-size:28px;">Reset Your Password</h2>
              </div>
              <div style="padding:32px 24px;">
                <p style="margin:0 0 16px; font-size:16px; line-height:1.6;">You requested a password reset for your CampusHub account.</p>
                <p style="margin:0 0 20px; font-size:16px; line-height:1.6;">Click the button below to create a new password.</p>
                <p style="margin:0 0 24px;">
                  <a href="{reset_url}" style="display:inline-block; background:#0f766e; color:#ffffff; text-decoration:none; padding:14px 22px; border-radius:8px; font-weight:bold;">Reset Password</a>
                </p>
                <p style="margin:0; font-size:14px; line-height:1.6; color:#4b5563;">If you did not request this, you can safely ignore this email.</p>
                <p style="margin-top:28px; margin-bottom:0; font-size:16px; line-height:1.6; color:#4b5563;">Best regards,<br><strong>The CampusHub Team</strong></p>
              </div>
            </div>
          </body>
        </html>
        """
        _send_polished_email("Your password reset link", text_body, html_body, email)
        return True
    except Exception:
        logger.exception("Failed to send email to %s", email)
        return False


def successful_password_reset(email):
    try:
        text_body = (
            "Hello!\n\n"
            "Your password has been updated successfully.\n\n"
            "You can now sign in with your new password.\n\n"
            "Best regards,\nThe CampusHub Team"
        )
        html_body = """
        <html>
          <body style="margin:0; padding:0; background-color:#f4f7fb; font-family:Arial,sans-serif; color:#1f2937;">
            <div style="max-width:600px; margin:32px auto; background:#ffffff; border-radius:12px; overflow:hidden; border:1px solid #e5e7eb;">
              <div style="background:linear-gradient(135deg,#16a34a,#22c55e); padding:24px 32px; color:#ffffff;">
                <h2 style="margin:0; font-size:28px;">Password Updated</h2>
              </div>
              <div style="padding:32px 24px;">
                <p style="margin:0 0 16px; font-size:16px; line-height:1.6;">Your password has been updated successfully.</p>
                <p style="margin:0; font-size:16px; line-height:1.6;">You can now sign in with your new password.</p>
                <p style="margin-top:28px; margin-bottom:0; font-size:16px; line-height:1.6; color:#4b5563;">Best regards,<br><strong>The CampusHub Team</strong></p>
              </div>
            </div>
          </body>
        </html>
        """
        _send_polished_email("Successful password update", text_body, html_body, email)
        return True
    except Exception:
        logger.exception("Failed to send email to %s", email)
        return False
