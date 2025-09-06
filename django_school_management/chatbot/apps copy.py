from django.apps import AppConfig


class ChatbotConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'django_school_management.chatbot'
    verbose_name = 'AI Chatbot System'
    
    def ready(self):
        """Initialize the chatbot app"""
        try:
            # Import signals to register them
            import django_school_management.chatbot.signals
            
            # Import and initialize services
            from .services.ai_service import ChatbotAIService
            from .models import ChatbotSettings
            
            # Ensure default settings exist
            self.ensure_default_settings()
            
            # Clear any existing cache on startup
            self.clear_startup_cache()
            
            print("✅ Chatbot app initialized successfully")
            
        except ImportError as e:
            print(f"⚠️  Warning: Could not import chatbot signals: {e}")
        except Exception as e:
            print(f"❌ Error initializing chatbot app: {e}")
    
    def ensure_default_settings(self):
        """Ensure default chatbot settings exist"""
        try:
            from .models import ChatbotSettings
            
            # Create default settings if none exist
            if not ChatbotSettings.objects.exists():
                ChatbotSettings.objects.create(
                    widget_title='SmartClass Assistant',
                    welcome_message="Hello! I'm your SmartClass AI assistant. How can I help you today?",
                    widget_color='#007bff',
                    widget_position='bottom-right',
                    is_enabled=True,
                    enable_faq_suggestions=True,
                    enable_typing_indicator=True,
                    auto_open_delay=0,
                    enable_openai_fallback=True,
                    faq_similarity_threshold=0.8,
                    max_conversation_length=50,
                    allowed_roles='student,teacher,admin',
                    rate_limit_messages=30
                )
                print("✅ Default chatbot settings created")
            
        except Exception as e:
            print(f"⚠️  Warning: Could not create default chatbot settings: {e}")
    
    def clear_startup_cache(self):
        """Clear chatbot-related cache on startup"""
        try:
            from django.core.cache import cache
            
            cache_keys = [
                'chatbot_active_faqs',
                'chatbot_settings',
                'chatbot_categories'
            ]
            
            for key in cache_keys:
                cache.delete(key)
                
            print("✅ Chatbot cache cleared on startup")
            
        except Exception as e:
            print(f"⚠️  Warning: Could not clear chatbot cache: {e}")
    
    @staticmethod
    def get_version():
        """Get chatbot version"""
        return "1.0.0"
    
    @staticmethod
    def get_features():
        """Get list of chatbot features"""
        return [
            'AI-powered responses with OpenAI GPT integration',
            'FAQ knowledge base with smart matching',
            'Real-time conversation interface',
            'User role-based responses',
            'Message rating and feedback system',
            'Conversation history and analytics',
            'Admin dashboard for FAQ management',
            'Floating widget for easy access',
            'Mobile-responsive design',
            'Rate limiting and spam protection'
        ]