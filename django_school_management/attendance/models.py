from django.db import models
from django.conf import settings
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
from model_utils.models import TimeStampedModel
import json
import uuid

from django_school_management.students.models import Student
from django_school_management.teachers.models import Teacher
from django_school_management.academics.models import AcademicSession, Semester, Department


class FaceEncodingManager(models.Manager):
    def get_active_encodings(self):
        """Get all active face encodings for attendance matching"""
        return self.filter(is_active=True, student__is_dropped=False)

    def get_student_encoding(self, student):
        """Get the active encoding for a specific student"""
        return self.filter(student=student, is_active=True).first()


class FaceEncoding(TimeStampedModel):
    """Store facial encodings for students"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.OneToOneField(
        Student,
        on_delete=models.CASCADE,
        related_name='face_encoding'
    )
    
    # Store face encoding as JSON (128-dimensional vector from face_recognition library)
    encoding_data = models.JSONField(
        help_text="128-dimensional face encoding vector stored as JSON array"
    )
    
    # Original photos used for encoding
    enrollment_photo = models.ImageField(
        upload_to='attendance/face_enrollment/',
        help_text="Primary photo used for face enrollment"
    )
    
    # Additional verification photos
    verification_photo_1 = models.ImageField(
        upload_to='attendance/face_enrollment/',
        blank=True, null=True,
        help_text="Additional verification photo for better accuracy"
    )
    verification_photo_2 = models.ImageField(
        upload_to='attendance/face_enrollment/',
        blank=True, null=True,
        help_text="Additional verification photo for better accuracy"
    )
    
    # Encoding metadata
    encoding_confidence = models.FloatField(
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
        help_text="Confidence score of the face encoding (0.0 to 1.0)"
    )
    
    encoding_quality = models.CharField(
        max_length=20,
        choices=[
            ('excellent', 'Excellent'),
            ('good', 'Good'),
            ('fair', 'Fair'),
            ('poor', 'Poor'),
        ],
        default='good'
    )
    
    # Status and management
    is_active = models.BooleanField(
        default=True,
        help_text="Whether this encoding is active for attendance"
    )
    
    enrolled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='enrolled_face_encodings'
    )
    
    last_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='updated_face_encodings'
    )
    
    # Training metadata
    training_photos_count = models.PositiveIntegerField(
        default=1,
        help_text="Number of photos used for training this encoding"
    )
    
    retrain_required = models.BooleanField(
        default=False,
        help_text="Whether this encoding needs retraining"
    )
    
    objects = FaceEncodingManager()

    class Meta:
        ordering = ['-created']
        verbose_name = "Face Encoding"
        verbose_name_plural = "Face Encodings"

    def __str__(self):
        return f"Face Encoding for {self.student.admission_student.name}"

    def get_encoding_array(self):
        """Convert JSON encoding data back to array for face recognition"""
        if self.encoding_data:
            return json.loads(self.encoding_data) if isinstance(self.encoding_data, str) else self.encoding_data
        return None

    def set_encoding_array(self, encoding_array):
        """Convert numpy array to JSON for storage"""
        if encoding_array is not None:
            # Convert numpy array to list for JSON serialization
            if hasattr(encoding_array, 'tolist'):
                self.encoding_data = encoding_array.tolist()
            else:
                self.encoding_data = list(encoding_array)

    def calculate_match_confidence(self, other_encoding, tolerance=0.6):
        """Calculate confidence of match with another encoding"""
        # This will be implemented in the face recognition utility
        from .utils.face_recognition_utils import calculate_face_distance
        
        self_encoding = self.get_encoding_array()
        if self_encoding and other_encoding:
            distance = calculate_face_distance(self_encoding, other_encoding)
            confidence = max(0, 1 - (distance / tolerance))
            return confidence
        return 0.0


class AttendanceSessionManager(models.Manager):
    def get_active_session(self, department=None):
        """Get the currently active attendance session"""
        queryset = self.filter(is_active=True)
        if department:
            queryset = queryset.filter(department=department)
        return queryset.first()

    def create_session(self, name, department, academic_session, created_by, **kwargs):
        """Create a new attendance session"""
        # Deactivate any existing active sessions for this department
        self.filter(department=department, is_active=True).update(is_active=False)
        
        return self.create(
            name=name,
            department=department,
            academic_session=academic_session,
            created_by=created_by,
            is_active=True,
            **kwargs
        )


class AttendanceSession(TimeStampedModel):
    """Represents an attendance session (e.g., "Morning Class", "Lab Session")"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    name = models.CharField(
        max_length=100,
        help_text="Name of the attendance session (e.g., 'Computer Science - Morning')"
    )
    
    description = models.TextField(
        blank=True,
        help_text="Optional description of the session"
    )
    
    # Academic context
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='attendance_sessions'
    )
    
    academic_session = models.ForeignKey(
        AcademicSession,
        on_delete=models.CASCADE,
        related_name='attendance_sessions'
    )
    
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        related_name='attendance_sessions',
        blank=True, null=True
    )
    
    # Session timing
    start_time = models.DateTimeField(
        default=timezone.now,
        help_text="When this attendance session starts"
    )
    
    end_time = models.DateTimeField(
        blank=True, null=True,
        help_text="When this attendance session ends (optional)"
    )
    
    # Session configuration
    auto_end_duration = models.DurationField(
        blank=True, null=True,
        help_text="Automatically end session after this duration"
    )
    
    attendance_tolerance = models.FloatField(
        default=0.6,
        validators=[MinValueValidator(0.1), MaxValueValidator(0.9)],
        help_text="Face recognition tolerance for this session (lower = more strict)"
    )
    
    allow_manual_attendance = models.BooleanField(
        default=True,
        help_text="Allow manual attendance entry alongside facial recognition"
    )
    
    # Status
    is_active = models.BooleanField(
        default=True,
        help_text="Whether this session is currently active"
    )
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_attendance_sessions'
    )
    
    # Statistics (updated automatically)
    total_students_expected = models.PositiveIntegerField(
        default=0,
        help_text="Expected number of students for this session"
    )
    
    total_students_present = models.PositiveIntegerField(
        default=0,
        help_text="Number of students marked present"
    )
    
    face_recognition_attempts = models.PositiveIntegerField(
        default=0,
        help_text="Total facial recognition attempts"
    )
    
    successful_face_recognitions = models.PositiveIntegerField(
        default=0,
        help_text="Successful facial recognition matches"
    )
    
    objects = AttendanceSessionManager()

    class Meta:
        ordering = ['-start_time']
        verbose_name = "Attendance Session"
        verbose_name_plural = "Attendance Sessions"

    def __str__(self):
        return f"{self.name} - {self.start_time.strftime('%Y-%m-%d %H:%M')}"

    @property
    def attendance_percentage(self):
        """Calculate attendance percentage for this session"""
        if self.total_students_expected > 0:
            return (self.total_students_present / self.total_students_expected) * 100
        return 0

    @property
    def face_recognition_success_rate(self):
        """Calculate facial recognition success rate"""
        if self.face_recognition_attempts > 0:
            return (self.successful_face_recognitions / self.face_recognition_attempts) * 100
        return 0

    @property
    def is_ended(self):
        """Check if session has ended"""
        if self.end_time:
            return timezone.now() > self.end_time
        if self.auto_end_duration:
            return timezone.now() > (self.start_time + self.auto_end_duration)
        return False

    def end_session(self):
        """End the attendance session"""
        self.end_time = timezone.now()
        self.is_active = False
        self.save(update_fields=['end_time', 'is_active'])


class AttendanceRecord(TimeStampedModel):
    """Individual attendance record for a student in a session"""
    
    ATTENDANCE_METHODS = [
        ('face_recognition', 'Facial Recognition'),
        ('manual', 'Manual Entry'),
        ('rfid', 'RFID Card'),
        ('qr_code', 'QR Code'),
        ('biometric', 'Biometric'),
    ]
    
    ATTENDANCE_STATUS = [
        ('present', 'Present'),
        ('absent', 'Absent'),
        ('late', 'Late'),
        ('excused', 'Excused'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    # Core relationships
    session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.CASCADE,
        related_name='attendance_records'
    )
    
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='attendance_records'
    )
    
    # Attendance details
    status = models.CharField(
        max_length=20,
        choices=ATTENDANCE_STATUS,
        default='present'
    )
    
    method = models.CharField(
        max_length=20,
        choices=ATTENDANCE_METHODS,
        default='manual'
    )
    
    # Timing information
    check_in_time = models.DateTimeField(
        default=timezone.now,
        help_text="When the student was marked present"
    )
    
    check_out_time = models.DateTimeField(
        blank=True, null=True,
        help_text="When the student left (optional)"
    )
    
    # Face recognition specific data
    recognition_confidence = models.FloatField(
        blank=True, null=True,
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
        help_text="Confidence score for facial recognition (0.0 to 1.0)"
    )
    
    recognition_photo = models.ImageField(
        upload_to='attendance/recognition_photos/',
        blank=True, null=True,
        help_text="Photo captured during recognition"
    )
    
    face_match_distance = models.FloatField(
        blank=True, null=True,
        help_text="Face matching distance (lower = better match)"
    )
    
    # Additional data
    location = models.CharField(
        max_length=100,
        blank=True,
        help_text="Location where attendance was taken (e.g., 'Room 101', 'Lab A')"
    )
    
    ip_address = models.GenericIPAddressField(
        blank=True, null=True,
        help_text="IP address of the device used for attendance"
    )
    
    device_info = models.JSONField(
        blank=True, null=True,
        help_text="Information about the device used (browser, OS, etc.)"
    )
    
    # Management fields
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='marked_attendance_records',
        help_text="User who manually marked this attendance (if applicable)"
    )
    
    notes = models.TextField(
        blank=True,
        help_text="Additional notes about this attendance record"
    )
    
    is_verified = models.BooleanField(
        default=True,
        help_text="Whether this attendance record has been verified"
    )
    
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='verified_attendance_records'
    )

    class Meta:
        ordering = ['-check_in_time']
        unique_together = ['session', 'student']
        verbose_name = "Attendance Record"
        verbose_name_plural = "Attendance Records"
        indexes = [
            models.Index(fields=['session', 'student']),
            models.Index(fields=['check_in_time']),
            models.Index(fields=['status']),
            models.Index(fields=['method']),
        ]

    def __str__(self):
        return f"{self.student.admission_student.name} - {self.session.name} ({self.get_status_display()})"

    @property
    def duration(self):
        """Calculate duration of attendance"""
        if self.check_out_time:
            return self.check_out_time - self.check_in_time
        return None

    @property
    def is_late(self):
        """Check if student arrived late"""
        if self.session.start_time and self.check_in_time:
            return self.check_in_time > self.session.start_time
        return False

    def get_confidence_display(self):
        """Get human-readable confidence level"""
        if self.recognition_confidence is None:
            return "N/A"
        
        confidence = self.recognition_confidence * 100
        if confidence >= 90:
            return f"Very High ({confidence:.1f}%)"
        elif confidence >= 80:
            return f"High ({confidence:.1f}%)"
        elif confidence >= 70:
            return f"Medium ({confidence:.1f}%)"
        else:
            return f"Low ({confidence:.1f}%)"


class AttendanceKiosk(TimeStampedModel):
    """Represents a physical kiosk device for facial recognition attendance"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    name = models.CharField(
        max_length=100,
        help_text="Name of the kiosk (e.g., 'Main Entrance', 'CS Lab 1')"
    )
    
    location = models.CharField(
        max_length=200,
        help_text="Physical location of the kiosk"
    )
    
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='attendance_kiosks',
        blank=True, null=True,
        help_text="Department this kiosk belongs to (optional)"
    )
    
    # Device information
    device_id = models.CharField(
        max_length=100,
        unique=True,
        help_text="Unique identifier for this kiosk device"
    )
    
    ip_address = models.GenericIPAddressField(
        help_text="IP address of the kiosk device"
    )
    
    mac_address = models.CharField(
        max_length=17,
        blank=True,
        help_text="MAC address of the kiosk device"
    )
    
    # Configuration
    is_active = models.BooleanField(
        default=True,
        help_text="Whether this kiosk is active and can take attendance"
    )
    
    camera_enabled = models.BooleanField(
        default=True,
        help_text="Whether the camera is enabled for facial recognition"
    )
    
    recognition_tolerance = models.FloatField(
        default=0.6,
        validators=[MinValueValidator(0.1), MaxValueValidator(0.9)],
        help_text="Face recognition tolerance for this kiosk"
    )
    
    auto_capture_enabled = models.BooleanField(
        default=True,
        help_text="Whether to automatically capture photos when face is detected"
    )
    
    # Status tracking
    last_heartbeat = models.DateTimeField(
        blank=True, null=True,
        help_text="Last time this kiosk reported its status"
    )
    
    is_online = models.BooleanField(
        default=False,
        help_text="Whether this kiosk is currently online"
    )
    
    current_session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='active_kiosks',
        help_text="Currently active attendance session for this kiosk"
    )
    
    # Statistics
    total_recognitions = models.PositiveIntegerField(
        default=0,
        help_text="Total number of facial recognitions performed"
    )
    
    successful_recognitions = models.PositiveIntegerField(
        default=0,
        help_text="Number of successful recognitions"
    )
    
    last_recognition_time = models.DateTimeField(
        blank=True, null=True,
        help_text="Time of last successful recognition"
    )

    class Meta:
        ordering = ['name']
        verbose_name = "Attendance Kiosk"
        verbose_name_plural = "Attendance Kiosks"

    def __str__(self):
        return f"{self.name} ({self.location})"

    @property
    def success_rate(self):
        """Calculate recognition success rate"""
        if self.total_recognitions > 0:
            return (self.successful_recognitions / self.total_recognitions) * 100
        return 0

    def update_heartbeat(self):
        """Update the last heartbeat timestamp"""
        self.last_heartbeat = timezone.now()
        self.is_online = True
        self.save(update_fields=['last_heartbeat', 'is_online'])

    def increment_recognition_stats(self, successful=True):
        """Increment recognition statistics"""
        self.total_recognitions += 1
        if successful:
            self.successful_recognitions += 1
            self.last_recognition_time = timezone.now()
        self.save(update_fields=['total_recognitions', 'successful_recognitions', 'last_recognition_time'])


class AttendanceReport(TimeStampedModel):
    """Generated attendance reports"""
    
    REPORT_TYPES = [
        ('daily', 'Daily Report'),
        ('weekly', 'Weekly Report'),
        ('monthly', 'Monthly Report'),
        ('custom', 'Custom Date Range'),
        ('student', 'Individual Student Report'),
        ('department', 'Department Report'),
    ]
    
    REPORT_FORMATS = [
        ('pdf', 'PDF Document'),
        ('excel', 'Excel Spreadsheet'),
        ('csv', 'CSV File'),
        ('json', 'JSON Data'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    title = models.CharField(max_length=200)
    report_type = models.CharField(max_length=20, choices=REPORT_TYPES)
    format = models.CharField(max_length=10, choices=REPORT_FORMATS, default='pdf')
    
    # Date range
    start_date = models.DateField()
    end_date = models.DateField()
    
    # Filters
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        blank=True, null=True
    )
    
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        blank=True, null=True
    )
    
    specific_student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        blank=True, null=True
    )
    
    # Report data
    generated_file = models.FileField(
        upload_to='attendance/reports/',
        blank=True, null=True
    )
    
    report_data = models.JSONField(
        blank=True, null=True,
        help_text="JSON data used to generate the report"
    )
    
    # Metadata
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    
    generation_time = models.DurationField(
        blank=True, null=True,
        help_text="Time taken to generate this report"
    )
    
    is_ready = models.BooleanField(default=False)
    download_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-created']
        verbose_name = "Attendance Report"
        verbose_name_plural = "Attendance Reports"

    def __str__(self):
        return f"{self.title} ({self.get_report_type_display()})"