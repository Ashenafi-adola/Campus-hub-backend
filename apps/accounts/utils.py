import random
from smtplib import SMTPException

from django.core.mail import send_mail


def generate_otp():
    return random.randint(100000, 999999)


def send_otp(email, code):
    try:
        send_mail(
            subject="Welcome to CampusHub!",
            message=f"Thank you for signing up. We are glad to have you here! \nYour one time password is {code}",
            from_email="campusehub089@gmail.com",
            recipient_list=[email],
            fail_silently=False,
        )
        return True
    except (OSError, SMTPException):
        return False
