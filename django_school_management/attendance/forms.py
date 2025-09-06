from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout, Submit, Row, Column, Field, HTML, Div
from crispy_forms.bootstrap import FormActions
from crispy_forms.bootstrap import PrependedText, AppendedText



from .models import (
    FaceEncoding, AttendanceSession, AttendanceRecord, 
    AttendanceKiosk, AttendanceReport
)
from django_school_management.students.models import Student
from django_school_management.academics.models import Department, AcademicSession, Semester


class FaceEnrollmentForm(forms.ModelForm):
    """Form for enrolling student faces for recognition"""
    
    class Meta:
        model = FaceEncoding
        fields = [
            'student', 'enrollment_photo', 'verification_photo_1', 
            'verification_photo_2', 'encoding_quality'
        ]
        widgets = {
            'enrollment_photo': forms.ClearableFileInput(attrs={
                'accept': 'image/*',
                'class': 'form-control-file',
                'capture': 'user'  # For mobile camera capture
            }),
            'verification_photo_1': forms.ClearableFileInput(attrs={
                'accept': 'image/*',
                'class': 'form-control-file',
                'capture': 'user'
            }),
            'verification_photo_2': forms.ClearableFileInput(attrs={
                'accept': 'image/*',
                'class': 'form-control-file',
                'capture': 'user'
            }),
            'encoding_quality': forms.Select(attrs={'class': 'form-control'}),
            'student': forms.Select(attrs={'class': 'form-control select2'})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Filter students who don't have active face encodings
        enrolled_students = FaceEncoding.objects.filter(is_active=True).values_list('student_id', flat=True)
        self.fields['student'].queryset = Student.objects.exclude(id__in=enrolled_students)
        
        # Crispy forms helper
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Row(
                Column('student', css_class='form-group col-md-12 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-camera"></i> Photo Enrollment</h5>'),
            Row(
                Column(
                    Field('enrollment_photo', css_class='mb-3'),
                    HTML('<small class="form-text text-muted">Primary photo for face recognition</small>'),
                    css_class='form-group col-md-12 mb-3'
                ),
            ),
            Row(
                Column(
                    Field('verification_photo_1', css_class='mb-3'),
                    HTML('<small class="form-text text-muted">Additional photo for better accuracy (optional)</small>'),
                    css_class='form-group col-md-6 mb-3'
                ),
                Column(
                    Field('verification_photo_2', css_class='mb-3'),
                    HTML('<small class="form-text text-muted">Additional photo for better accuracy (optional)</small>'),
                    css_class='form-group col-md-6 mb-3'
                ),
            ),
            Row(
                Column('encoding_quality', css_class='form-group col-md-6 mb-3'),
            ),
            FormActions(
                Submit('enroll', 'Enroll Face', css_class='btn btn-primary btn-lg'),
                HTML('<a href="{% url \'attendance:face_enrollment_list\' %}" class="btn btn-secondary btn-lg ml-2">Cancel</a>')
            )
        )

    def clean_enrollment_photo(self):
        photo = self.cleaned_data.get('enrollment_photo')
        if photo:
            # Validate file size (max 5MB)
            if photo.size > 5 * 1024 * 1024:
                raise ValidationError("Image file too large. Please keep it under 5MB.")
            
            # Validate file type
            if not photo.content_type.startswith('image/'):
                raise ValidationError("Please upload a valid image file.")
        
        return photo

    def clean_student(self):
        student = self.cleaned_data.get('student')
        if student:
            # Check if student already has an active encoding
            if FaceEncoding.objects.filter(student=student, is_active=True).exists():
                raise ValidationError("This student already has an active face encoding.")
        return student


class AttendanceSessionForm(forms.ModelForm):
    """Form for creating and managing attendance sessions"""
    
    class Meta:
        model = AttendanceSession
        fields = [
            'name', 'description', 'department', 'academic_session', 
            'semester', 'start_time', 'end_time', 'auto_end_duration',
            'attendance_tolerance', 'allow_manual_attendance'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Computer Science - Morning Class'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'department': forms.Select(attrs={'class': 'form-control'}),
            'academic_session': forms.Select(attrs={'class': 'form-control'}),
            'semester': forms.Select(attrs={'class': 'form-control'}),
            'start_time': forms.DateTimeInput(attrs={
                'class': 'form-control', 
                'type': 'datetime-local'
            }),
            'end_time': forms.DateTimeInput(attrs={
                'class': 'form-control', 
                'type': 'datetime-local'
            }),
            'auto_end_duration': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., 2:00:00 for 2 hours'
            }),
            'attendance_tolerance': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.1',
                'min': '0.1',
                'max': '0.9'
            }),
            'allow_manual_attendance': forms.CheckboxInput(attrs={'class': 'form-check-input'})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Set default values
        if not self.instance.pk:
            self.fields['start_time'].initial = timezone.now().replace(second=0, microsecond=0)
            self.fields['attendance_tolerance'].initial = 0.6
            self.fields['allow_manual_attendance'].initial = True

        # Crispy forms helper
        self.helper = FormHelper()
        self.helper.layout = Layout(
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-calendar-alt"></i> Session Details</h5>'),
            Row(
                Column('name', css_class='form-group col-md-8 mb-3'),
                Column('department', css_class='form-group col-md-4 mb-3'),
            ),
            Row(
                Column('description', css_class='form-group col-md-12 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-graduation-cap"></i> Academic Context</h5>'),
            Row(
                Column('academic_session', css_class='form-group col-md-6 mb-3'),
                Column('semester', css_class='form-group col-md-6 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-clock"></i> Timing</h5>'),
            Row(
                Column('start_time', css_class='form-group col-md-4 mb-3'),
                Column('end_time', css_class='form-group col-md-4 mb-3'),
                Column('auto_end_duration', css_class='form-group col-md-4 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-cogs"></i> Configuration</h5>'),
            Row(
                Column('attendance_tolerance', css_class='form-group col-md-6 mb-3'),
                Column(
                    Field('allow_manual_attendance', css_class='form-check-input'),
                    HTML('<label class="form-check-label" for="id_allow_manual_attendance">Allow Manual Attendance</label>'),
                    css_class='form-group col-md-6 mb-3'
                ),
            ),
            FormActions(
                Submit('create', 'Create Session', css_class='btn btn-success btn-lg'),
                HTML('<a href="{% url \'attendance:session_list\' %}" class="btn btn-secondary btn-lg ml-2">Cancel</a>')
            )
        )

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')
        
        if start_time and end_time:
            if end_time <= start_time:
                raise ValidationError("End time must be after start time.")
        
        return cleaned_data


class ManualAttendanceForm(forms.ModelForm):
    """Form for manual attendance entry"""
    
    class Meta:
        model = AttendanceRecord
        fields = [
            'student', 'status', 'check_in_time', 'check_out_time',
            'location', 'notes'
        ]
        widgets = {
            'student': forms.Select(attrs={'class': 'form-control select2'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
            'check_in_time': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }),
            'check_out_time': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }),
            'location': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Room 101, Lab A'
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional notes about this attendance record'
            })
        }

    def __init__(self, session=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.session = session
        
        if session:
            # Filter students by session's department/semester
            students = Student.objects.filter(
                admission_student__choosen_department=session.department
            )
            if session.semester:
                students = students.filter(semester=session.semester)
            
            # Exclude students who already have attendance for this session
            existing_attendance = AttendanceRecord.objects.filter(
                session=session
            ).values_list('student_id', flat=True)
            
            students = students.exclude(id__in=existing_attendance)
            self.fields['student'].queryset = students
        
        # Set default check-in time to now
        if not self.instance.pk:
            self.fields['check_in_time'].initial = timezone.now().replace(second=0, microsecond=0)

        # Crispy forms helper
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Row(
                Column('student', css_class='form-group col-md-6 mb-3'),
                Column('status', css_class='form-group col-md-6 mb-3'),
            ),
            Row(
                Column('check_in_time', css_class='form-group col-md-6 mb-3'),
                Column('check_out_time', css_class='form-group col-md-6 mb-3'),
            ),
            Row(
                Column('location', css_class='form-group col-md-12 mb-3'),
            ),
            Row(
                Column('notes', css_class='form-group col-md-12 mb-3'),
            ),
            FormActions(
                Submit('save', 'Mark Attendance', css_class='btn btn-primary btn-lg'),
                HTML('<button type="button" class="btn btn-secondary btn-lg ml-2" data-dismiss="modal">Cancel</button>')
            )
        )

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.session:
            instance.session = self.session
            instance.method = 'manual'
        if commit:
            instance.save()
        return instance


class AttendanceKioskForm(forms.ModelForm):
    """Form for configuring attendance kiosks"""
    
    class Meta:
        model = AttendanceKiosk
        fields = [
            'name', 'location', 'department', 'device_id', 'ip_address',
            'mac_address', 'is_active', 'camera_enabled', 'recognition_tolerance',
            'auto_capture_enabled'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'department': forms.Select(attrs={'class': 'form-control'}),
            'device_id': forms.TextInput(attrs={'class': 'form-control'}),
            'ip_address': forms.TextInput(attrs={'class': 'form-control'}),
            'mac_address': forms.TextInput(attrs={'class': 'form-control'}),
            'recognition_tolerance': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.1',
                'min': '0.1',
                'max': '0.9'
            }),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'camera_enabled': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'auto_capture_enabled': forms.CheckboxInput(attrs={'class': 'form-check-input'})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Crispy forms helper
        self.helper = FormHelper()
        self.helper.layout = Layout(
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-desktop"></i> Kiosk Information</h5>'),
            Row(
                Column('name', css_class='form-group col-md-6 mb-3'),
                Column('location', css_class='form-group col-md-6 mb-3'),
            ),
            Row(
                Column('department', css_class='form-group col-md-12 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-network-wired"></i> Device Configuration</h5>'),
            Row(
                Column('device_id', css_class='form-group col-md-4 mb-3'),
                Column('ip_address', css_class='form-group col-md-4 mb-3'),
                Column('mac_address', css_class='form-group col-md-4 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-cog"></i> Settings</h5>'),
            Row(
                Column('recognition_tolerance', css_class='form-group col-md-4 mb-3'),
                Column(
                    Field('is_active', css_class='form-check-input'),
                    HTML('<label class="form-check-label">Active</label>'),
                    css_class='form-group col-md-2 mb-3'
                ),
                Column(
                    Field('camera_enabled', css_class='form-check-input'),
                    HTML('<label class="form-check-label">Camera Enabled</label>'),
                    css_class='form-group col-md-3 mb-3'
                ),
                Column(
                    Field('auto_capture_enabled', css_class='form-check-input'),
                    HTML('<label class="form-check-label">Auto Capture</label>'),
                    css_class='form-group col-md-3 mb-3'
                ),
            ),
            FormActions(
                Submit('save', 'Save Kiosk', css_class='btn btn-primary btn-lg'),
                HTML('<a href="{% url \'attendance:kiosk_list\' %}" class="btn btn-secondary btn-lg ml-2">Cancel</a>')
            )
        )


class AttendanceReportForm(forms.ModelForm):
    """Form for generating attendance reports"""
    
    class Meta:
        model = AttendanceReport
        fields = [
            'title', 'report_type', 'format', 'start_date', 'end_date',
            'department', 'semester', 'specific_student'
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'report_type': forms.Select(attrs={'class': 'form-control'}),
            'format': forms.Select(attrs={'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'department': forms.Select(attrs={'class': 'form-control'}),
            'semester': forms.Select(attrs={'class': 'form-control'}),
            'specific_student': forms.Select(attrs={'class': 'form-control select2'})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Make some fields optional
        self.fields['department'].required = False
        self.fields['semester'].required = False
        self.fields['specific_student'].required = False
        
        # Set default dates
        if not self.instance.pk:
            today = timezone.now().date()
            self.fields['end_date'].initial = today
            self.fields['start_date'].initial = today.replace(day=1)  # First day of month

        # Crispy forms helper
        self.helper = FormHelper()
        self.helper.layout = Layout(
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-file-alt"></i> Report Configuration</h5>'),
            Row(
                Column('title', css_class='form-group col-md-8 mb-3'),
                Column('format', css_class='form-group col-md-4 mb-3'),
            ),
            Row(
                Column('report_type', css_class='form-group col-md-12 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-calendar"></i> Date Range</h5>'),
            Row(
                Column('start_date', css_class='form-group col-md-6 mb-3'),
                Column('end_date', css_class='form-group col-md-6 mb-3'),
            ),
            HTML('<h5 class="text-primary mb-3"><i class="fas fa-filter"></i> Filters (Optional)</h5>'),
            Row(
                Column('department', css_class='form-group col-md-6 mb-3'),
                Column('semester', css_class='form-group col-md-6 mb-3'),
            ),
            Row(
                Column('specific_student', css_class='form-group col-md-12 mb-3'),
            ),
            FormActions(
                Submit('generate', 'Generate Report', css_class='btn btn-success btn-lg'),
                HTML('<a href="{% url \'attendance:report_list\' %}" class="btn btn-secondary btn-lg ml-2">Cancel</a>')
            )
        )

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        
        if start_date and end_date:
            if end_date < start_date:
                raise ValidationError("End date must be after start date.")
            
            # Check if date range is not too large (e.g., max 1 year)
            if (end_date - start_date).days > 365:
                raise ValidationError("Date range cannot exceed 1 year.")
        
        return cleaned_data


class QuickAttendanceForm(forms.Form):
    """Quick form for taking attendance via facial recognition"""
    
    photo = forms.ImageField(
        widget=forms.ClearableFileInput(attrs={
            'accept': 'image/*',
            'class': 'form-control-file d-none',
            'capture': 'user',
            'id': 'quick-photo-input'
        }),
        required=False
    )
    
    session = forms.ModelChoiceField(
        queryset=AttendanceSession.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-control'}),
        empty_label="Select Active Session"
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Crispy forms helper
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Row(
                Column('session', css_class='form-group col-md-12 mb-3'),
            ),
            HTML('''
                <div class="text-center mb-3">
                    <div id="camera-preview" class="d-none">
                        <video id="video" width="320" height="240" autoplay></video>
                        <canvas id="canvas" width="320" height="240" class="d-none"></canvas>
                    </div>
                    <div id="photo-preview" class="d-none">
                        <img id="preview-image" src="" class="img-fluid" style="max-width: 320px;">
                    </div>
                </div>
            '''),
            Row(
                Column(
                    HTML('''
                        <button type="button" id="start-camera" class="btn btn-primary btn-lg btn-block">
                            <i class="fas fa-camera"></i> Start Camera
                        </button>
                        <button type="button" id="capture-photo" class="btn btn-success btn-lg btn-block d-none">
                            <i class="fas fa-camera-retro"></i> Capture Photo
                        </button>
                        <button type="button" id="retake-photo" class="btn btn-warning btn-lg btn-block d-none">
                            <i class="fas fa-redo"></i> Retake Photo
                        </button>
                    '''),
                    css_class='col-md-12'
                ),
            ),
            Field('photo'),
            FormActions(
                Submit('recognize', 'Recognize Face', css_class='btn btn-success btn-lg btn-block d-none', id='submit-btn'),
            )
        )


# Custom widget for better file input handling
class CameraCapture(forms.ClearableFileInput):
    """Custom widget for camera capture with preview"""
    
    template_name = 'attendance/widgets/camera_capture.html'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attrs.update({
            'accept': 'image/*',
            'capture': 'user',
            'class': 'camera-input'
        })