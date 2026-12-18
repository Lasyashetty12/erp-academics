from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.academics.models import StudentProfile
from apps.accounts.models import Role, User

from .hostel import place


@receiver(post_save, sender=StudentProfile)
def _student_saved(sender, instance, raw=False, **kwargs):
    if not raw:
        place(instance)


@receiver(post_save, sender=User)
def _user_saved(sender, instance, raw=False, **kwargs):
    # Deactivating a student frees their bed; activating them again finds one.
    if raw or instance.role != Role.STUDENT:
        return
    profile = StudentProfile.objects.filter(user=instance).first()
    if profile is not None:
        place(profile)
