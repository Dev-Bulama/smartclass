"""
Django School Management - AI Chatbot System

This module provides an intelligent chatbot system for the Django School Management platform.

Features:
- AI-powered responses using OpenAI GPT
- FAQ knowledge base with smart matching
- Real-time conversation interface
- User role-based responses
- Admin dashboard for management
- Analytics and reporting

Version: 1.0.0
"""

default_app_config = 'django_school_management.chatbot.apps.ChatbotConfig'

# Version information
__version__ = '1.0.0'
__author__ = 'SmartClass Development Team'
__email__ = 'dev@smartclass.edu'

# Import main classes for easy access
from .services.ai_service import ChatbotAIService, ConversationManager
from .models import FAQ, FAQCategory, Conversation, Message, ChatbotSettings

__all__ = [
    'ChatbotAIService',
    'ConversationManager', 
    'FAQ',
    'FAQCategory',
    'Conversation',
    'Message',
    'ChatbotSettings'
]