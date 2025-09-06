from django.urls import path
from . import views

app_name = 'attendance'

urlpatterns = [
    # Dashboard and Overview
    path('', views.AttendanceDashboardView.as_view(), name='dashboard'),
    path('analytics/', views.attendance_analytics, name='analytics'),
    
    # Face Enrollment URLs
    path('face-enrollment/', views.FaceEnrollmentListView.as_view(), name='face_enrollment_list'),
    path('face-enrollment/create/', views.FaceEnrollmentCreateView.as_view(), name='face_enrollment_create'),
    path('face-enrollment/<uuid:pk>/toggle-active/', views.face_encoding_toggle_active, name='face_encoding_toggle_active'),
    path('face-enrollment/<uuid:pk>/retrain/', views.face_encoding_retrain, name='face_encoding_retrain'),
    
    # Attendance Session URLs
    path('sessions/', views.AttendanceSessionListView.as_view(), name='session_list'),
    path('sessions/create/', views.AttendanceSessionCreateView.as_view(), name='session_create'),
    path('sessions/<uuid:pk>/', views.AttendanceSessionDetailView.as_view(), name='session_detail'),
    path('sessions/<uuid:pk>/end/', views.session_end, name='session_end'),
    
    # Manual Attendance URLs
    path('sessions/<uuid:session_pk>/manual-attendance/', views.manual_attendance_create, name='manual_attendance_create'),
    
    # Quick Attendance
    path('quick-attendance/', views.quick_attendance, name='quick_attendance'),
    
    # Kiosk Management URLs
    path('kiosks/', views.AttendanceKioskListView.as_view(), name='kiosk_list'),
    path('kiosks/create/', views.AttendanceKioskCreateView.as_view(), name='kiosk_create'),
    path('kiosks/<uuid:pk>/edit/', views.AttendanceKioskCreateView.as_view(), name='kiosk_edit'),
    
    # Kiosk Interface URLs
    path('kiosk/', views.KioskInterfaceView.as_view(), name='kiosk_interface'),
    
    # Report URLs
    path('reports/', views.AttendanceReportListView.as_view(), name='report_list'),
    path('reports/create/', views.AttendanceReportCreateView.as_view(), name='report_create'),
    path('reports/<uuid:pk>/download/', views.download_attendance_report, name='report_download'),
    
    # API URLs for Kiosk Integration
    path('api/kiosk/recognize/', views.kiosk_recognize_face, name='kiosk_recognize_api'),
    path('api/kiosk/heartbeat/', views.kiosk_heartbeat, name='kiosk_heartbeat_api'),
]