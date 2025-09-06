from django.apps import AppConfig


class AttendanceConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'django_school_management.attendance'
    verbose_name = 'Facial Recognition Attendance'

    def ready(self):
        try:
            import django_school_management.attendance.signals
        except ImportError:
            pass