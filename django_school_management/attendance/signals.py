from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone
from django.core.cache import cache
from django.contrib.contenttypes.models import ContentType
import logging

from .models import (
    FaceEncoding, AttendanceSession, AttendanceRecord, 
    AttendanceKiosk, AttendanceReport
)
from django_school_management.students.models import Student

logger = logging.getLogger(__name__)


@receiver(post_save, sender=FaceEncoding)
def face_encoding_post_save(sender, instance, created, **kwargs):
    """Handle face encoding creation and updates"""
    if created:
        logger.info(f"New face encoding created for student {instance.student.admission_student.name}")
        
        # Invalidate related caches
        cache_key = f"student_encodings_{instance.student.admission_student.choosen_department.id}"
        cache.delete(cache_key)
        
        # If this is the first encoding for the student, mark them as enrolled
        student = instance.student
        if not hasattr(student, '_face_enrolled'):
            student._face_enrolled = True
            
            # Could trigger welcome email or notification here
            logger.info(f"Student {student.admission_student.name} is now enrolled for facial recognition")
    
    else:
        # Update case
        if instance.is_active:
            logger.info(f"Face encoding activated for {instance.student.admission_student.name}")
        else:
            logger.info(f"Face encoding deactivated for {instance.student.admission_student.name}")
        
        # Clear department encoding cache
        cache_key = f"student_encodings_{instance.student.admission_student.choosen_department.id}"
        cache.delete(cache_key)


@receiver(post_delete, sender=FaceEncoding)
def face_encoding_post_delete(sender, instance, **kwargs):
    """Handle face encoding deletion"""
    logger.info(f"Face encoding deleted for student {instance.student.admission_student.name}")
    
    # Clear related caches
    cache_key = f"student_encodings_{instance.student.admission_student.choosen_department.id}"
    cache.delete(cache_key)


@receiver(post_save, sender=AttendanceSession)
def attendance_session_post_save(sender, instance, created, **kwargs):
    """Handle attendance session creation and updates"""
    if created:
        logger.info(f"New attendance session created: {instance.name}")
        
        # Automatically deactivate other active sessions in the same department
        if instance.is_active:
            other_sessions = AttendanceSession.objects.filter(
                department=instance.department,
                is_active=True
            ).exclude(id=instance.id)
            
            deactivated_count = other_sessions.update(is_active=False)
            if deactivated_count > 0:
                logger.info(f"Deactivated {deactivated_count} other active sessions in {instance.department.name}")
        
        # Update kiosks to use this session if they belong to the same department
        if instance.is_active:
            kiosks_updated = AttendanceKiosk.objects.filter(
                department=instance.department,
                is_active=True
            ).update(current_session=instance)
            
            if kiosks_updated > 0:
                logger.info(f"Updated {kiosks_updated} kiosks to use new session")
    
    else:
        # Update case
        if not instance.is_active and instance.end_time:
            logger.info(f"Attendance session ended: {instance.name}")
            
            # Update kiosks to remove this session
            AttendanceKiosk.objects.filter(current_session=instance).update(current_session=None)
            
            # Generate session summary statistics
            generate_session_summary(instance)


@receiver(post_save, sender=AttendanceRecord)
def attendance_record_post_save(sender, instance, created, **kwargs):
    """Handle attendance record creation and updates"""
    if created:
        logger.info(
            f"New attendance record: {instance.student.admission_student.name} "
            f"marked {instance.get_status_display()} via {instance.get_method_display()}"
        )
        
        # Update session statistics
        session = instance.session
        if instance.status == 'present':
            session.total_students_present = session.attendance_records.filter(status='present').count()
            
        if instance.method == 'face_recognition':
            session.face_recognition_attempts += 1
            if instance.recognition_confidence and instance.recognition_confidence > 0.6:
                session.successful_face_recognitions += 1
        
        session.save(update_fields=[
            'total_students_present', 'face_recognition_attempts', 'successful_face_recognitions'
        ])
        
        # Update kiosk statistics if applicable
        if hasattr(instance, '_kiosk_device_info') and instance._kiosk_device_info:
            try:
                kiosk_id = instance._kiosk_device_info.get('kiosk_id')
                if kiosk_id:
                    kiosk = AttendanceKiosk.objects.get(device_id=kiosk_id)
                    success = instance.method == 'face_recognition' and instance.recognition_confidence > 0.6
                    kiosk.increment_recognition_stats(successful=success)
            except AttendanceKiosk.DoesNotExist:
                pass
        
        # Real-time notifications (if WebSocket is configured)
        notify_real_time_attendance_update(instance)
        
        # Check for attendance milestones or alerts
        check_attendance_alerts(instance)


@receiver(post_save, sender=AttendanceKiosk)
def attendance_kiosk_post_save(sender, instance, created, **kwargs):
    """Handle kiosk creation and updates"""
    if created:
        logger.info(f"New attendance kiosk registered: {instance.name} at {instance.location}")
        
        # Initialize kiosk with current active session if available
        if instance.department and instance.is_active:
            active_session = AttendanceSession.objects.filter(
                department=instance.department,
                is_active=True
            ).first()
            
            if active_session:
                instance.current_session = active_session
                instance.save(update_fields=['current_session'])
                logger.info(f"Kiosk {instance.name} assigned to session {active_session.name}")
    
    else:
        # Update case
        if instance.is_active:
            logger.info(f"Kiosk {instance.name} activated")
        else:
            logger.info(f"Kiosk {instance.name} deactivated")


@receiver(pre_save, sender=AttendanceRecord)
def attendance_record_pre_save(sender, instance, **kwargs):
    """Handle attendance record validation before saving"""
    if not instance.check_in_time:
        instance.check_in_time = timezone.now()
    
    # Set default location if not provided
    if not instance.location and hasattr(instance, '_kiosk_device_info'):
        kiosk_info = instance._kiosk_device_info
        if kiosk_info and 'kiosk_name' in kiosk_info:
            instance.location = kiosk_info['kiosk_name']
    
    # Validate confidence score
    if instance.recognition_confidence is not None:
        if instance.recognition_confidence < 0:
            instance.recognition_confidence = 0.0
        elif instance.recognition_confidence > 1:
            instance.recognition_confidence = 1.0


def generate_session_summary(session):
    """Generate summary statistics when a session ends"""
    try:
        records = session.attendance_records.all()
        
        summary = {
            'total_expected': session.total_students_expected,
            'total_present': records.filter(status='present').count(),
            'total_absent': session.total_students_expected - records.filter(status='present').count(),
            'face_recognition_count': records.filter(method='face_recognition').count(),
            'manual_count': records.filter(method='manual').count(),
            'average_confidence': records.filter(
                method='face_recognition',
                recognition_confidence__isnull=False
            ).aggregate(avg=models.Avg('recognition_confidence'))['avg'] or 0,
            'session_duration': session.end_time - session.start_time if session.end_time else None,
        }
        
        # Store summary in session notes or create a report
        logger.info(f"Session {session.name} summary: {summary}")
        
        # Could create an automatic report here
        # AttendanceReport.objects.create(...)
        
    except Exception as e:
        logger.error(f"Error generating session summary: {str(e)}")


def notify_real_time_attendance_update(attendance_record):
    """Send real-time notifications for attendance updates"""
    try:
        # This would integrate with WebSocket or push notifications
        # For now, we'll just cache the latest updates
        
        cache_key = 'latest_attendance_updates'
        latest_updates = cache.get(cache_key, [])
        
        update_data = {
            'student_name': attendance_record.student.admission_student.name,
            'session_name': attendance_record.session.name,
            'status': attendance_record.status,
            'method': attendance_record.method,
            'timestamp': attendance_record.check_in_time.isoformat(),
            'confidence': attendance_record.recognition_confidence
        }
        
        latest_updates.insert(0, update_data)
        latest_updates = latest_updates[:10]  # Keep only last 10 updates
        
        cache.set(cache_key, latest_updates, timeout=3600)  # Cache for 1 hour
        
        # In a real implementation, this would send WebSocket messages
        logger.debug(f"Real-time update cached: {update_data}")
        
    except Exception as e:
        logger.error(f"Error sending real-time notification: {str(e)}")


def check_attendance_alerts(attendance_record):
    """Check for attendance-related alerts and notifications"""
    try:
        session = attendance_record.session
        student = attendance_record.student
        
        # Check for low confidence recognition
        if (attendance_record.method == 'face_recognition' and 
            attendance_record.recognition_confidence and 
            attendance_record.recognition_confidence < 0.7):
            
            logger.warning(
                f"Low confidence recognition for {student.admission_student.name}: "
                f"{attendance_record.recognition_confidence:.2f}"
            )
            
            # Could trigger retraining alert
            face_encoding = getattr(student, 'face_encoding', None)
            if face_encoding and not face_encoding.retrain_required:
                # Mark for retraining after multiple low confidence detections
                low_confidence_count = AttendanceRecord.objects.filter(
                    student=student,
                    method='face_recognition',
                    recognition_confidence__lt=0.7,
                    check_in_time__gte=timezone.now() - timezone.timedelta(days=7)
                ).count()
                
                if low_confidence_count >= 3:
                    face_encoding.retrain_required = True
                    face_encoding.save(update_fields=['retrain_required'])
                    logger.info(f"Marked face encoding for retraining: {student.admission_student.name}")
        
        # Check for attendance patterns (e.g., consistently late)
        if attendance_record.is_late:
            late_count = AttendanceRecord.objects.filter(
                student=student,
                check_in_time__gte=timezone.now() - timezone.timedelta(days=30),
                check_in_time__gt=models.F('session__start_time')
            ).count()
            
            if late_count >= 5:
                logger.info(f"Student {student.admission_student.name} has been late {late_count} times this month")
                # Could trigger notification to academic advisor
        
        # Check session attendance rate
        if session.total_students_expected > 0:
            attendance_rate = (session.total_students_present / session.total_students_expected) * 100
            
            if attendance_rate < 50 and session.total_students_present > 5:
                logger.warning(f"Low attendance rate for session {session.name}: {attendance_rate:.1f}%")
                # Could notify session organizer
        
    except Exception as e:
        logger.error(f"Error checking attendance alerts: {str(e)}")


# Additional utility signals for cleanup and maintenance

@receiver(post_save, sender=Student)
def student_post_save(sender, instance, **kwargs):
    """Handle student updates that might affect attendance"""
    if instance.is_dropped:
        # Deactivate face encoding when student is dropped
        try:
            face_encoding = instance.face_encoding
            if face_encoding.is_active:
                face_encoding.is_active = False
                face_encoding.save(update_fields=['is_active'])
                logger.info(f"Deactivated face encoding for dropped student: {instance.admission_student.name}")
        except FaceEncoding.DoesNotExist:
            pass


# Cache management signals
@receiver([post_save, post_delete], sender=FaceEncoding)
def clear_encoding_caches(sender, instance, **kwargs):
    """Clear relevant caches when face encodings change"""
    department_id = instance.student.admission_student.choosen_department.id
    cache_keys = [
        f"student_encodings_{department_id}",
        f"active_encodings_count_{department_id}",
        "attendance_dashboard_stats"
    ]
    
    for key in cache_keys:
        cache.delete(key)


@receiver([post_save, post_delete], sender=AttendanceRecord)
def clear_attendance_caches(sender, instance, **kwargs):
    """Clear relevant caches when attendance records change"""
    cache_keys = [
        f"session_stats_{instance.session.id}",
        f"student_attendance_{instance.student.id}",
        "attendance_dashboard_stats",
        "latest_attendance_updates"
    ]
    
    for key in cache_keys:
        cache.delete(key)