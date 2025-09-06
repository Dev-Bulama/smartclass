from django.urls import path, include
from . import views

app_name = 'chatbot'

# Main chat interface URLs
chat_patterns = [
    path('', views.chat_interface, name='chat_interface'),
    path('send/', views.send_message, name='send_message'),
    path('history/', views.conversation_history, name='conversation_history'),
    path('history/<uuid:conversation_id>/', views.conversation_history, name='conversation_detail'),
    path('feedback/<uuid:conversation_id>/', views.conversation_feedback, name='conversation_feedback'),
    path('end/<uuid:conversation_id>/', views.end_conversation, name='end_conversation'),
    path('rate/<int:message_id>/', views.rate_message, name='rate_message'),
]

# FAQ URLs
faq_patterns = [
    path('', views.faq_list, name='faq_list'),
    path('<int:faq_id>/', views.faq_detail, name='faq_detail'),
]

# Admin URLs
admin_patterns = [
    path('', views.admin_dashboard, name='admin_dashboard'),
    path('faqs/', views.admin_faq_manage, name='admin_faq_manage'),
    path('faqs/create/', views.admin_faq_create, name='admin_faq_create'),
    path('faqs/<int:faq_id>/edit/', views.admin_faq_edit, name='admin_faq_edit'),
    path('settings/', views.admin_settings, name='admin_settings'),
    path('analytics/', views.admin_analytics, name='admin_analytics'),
]

# API URLs
api_patterns = [
    path('status/', views.api_chatbot_status, name='api_status'),
    path('suggestions/', views.api_faq_suggestions, name='api_suggestions'),
    path('conversations/<uuid:conversation_id>/messages/', 
         views.api_conversation_messages, name='api_conversation_messages'),
]

# Main URL patterns
urlpatterns = [
    # Chat interface
    path('chat/', include(chat_patterns)),
    
    # FAQ system
    path('faq/', include(faq_patterns)),
    
    # Admin interface
    path('admin/', include(admin_patterns)),
    
    # API endpoints
    path('api/', include(api_patterns)),
]