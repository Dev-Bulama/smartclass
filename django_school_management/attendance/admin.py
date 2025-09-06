from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.db.models import Count, Avg
from django.utils import timezone
from datetime import datetime, timedelta

from .models import (
    FaceEncoding, AttendanceSession, AttendanceRecord, 
    AttendanceKiosk, AttendanceReport
)


@admin.register(FaceEncoding)
class FaceEncodingAdmin(admin.ModelAdmin):
    list_display = [
        'student_name', 'enrollment_photo_preview', 'encoding_quality', 
        'encoding_confidence', 'is_active', 'enrolled_by', 'created'
    ]
    list_filter = [
        'encoding_quality', 'is_active', 'retrain_required', 
        'created', 'enrolled_by'
    ]
    search_fields = [
        'student__admission_student__name', 
        'student__admission_student__email',
        'student__roll'
    ]
    readonly_fields = [
        'id', 'created', 'modified', 'encoding_data_preview',
        'enrollment_photo_preview'
    ]
    
    fieldsets = (
        ('Student Information', {
            'fields': ('student', 'enrollment_photo', 'enrollment_photo_preview')
        }),
        ('Additional Photos', {
            'fields': ('verification_photo_1', 'verification_photo_2'),
            'classes': ('collapse',)
        }),
        ('Encoding Details', {
            'fields': (
                'encoding_confidence', 'encoding_quality', 
                'training_photos_count', 'encoding_data_preview'
            )
        }),
        ('Status & Management', {
            'fields': (
                'is_active', 'retrain_required', 'enrolled_by', 'last_updated_by'
            )
        }),
        ('Timestamps', {
            'fields': ('id', 'created', 'modified'),
            'classes': ('collapse',)
        })
    )

    def student_name(self, obj):
        return obj.student.admission_student.name
    student_name.short_description = 'Student Name'
    student_name.admin_order_field = 'student__admission_student__name'

    def enrollment_photo_preview(self, obj):
        if obj.enrollment_photo:
            return format_html(
                '<img src="{}" style="width: 50px; height: 50px; object-fit: cover; border-radius: 50%;" />',
                obj.enrollment_photo.url
            )
        return "No Photo"
    enrollment_photo_preview.short_description = 'Photo'

    def encoding_data_preview(self, obj):
        if obj.encoding_data:
            data_length = len(obj.get_encoding_array()) if obj.get_encoding_array() else 0
            return f"128-dimensional vector ({data_length} values)"
        return "No encoding data"
    encoding_data_preview.short_description = 'Encoding Data'

    actions = ['activate_encodings', 'deactivate_encodings', 'mark_for_retraining']

    def activate_encodings(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"{updated} face encodings activated.")
    activate_encodings.short_description = "Activate selected face encodings"

    def deactivate_encodings(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"{updated} face encodings deactivated.")
    deactivate_encodings.short_description = "Deactivate selected face encodings"

    def mark_for_retraining(self, request, queryset):
        updated = queryset.update(retrain_required=True)
        self.message_user(request, f"{updated} face encodings marked for retraining.")
    mark_for_retraining.short_description = "Mark for retraining"


@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display = [
        'name', 'department', 'start_time', 'end_time', 'is_active',
        'attendance_stats', 'recognition_stats', 'created_by'
    ]
    list_filter = [
        'is_active', 'department', 'academic_session', 'semester',
        'start_time', 'created'
    ]
    search_fields = ['name', 'description', 'department__name']
    readonly_fields = [
        'id', 'created', 'modified', 'attendance_stats', 'recognition_stats',
        'session_duration'
    ]
    
    fieldsets = (
        ('Session Details', {
            'fields': ('name', 'description', 'created_by')
        }),
        ('Academic Context', {
            'fields': ('department', 'academic_session', 'semester')
        }),
        ('Timing', {
            'fields': (
                'start_time', 'end_time', 'auto_end_duration', 'session_duration'
            )
        }),
        ('Configuration', {
            'fields': (
                'attendance_tolerance', 'allow_manual_attendance', 'is_active'
            )
        }),
        ('Statistics', {
            'fields': ('attendance_stats', 'recognition_stats'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('id', 'created', 'modified'),
            'classes': ('collapse',)
        })
    )

    def attendance_stats(self, obj):
        percentage = obj.attendance_percentage
        return format_html(
            '<div style="background: {}; color: white; padding: 5px; border-radius: 3px; text-align: center;">'
            '{}% ({}/{})</div>',
            '#28a745' if percentage >= 80 else '#ffc107' if percentage >= 60 else '#dc3545',
            f"{percentage:.1f}",
            obj.total_students_present,
            obj.total_students_expected
        )
    attendance_stats.short_description = 'Attendance Rate'

    def recognition_stats(self, obj):
        success_rate = obj.face_recognition_success_rate
        return format_html(
            '<div style="background: {}; color: white; padding: 5px; border-radius: 3px; text-align: center;">'
            '{}% ({}/{})</div>',
            '#28a745' if success_rate >= 90 else '#ffc107' if success_rate >= 70 else '#dc3545',
            f"{success_rate:.1f}",
            obj.successful_face_recognitions,
            obj.face_recognition_attempts
        )
    recognition_stats.short_description = 'Recognition Success Rate'

    def session_duration(self, obj):
        if obj.end_time:
            duration = obj.end_time - obj.start_time
            return str(duration)
        elif obj.is_active:
            duration = timezone.now() - obj.start_time
            return f"{str(duration)} (ongoing)"
        return "Not ended"
    session_duration.short_description = 'Duration'

    actions = ['end_sessions', 'activate_sessions']

    def end_sessions(self, request, queryset):
        for session in queryset.filter(is_active=True):
            session.end_session()
        self.message_user(request, f"Ended {queryset.count()} sessions.")
    end_sessions.short_description = "End selected sessions"

    def activate_sessions(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"{updated} sessions activated.")
    activate_sessions.short_description = "Activate selected sessions"


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = [
        'student_name', 'session_name', 'status', 'method', 
        'check_in_time', 'confidence_display', 'is_verified'
    ]
    list_filter = [
        'status', 'method', 'is_verified', 'check_in_time',
        'session__department', 'session__academic_session'
    ]
    search_fields = [
        'student__admission_student__name',
        'student__roll',
        'session__name'
    ]
    readonly_fields = [
        'id', 'created', 'modified', 'duration_display',
        'recognition_photo_preview', 'confidence_display'
    ]

    fieldsets = (
        ('Basic Information', {
            'fields': ('student', 'session', 'status', 'method')
        }),
        ('Timing', {
            'fields': ('check_in_time', 'check_out_time', 'duration_display')
        }),
        ('Face Recognition Data', {
            'fields': (
                'recognition_confidence', 'confidence_display',
                'face_match_distance', 'recognition_photo', 'recognition_photo_preview'
            ),
            'classes': ('collapse',)
        }),
        ('Location & Device', {
            'fields': ('location', 'ip_address', 'device_info'),
            'classes': ('collapse',)
        }),
        ('Verification', {
            'fields': ('is_verified', 'verified_by', 'marked_by', 'notes')
        }),
        ('Metadata', {
            'fields': ('id', 'created', 'modified'),
            'classes': ('collapse',)
        })
    )

    def student_name(self, obj):
        return obj.student.admission_student.name
    student_name.short_description = 'Student'
    student_name.admin_order_field = 'student__admission_student__name'

    def session_name(self, obj):
        return obj.session.name
    session_name.short_description = 'Session'
    session_name.admin_order_field = 'session__name'

    def confidence_display(self, obj):
        if obj.recognition_confidence is not None:
            confidence = obj.recognition_confidence * 100
            color = '#28a745' if confidence >= 80 else '#ffc107' if confidence >= 60 else '#dc3545'
            return format_html(
                '<span style="color: {}; font-weight: bold;">{:.1f}%</span>',
                color, confidence
            )
        return "N/A"
    confidence_display.short_description = 'Confidence'

    def duration_display(self, obj):
        if obj.duration:
            return str(obj.duration)
        return "Not checked out"
    duration_display.short_description = 'Duration'

    def recognition_photo_preview(self, obj):
        if obj.recognition_photo:
            return format_html(
                '<img src="{}" style="width: 60px; height: 60px; object-fit: cover;" />',
                obj.recognition_photo.url
            )
        return "No photo"
    recognition_photo_preview.short_description = 'Recognition Photo'

    actions = ['verify_records', 'mark_as_present', 'mark_as_absent']

    def verify_records(self, request, queryset):
        updated = queryset.update(is_verified=True, verified_by=request.user)
        self.message_user(request, f"{updated} attendance records verified.")
    verify_records.short_description = "Verify selected records"

    def mark_as_present(self, request, queryset):
        updated = queryset.update(status='present')
        self.message_user(request, f"{updated} records marked as present.")
    mark_as_present.short_description = "Mark as present"

    def mark_as_absent(self, request, queryset):
        updated = queryset.update(status='absent')
        self.message_user(request, f"{updated} records marked as absent.")
    mark_as_absent.short_description = "Mark as absent"


@admin.register(AttendanceKiosk)
class AttendanceKioskAdmin(admin.ModelAdmin):
    list_display = [
        'name', 'location', 'department', 'is_active', 'is_online',
        'success_rate_display', 'last_heartbeat', 'current_session'
    ]
    list_filter = [
        'is_active', 'is_online', 'camera_enabled', 'department',
        'last_heartbeat'
    ]
    search_fields = ['name', 'location', 'device_id', 'ip_address']
    readonly_fields = [
        'id', 'created', 'modified', 'success_rate_display',
        'last_heartbeat', 'total_recognitions', 'successful_recognitions'
    ]

    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'location', 'department')
        }),
        ('Device Configuration', {
            'fields': ('device_id', 'ip_address', 'mac_address')
        }),
        ('Settings', {
            'fields': (
                'is_active', 'camera_enabled', 'recognition_tolerance',
                'auto_capture_enabled'
            )
        }),
        ('Status', {
            'fields': (
                'is_online', 'last_heartbeat', 'current_session'
            )
        }),
        ('Statistics', {
            'fields': (
                'total_recognitions', 'successful_recognitions',
                'success_rate_display', 'last_recognition_time'
            ),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('id', 'created', 'modified'),
            'classes': ('collapse',)
        })
    )

    def success_rate_display(self, obj):
        rate = obj.success_rate
        color = '#28a745' if rate >= 90 else '#ffc107' if rate >= 70 else '#dc3545'
        return format_html(
            '<span style="color: {}; font-weight: bold;">{:.1f}%</span>',
            color, rate
        )
    success_rate_display.short_description = 'Success Rate'

    actions = ['activate_kiosks', 'deactivate_kiosks']

    def activate_kiosks(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"{updated} kiosks activated.")
    activate_kiosks.short_description = "Activate selected kiosks"

    def deactivate_kiosks(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"{updated} kiosks deactivated.")
    deactivate_kiosks.short_description = "Deactivate selected kiosks"


@admin.register(AttendanceReport)
class AttendanceReportAdmin(admin.ModelAdmin):
    list_display = [
        'title', 'report_type', 'format', 'date_range',
        'department', 'is_ready', 'download_count', 'generated_by', 'created'
    ]
    list_filter = [
        'report_type', 'format', 'is_ready', 'department',
        'start_date', 'end_date', 'created'
    ]
    search_fields = ['title', 'generated_by__username']
    readonly_fields = [
        'id', 'created', 'modified', 'generation_time',
        'download_count', 'date_range'
    ]

    fieldsets = (
        ('Report Configuration', {
            'fields': ('title', 'report_type', 'format')
        }),
        ('Date Range', {
            'fields': ('start_date', 'end_date', 'date_range')
        }),
        ('Filters', {
            'fields': ('department', 'semester', 'specific_student')
        }),
        ('Generated Report', {
            'fields': ('generated_file', 'is_ready', 'generation_time')
        }),
        ('Usage Statistics', {
            'fields': ('download_count', 'generated_by'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('id', 'created', 'modified'),
            'classes': ('collapse',)
        })
    )

    def date_range(self, obj):
        return f"{obj.start_date} to {obj.end_date}"
    date_range.short_description = 'Date Range'


# Custom admin views for dashboard and analytics
class AttendanceAdminSite(admin.AdminSite):
    site_header = "Facial Recognition Attendance System"
    site_title = "Attendance Admin"
    index_title = "Welcome to Attendance Management"
    
    def index(self, request, extra_context=None):
        extra_context = extra_context or {}
        
        # Add custom dashboard data
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        extra_context.update({
            'total_students_enrolled': FaceEncoding.objects.filter(is_active=True).count(),
            'active_sessions_today': AttendanceSession.objects.filter(
                start_time__date=today, is_active=True
            ).count(),
            'total_attendance_today': AttendanceRecord.objects.filter(
                check_in_time__date=today
            ).count(),
            'recognition_success_rate': AttendanceRecord.objects.filter(
                check_in_time__gte=week_ago,
                method='face_recognition'
            ).aggregate(
                avg_confidence=Avg('recognition_confidence')
            )['avg_confidence'] or 0,
            'online_kiosks': AttendanceKiosk.objects.filter(is_online=True).count(),
            'total_kiosks': AttendanceKiosk.objects.count(),
        })
        
        return super().index(request, extra_context)


# Optional: Create a custom admin site instance for attendance
# attendance_admin_site = AttendanceAdminSite(name='attendance_admin')