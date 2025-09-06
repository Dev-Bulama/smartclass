# django_school_management/chatbot/apps.py

from django.apps import AppConfig
from django.db.utils import OperationalError, ProgrammingError



class ChatbotConfig(AppConfig):
    """
    Django app configuration for the Chatbot application.
    """
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'django_school_management.chatbot'
    verbose_name = 'AI Chatbot'
    
    def ready(self):
        """
        Called when Django starts up and the app is ready.
        This is where we can safely import models and set up signals.
        """
        try:
            # Import signals to register them
            from . import signals
            
            # Initialize default chatbot settings if needed
            self.create_default_settings()
            
        except ImportError as e:
            # Handle gracefully if imports fail
            print(f"Warning: Could not initialize chatbot app: {e}")
    from django.db.utils import OperationalError, ProgrammingError

    def create_default_settings(self):
        try:
            from .models import ChatbotSettings
            if not ChatbotSettings.objects.exists():
                ChatbotSettings.objects.create(
                    widget_title="SmartClass Assistant",
                    welcome_message="Hello! I'm your SmartClass assistant. How can I help you today?",
                    is_enabled=True,
                    enable_typing_indicator=True,
                    enable_faq_suggestions=True,
                    response_delay=1.0,
                    max_conversation_length=50
                )
                print("✅ Created default chatbot settings")
        except (OperationalError, ProgrammingError):
            # Database tables not ready yet (before migrate)
            pass
        except Exception as e:
            print(f"Note: Could not create default chatbot settings: {e}")

    
    # def create_default_settings(self):
    #     """
    #     Create default chatbot settings when the app starts.
    #     """
    #     try:
    #         from .models import ChatbotSettings
            
    #         # Create default settings if none exist
    #         if not ChatbotSettings.objects.exists():
    #             ChatbotSettings.objects.create(
    #                 widget_title="SmartClass Assistant",
    #                 welcome_message="Hello! I'm your SmartClass assistant. How can I help you today?",
    #                 is_enabled=True,
    #                 enable_typing_indicator=True,
    #                 enable_faq_suggestions=True,
    #                 response_delay=1.0,
    #                 max_conversation_length=50
    #             )
    #             print("✅ Created default chatbot settings")
                
    #     except Exception as e:
    #         # Handle gracefully - this might run before migrations
    #         print(f"Note: Could not create default chatbot settings: {e}")
    #         print("This is normal if migrations haven't been run yet.")