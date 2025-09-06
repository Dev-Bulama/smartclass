# django_school_management/chatbot/__init__.py

"""
Chatbot Django App

This app provides AI-powered chatbot functionality for the school management system.
Features include:
- FAQ-based responses
- AI-powered conversations
- User conversation history
- Admin analytics and management
"""

# App configuration
default_app_config = 'django_school_management.chatbot.apps.ChatbotConfig'

# Version information
__version__ = '1.0.0'
__author__ = 'SmartClass Team'

# Import only when Django is fully loaded
def get_ai_service():
    """
    Lazy import of AI service to avoid Django app loading issues.
    Use this function instead of direct imports.
    """
    try:
        from .services.ai_service import ChatbotAIService
        return ChatbotAIService
    except ImportError as e:
        # Handle gracefully if dependencies aren't available
        print(f"Warning: Could not import ChatbotAIService: {e}")
        return None

def get_conversation_manager():
    """
    Lazy import of conversation manager to avoid Django app loading issues.
    Use this function instead of direct imports.
    """
    try:
        from .services.ai_service import ConversationManager
        return ConversationManager
    except ImportError as e:
        # Handle gracefully if dependencies aren't available
        print(f"Warning: Could not import ConversationManager: {e}")
        return None

def get_chatbot_models():
    """
    Lazy import of chatbot models to avoid Django app loading issues.
    Use this function instead of direct imports.
    """
    try:
        from .models import FAQ, Conversation, Message, ChatbotSettings, ChatbotAnalytics
        return {
            'FAQ': FAQ,
            'Conversation': Conversation,
            'Message': Message,
            'ChatbotSettings': ChatbotSettings,
            'ChatbotAnalytics': ChatbotAnalytics
        }
    except ImportError as e:
        # Handle gracefully if dependencies aren't available
        print(f"Warning: Could not import chatbot models: {e}")
        return {}

# Module-level constants (safe to import)
CHATBOT_VERSION = __version__
DEFAULT_RESPONSE = "I'm sorry, I don't understand. Could you please rephrase your question?"
MAX_MESSAGE_LENGTH = 1000
DEFAULT_CONFIDENCE_THRESHOLD = 0.75

# Status constants
class ChatbotStatus:
    ACTIVE = 'active'
    INACTIVE = 'inactive'
    MAINTENANCE = 'maintenance'

# Response sources
class ResponseSource:
    FAQ = 'faq'
    AI = 'ai'
    FALLBACK = 'fallback'

# Message types
class MessageType:
    USER = 'user'
    BOT = 'bot'
    SYSTEM = 'system'