from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, Http404
from django.views.generic import ListView, CreateView, UpdateView, DetailView, TemplateView
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator
from django.utils import timezone
from django.db.models import Q, Count, Avg, Sum
from django.core.paginator import Paginator
from django.core.files.base import ContentFile
from django.conf import settings
import json
import base64
import logging
from datetime import datetime, timedelta, date
from typing import Dict, Any

from .models import (
    FaceEncoding, AttendanceSession, AttendanceRecord, 
    AttendanceKiosk, AttendanceReport
)
from .forms import (
    FaceEnrollmentForm, AttendanceSessionForm, ManualAttendanceForm,
    AttendanceKioskForm, AttendanceReportForm, QuickAttendanceForm
)
from .utils.face_recognition_utils import (
    extract_face_encoding_from_file, find_student_match,
    validate_enrollment_photo, process_kiosk_image,
    create_face_encoding_from_photos
)
from django_school_management.students.models import Student
from django_school_management.academics.models import Department
from permission_handlers.administrative import user_is_admin_su_or_ac_officer
from permission_handlers.basic import user_is_verified

logger = logging.getLogger(__name__)


# Dashboard and Overview Views
class AttendanceDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'attendance/dashboard.html'
    
    def test_func(self):
        return user_is_verified(self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Dashboard statistics
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        context.update({
            'total_enrolled_students': FaceEncoding.objects.filter(is_active=True).count(),
            'active_sessions_today': AttendanceSession.objects.filter(
                start_time__date=today, is_active=True
            ).count(),
            'attendance_records_today': AttendanceRecord.objects.filter(
                check_in_time__date=today
            ).count(),
            'online_kiosks': AttendanceKiosk.objects.filter(is_online=True).count(),
            'total_kiosks': AttendanceKiosk.objects.count(),
            
            # Recent activities
            'recent_enrollments': FaceEncoding.objects.filter(
                created__gte=week_ago
            ).select_related('student').order_by('-created')[:5],
            
            'recent_sessions': AttendanceSession.objects.filter(
                created__gte=week_ago
            ).order_by('-created')[:5],
            
            'recent_attendance': AttendanceRecord.objects.filter(
                check_in_time__gte=timezone.now() - timedelta(hours=24)
            ).select_related('student', 'session').order_by('-check_in_time')[:10],
            
            # Statistics
            'weekly_stats': self._get_weekly_stats(week_ago, today),
            'department_stats': self._get_department_stats(),
        })
        
        return context
    
    def _get_weekly_stats(self, start_date, end_date):
        """Get weekly attendance statistics"""
        return AttendanceRecord.objects.filter(
            check_in_time__date__range=[start_date, end_date]
        ).aggregate(
            total_records=Count('id'),
            face_recognition_records=Count('id', filter=Q(method='face_recognition')),
            average_confidence=Avg('recognition_confidence', filter=Q(method='face_recognition')),
            unique_students=Count('student', distinct=True),
            unique_sessions=Count('session', distinct=True)
        )
    
    def _get_department_stats(self):
        """Get attendance statistics by department"""
        return Department.objects.annotate(
            total_students=Count('students__face_encoding', filter=Q(students__face_encoding__is_active=True)),
            total_attendance_today=Count(
                'attendance_sessions__attendance_records',
                filter=Q(attendance_sessions__attendance_records__check_in_time__date=timezone.now().date())
            )
        ).order_by('-total_students')[:5]


# Face Enrollment Views
class FaceEnrollmentListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = FaceEncoding
    template_name = 'attendance/face_enrollment_list.html'
    context_object_name = 'face_encodings'
    paginate_by = 20
    
    def test_func(self):
        return user_is_admin_su_or_ac_officer(self.request.user)
    
    def get_queryset(self):
        queryset = FaceEncoding.objects.select_related('student').order_by('-created')
        
        # Apply filters
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(student__admission_student__name__icontains=search) |
                Q(student__roll__icontains=search) |
                Q(student__admission_student__email__icontains=search)
            )
        
        status = self.request.GET.get('status')
        if status == 'active':
            queryset = queryset.filter(is_active=True)
        elif status == 'inactive':
            queryset = queryset.filter(is_active=False)
        elif status == 'needs_retraining':
            queryset = queryset.filter(retrain_required=True)
        
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'search_query': self.request.GET.get('search', ''),
            'status_filter': self.request.GET.get('status', ''),
            'total_encodings': self.get_queryset().count(),
            'active_encodings': FaceEncoding.objects.filter(is_active=True).count(),
            'inactive_encodings': FaceEncoding.objects.filter(is_active=False).count(),
        })
        return context


class FaceEnrollmentCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = FaceEncoding
    form_class = FaceEnrollmentForm
    template_name = 'attendance/face_enrollment_create.html'
    success_url = '/attendance/face-enrollment/'
    
    def test_func(self):
        return user_is_admin_su_or_ac_officer(self.request.user)
    
    def form_valid(self, form):
        # Set the user who enrolled the face
        form.instance.enrolled_by = self.request.user
        form.instance.last_updated_by = self.request.user
        
        # Process the uploaded photos and create face encoding
        try:
            primary_photo = form.cleaned_data['enrollment_photo']
            additional_photos = [
                form.cleaned_data.get('verification_photo_1'),
                form.cleaned_data.get('verification_photo_2')
            ]
            additional_photos = [p for p in additional_photos if p]
            
            # Create face encoding
            encoding, confidence, quality_report = create_face_encoding_from_photos(
                primary_photo, additional_photos
            )
            
            if not encoding:
                messages.error(
                    self.request,
                    f"Could not create face encoding: {quality_report.get('error', 'Unknown error')}"
                )
                return self.form_invalid(form)
            
            if not quality_report.get('is_valid', False):
                messages.warning(
                    self.request,
                    f"Image quality is below recommended standards. "
                    f"Recommendations: {', '.join(quality_report.get('recommendations', []))}"
                )
            
            # Set encoding data
            form.instance.set_encoding_array(encoding)
            form.instance.encoding_confidence = confidence
            form.instance.training_photos_count = 1 + len(additional_photos)
            
            # Determine quality based on confidence and quality report
            if confidence >= 0.9 and quality_report.get('quality_score', 0) >= 0.8:
                form.instance.encoding_quality = 'excellent'
            elif confidence >= 0.8 and quality_report.get('quality_score', 0) >= 0.7:
                form.instance.encoding_quality = 'good'
            elif confidence >= 0.7:
                form.instance.encoding_quality = 'fair'
            else:
                form.instance.encoding_quality = 'poor'
            
            messages.success(
                self.request,
                f"Face encoding created successfully for {form.instance.student.admission_student.name} "
                f"with {confidence*100:.1f}% confidence."
            )
            
            return super().form_valid(form)
            
        except Exception as e:
            logger.error(f"Error creating face encoding: {str(e)}")
            messages.error(
                self.request,
                f"An error occurred while processing the face encoding: {str(e)}"
            )
            return self.form_invalid(form)


@login_required
@user_passes_test(user_is_admin_su_or_ac_officer)
def face_encoding_toggle_active(request, pk):
    """Toggle active status of a face encoding"""
    encoding = get_object_or_404(FaceEncoding, pk=pk)
    encoding.is_active = not encoding.is_active
    encoding.last_updated_by = request.user
    encoding.save()
    
    status = "activated" if encoding.is_active else "deactivated"
    messages.success(
        request,
        f"Face encoding for {encoding.student.admission_student.name} has been {status}."
    )
    
    return redirect('attendance:face_enrollment_list')


@login_required
@user_passes_test(user_is_admin_su_or_ac_officer)
def face_encoding_retrain(request, pk):
    """Mark a face encoding for retraining"""
    encoding = get_object_or_404(FaceEncoding, pk=pk)
    encoding.retrain_required = True
    encoding.last_updated_by = request.user
    encoding.save()
    
    messages.info(
        request,
        f"Face encoding for {encoding.student.admission_student.name} has been marked for retraining."
    )
    
    return redirect('attendance:face_enrollment_list')


# Attendance Session Views
class AttendanceSessionListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = AttendanceSession
    template_name = 'attendance/session_list.html'
    context_object_name = 'sessions'
    paginate_by = 20
    
    def test_func(self):
        return user_is_verified(self.request.user)
    
    def get_queryset(self):
        queryset = AttendanceSession.objects.select_related(
            'department', 'academic_session', 'created_by'
        ).order_by('-start_time')
        
        # Apply filters
        department = self.request.GET.get('department')
        if department:
            queryset = queryset.filter(department_id=department)
        
        status = self.request.GET.get('status')
        if status == 'active':
            queryset = queryset.filter(is_active=True)
        elif status == 'ended':
            queryset = queryset.filter(is_active=False)
        
        return queryset


class AttendanceSessionCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = AttendanceSession
    form_class = AttendanceSessionForm
    template_name = 'attendance/session_create.html'
    success_url = '/attendance/sessions/'
    
    def test_func(self):
        return user_is_admin_su_or_ac_officer(self.request.user)
    
    def form_valid(self, form):
        form.instance.created_by = self.request.user
        
        # Calculate expected students
        department = form.instance.department
        semester = form.instance.semester
        
        if semester:
            expected_students = Student.objects.filter(
                admission_student__choosen_department=department,
                semester=semester,
                is_dropped=False
            ).count()
        else:
            expected_students = Student.objects.filter(
                admission_student__choosen_department=department,
                is_dropped=False
            ).count()
        
        form.instance.total_students_expected = expected_students
        
        messages.success(
            self.request,
            f"Attendance session '{form.instance.name}' created successfully. "
            f"Expecting {expected_students} students."
        )
        
        return super().form_valid(form)


class AttendanceSessionDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    model = AttendanceSession
    template_name = 'attendance/session_detail.html'
    context_object_name = 'session'
    
    def test_func(self):
        return user_is_verified(self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session = self.object
        
        # Get attendance records for this session
        attendance_records = AttendanceRecord.objects.filter(
            session=session
        ).select_related('student').order_by('-check_in_time')
        
        # Paginate attendance records
        paginator = Paginator(attendance_records, 25)
        page_number = self.request.GET.get('page')
        page_obj = paginator.get_page(page_number)
        
        # Statistics
        total_present = attendance_records.filter(status='present').count()
        face_recognition_count = attendance_records.filter(method='face_recognition').count()
        manual_count = attendance_records.filter(method='manual').count()
        
        # Average confidence for face recognition
        avg_confidence = attendance_records.filter(
            method='face_recognition',
            recognition_confidence__isnull=False
        ).aggregate(
            avg=Avg('recognition_confidence')
        )['avg'] or 0
        
        context.update({
            'attendance_records': page_obj,
            'total_present': total_present,
            'attendance_percentage': (total_present / session.total_students_expected * 100) if session.total_students_expected > 0 else 0,
            'face_recognition_count': face_recognition_count,
            'manual_count': manual_count,
            'avg_confidence': avg_confidence * 100 if avg_confidence else 0,
            'manual_attendance_form': ManualAttendanceForm(session=session),
        })
        
        return context


@login_required
@user_passes_test(user_is_admin_su_or_ac_officer)
def session_end(request, pk):
    """End an attendance session"""
    session = get_object_or_404(AttendanceSession, pk=pk)
    
    if not session.is_active:
        messages.warning(request, "This session is already ended.")
    else:
        session.end_session()
        messages.success(request, f"Session '{session.name}' has been ended.")
    
    return redirect('attendance:session_detail', pk=pk)


# Manual Attendance Views
@login_required
@user_passes_test(user_is_admin_su_or_ac_officer)
def manual_attendance_create(request, session_pk):
    """Create manual attendance record"""
    session = get_object_or_404(AttendanceSession, pk=session_pk)
    
    if request.method == 'POST':
        form = ManualAttendanceForm(session=session, data=request.POST)
        if form.is_valid():
            attendance_record = form.save()
            attendance_record.marked_by = request.user
            attendance_record.save()
            
            # Update session statistics
            session.total_students_present = session.attendance_records.filter(status='present').count()
            session.save(update_fields=['total_students_present'])
            
            messages.success(
                request,
                f"Manual attendance recorded for {attendance_record.student.admission_student.name}"
            )
            
            return JsonResponse({'success': True, 'message': 'Attendance recorded successfully'})
        else:
            return JsonResponse({'success': False, 'errors': form.errors})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})


# Kiosk Management Views
class AttendanceKioskListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = AttendanceKiosk
    template_name = 'attendance/kiosk_list.html'
    context_object_name = 'kiosks'
    
    def test_func(self):
        return user_is_admin_su_or_ac_officer(self.request.user)


class AttendanceKioskCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = AttendanceKiosk
    form_class = AttendanceKioskForm
    template_name = 'attendance/kiosk_create.html'
    success_url = '/attendance/kiosks/'
    
    def test_func(self):
        return user_is_admin_su_or_ac_officer(self.request.user)


# Kiosk Interface Views
class KioskInterfaceView(TemplateView):
    """Main kiosk interface for facial recognition attendance"""
    template_name = 'attendance/kiosk_interface.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get kiosk by device_id or IP
        device_id = self.request.GET.get('device_id')
        kiosk = None
        
        if device_id:
            kiosk = get_object_or_404(AttendanceKiosk, device_id=device_id, is_active=True)
        else:
            # Try to find kiosk by IP address
            client_ip = self.get_client_ip()
            try:
                kiosk = AttendanceKiosk.objects.get(ip_address=client_ip, is_active=True)
            except AttendanceKiosk.DoesNotExist:
                pass
        
        if not kiosk:
            raise Http404("Kiosk not found or not active")
        
        # Update kiosk heartbeat
        kiosk.update_heartbeat()
        
        # Get active session for this kiosk
        active_session = kiosk.current_session or AttendanceSession.objects.filter(
            department=kiosk.department,
            is_active=True
        ).first()
        
        context.update({
            'kiosk': kiosk,
            'active_session': active_session,
            'recognition_tolerance': kiosk.recognition_tolerance,
            'auto_capture': kiosk.auto_capture_enabled,
        })
        
        return context
    
    def get_client_ip(self):
        """Get client IP address"""
        x_forwarded_for = self.request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = self.request.META.get('REMOTE_ADDR')
        return ip


# API Views for Real-time Recognition
@csrf_exempt
@require_http_methods(["POST"])
def kiosk_recognize_face(request):
    """API endpoint for kiosk face recognition"""
    try:
        data = json.loads(request.body)
        kiosk_id = data.get('kiosk_id')
        image_data = data.get('image_data')  # Base64 encoded image
        session_id = data.get('session_id')
        
        if not all([kiosk_id, image_data, session_id]):
            return JsonResponse({
                'success': False,
                'error': 'Missing required parameters'
            }, status=400)
        
        # Get kiosk and session
        kiosk = get_object_or_404(AttendanceKiosk, device_id=kiosk_id, is_active=True)
        session = get_object_or_404(AttendanceSession, id=session_id, is_active=True)
        
        # Update kiosk heartbeat
        kiosk.update_heartbeat()
        
        # Decode image data
        try:
            image_bytes = base64.b64decode(image_data.split(',')[1])  # Remove data:image/jpeg;base64, prefix
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': 'Invalid image data'
            }, status=400)
        
        # Get active face encodings for students in this department/semester
        active_encodings = {}
        face_encodings = FaceEncoding.objects.filter(
            is_active=True,
            student__admission_student__choosen_department=session.department
        ).select_related('student')
        
        if session.semester:
            face_encodings = face_encodings.filter(student__semester=session.semester)
        
        for face_encoding in face_encodings:
            encoding_data = face_encoding.get_encoding_array()
            if encoding_data:
                active_encodings[str(face_encoding.student.id)] = encoding_data
        
        # Process the image
        recognition_result = process_kiosk_image(
            image_bytes, 
            active_encodings, 
            tolerance=kiosk.recognition_tolerance
        )
        
        # Update kiosk statistics
        kiosk.increment_recognition_stats(successful=recognition_result['success'])
        
        # Update session statistics
        session.face_recognition_attempts += 1
        if recognition_result['success']:
            session.successful_face_recognitions += 1
        session.save(update_fields=['face_recognition_attempts', 'successful_face_recognitions'])
        
        if recognition_result['success']:
            student_id = recognition_result['student_id']
            confidence = recognition_result['confidence']
            
            # Check if student already has attendance for this session
            existing_record = AttendanceRecord.objects.filter(
                session=session,
                student_id=student_id
            ).first()
            
            if existing_record:
                return JsonResponse({
                    'success': False,
                    'error': 'Student already marked present for this session',
                    'student_name': existing_record.student.admission_student.name,
                    'existing_time': existing_record.check_in_time.isoformat()
                })
            
            # Create attendance record
            student = Student.objects.get(id=student_id)
            
            # Save recognition photo
            photo_file = ContentFile(image_bytes, name=f'recognition_{student_id}_{timezone.now().timestamp()}.jpg')
            
            attendance_record = AttendanceRecord.objects.create(
                session=session,
                student=student,
                status='present',
                method='face_recognition',
                recognition_confidence=confidence,
                recognition_photo=photo_file,
                face_match_distance=1.0 - confidence,  # Convert confidence to distance
                location=kiosk.location,
                ip_address=request.META.get('REMOTE_ADDR'),
                device_info={'kiosk_id': kiosk_id, 'kiosk_name': kiosk.name}
            )
            
            # Update session present count
            session.total_students_present = session.attendance_records.filter(status='present').count()
            session.save(update_fields=['total_students_present'])
            
            return JsonResponse({
                'success': True,
                'student_name': student.admission_student.name,
                'student_roll': student.roll,
                'confidence': confidence,
                'check_in_time': attendance_record.check_in_time.isoformat(),
                'message': f'Welcome, {student.admission_student.name}!'
            })
        else:
            return JsonResponse({
                'success': False,
                'error': recognition_result['error'],
                'confidence': recognition_result.get('confidence', 0.0)
            })
    
    except Exception as e:
        logger.error(f"Error in kiosk face recognition: {str(e)}")
        return JsonResponse({
            'success': False,
            'error': 'Internal server error'
        }, status=500)


@csrf_exempt
@require_http_methods(["POST"])
def kiosk_heartbeat(request):
    """API endpoint for kiosk heartbeat"""
    try:
        data = json.loads(request.body)
        kiosk_id = data.get('kiosk_id')
        
        if not kiosk_id:
            return JsonResponse({
                'success': False,
                'error': 'Missing kiosk_id'
            }, status=400)
        
        kiosk = get_object_or_404(AttendanceKiosk, device_id=kiosk_id)
        kiosk.update_heartbeat()
        
        # Return current configuration
        return JsonResponse({
            'success': True,
            'config': {
                'is_active': kiosk.is_active,
                'camera_enabled': kiosk.camera_enabled,
                'recognition_tolerance': kiosk.recognition_tolerance,
                'auto_capture_enabled': kiosk.auto_capture_enabled,
                'current_session_id': kiosk.current_session.id if kiosk.current_session else None
            }
        })
    
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


# Quick Attendance Views
@login_required
@user_passes_test(user_is_verified)
def quick_attendance(request):
    """Quick attendance taking interface"""
    if request.method == 'POST':
        form = QuickAttendanceForm(request.POST, request.FILES)
        if form.is_valid():
            session = form.cleaned_data['session']
            photo = form.cleaned_data.get('photo')
            
            if not photo:
                return JsonResponse({
                    'success': False,
                    'error': 'No photo provided'
                })
            
            try:
                # Extract face encoding from photo
                unknown_encoding = extract_face_encoding_from_file(photo, enhance_image=True)
                
                if not unknown_encoding:
                    return JsonResponse({
                        'success': False,
                        'error': 'No face detected in the image'
                    })
                
                # Get active encodings for this session
                active_encodings = {}
                face_encodings = FaceEncoding.objects.filter(
                    is_active=True,
                    student__admission_student__choosen_department=session.department
                ).select_related('student')
                
                if session.semester:
                    face_encodings = face_encodings.filter(student__semester=session.semester)
                
                for face_encoding in face_encodings:
                    encoding_data = face_encoding.get_encoding_array()
                    if encoding_data:
                        active_encodings[str(face_encoding.student.id)] = encoding_data
                
                # Find matching student
                student_id, confidence = find_student_match(
                    unknown_encoding, 
                    active_encodings, 
                    tolerance=session.attendance_tolerance
                )
                
                if student_id and confidence > 0.6:
                    # Check if already marked present
                    existing_record = AttendanceRecord.objects.filter(
                        session=session,
                        student_id=student_id
                    ).first()
                    
                    if existing_record:
                        return JsonResponse({
                            'success': False,
                            'error': f'Student already marked present at {existing_record.check_in_time.strftime("%H:%M")}'
                        })
                    
                    # Create attendance record
                    student = Student.objects.get(id=student_id)
                    
                    attendance_record = AttendanceRecord.objects.create(
                        session=session,
                        student=student,
                        status='present',
                        method='face_recognition',
                        recognition_confidence=confidence,
                        recognition_photo=photo,
                        marked_by=request.user,
                        ip_address=request.META.get('REMOTE_ADDR')
                    )
                    
                    # Update session statistics
                    session.total_students_present = session.attendance_records.filter(status='present').count()
                    session.save(update_fields=['total_students_present'])
                    
                    return JsonResponse({
                        'success': True,
                        'student_name': student.admission_student.name,
                        'student_roll': student.roll,
                        'confidence': confidence * 100,
                        'message': f'Attendance marked for {student.admission_student.name}'
                    })
                else:
                    return JsonResponse({
                        'success': False,
                        'error': 'No matching student found',
                        'confidence': confidence * 100 if confidence else 0
                    })
            
            except Exception as e:
                logger.error(f"Error in quick attendance: {str(e)}")
                return JsonResponse({
                    'success': False,
                    'error': 'Error processing image'
                })
    else:
        form = QuickAttendanceForm()
    
    return render(request, 'attendance/quick_attendance.html', {'form': form})


# Report Views
class AttendanceReportListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = AttendanceReport
    template_name = 'attendance/report_list.html'
    context_object_name = 'reports'
    paginate_by = 20
    
    def test_func(self):
        return user_is_verified(self.request.user)
    
    def get_queryset(self):
        return AttendanceReport.objects.order_by('-created')


class AttendanceReportCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = AttendanceReport
    form_class = AttendanceReportForm
    template_name = 'attendance/report_create.html'
    success_url = '/attendance/reports/'
    
    def test_func(self):
        return user_is_admin_su_or_ac_officer(self.request.user)
    
    def form_valid(self, form):
        form.instance.generated_by = self.request.user
        
        # TODO: Implement report generation logic here
        # This would involve creating the actual report file based on the parameters
        
        messages.success(
            self.request,
            f"Report '{form.instance.title}' has been queued for generation."
        )
        
        return super().form_valid(form)


@login_required
@user_passes_test(user_is_verified)
def download_attendance_report(request, pk):
    """Download generated attendance report"""
    report = get_object_or_404(AttendanceReport, pk=pk)
    
    if not report.is_ready or not report.generated_file:
        messages.error(request, "Report is not ready for download.")
        return redirect('attendance:report_list')
    
    # Increment download count
    report.download_count += 1
    report.save(update_fields=['download_count'])
    
    # Return file response
    response = HttpResponse(
        report.generated_file.read(),
        content_type='application/octet-stream'
    )
    response['Content-Disposition'] = f'attachment; filename="{report.generated_file.name}"'
    
    return response


# Analytics and Statistics Views
@login_required
@user_passes_test(user_is_verified)
def attendance_analytics(request):
    """Attendance analytics dashboard"""
    # Get date range from request
    end_date = request.GET.get('end_date')
    start_date = request.GET.get('start_date')
    
    if not end_date:
        end_date = timezone.now().date()
    else:
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    if not start_date:
        start_date = end_date - timedelta(days=30)
    else:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    
    # Get analytics data
    analytics_data = {
        'date_range': {'start': start_date, 'end': end_date},
        'total_sessions': AttendanceSession.objects.filter(
            start_time__date__range=[start_date, end_date]
        ).count(),
        'total_attendance_records': AttendanceRecord.objects.filter(
            check_in_time__date__range=[start_date, end_date]
        ).count(),
        'face_recognition_usage': AttendanceRecord.objects.filter(
            check_in_time__date__range=[start_date, end_date],
            method='face_recognition'
        ).count(),
        'average_attendance_rate': 0,  # Calculate based on sessions
        'daily_stats': [],  # Daily breakdown
        'department_stats': [],  # Department-wise stats
        'method_distribution': {},  # Recognition method distribution
    }
    
    # Calculate daily statistics
    current_date = start_date
    while current_date <= end_date:
        daily_records = AttendanceRecord.objects.filter(
            check_in_time__date=current_date
        )
        
        analytics_data['daily_stats'].append({
            'date': current_date,
            'total_records': daily_records.count(),
            'face_recognition_records': daily_records.filter(method='face_recognition').count(),
            'manual_records': daily_records.filter(method='manual').count(),
        })
        
        current_date += timedelta(days=1)
    
    return render(request, 'attendance/analytics.html', {'analytics': analytics_data})