import os
import json
import uuid
import logging
from datetime import timedelta
from typing import Dict, List, Optional, Any
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.db import transaction
from django.contrib.auth import get_user_model
from django.db.models import Q, Count

try:
    import openai
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

User = get_user_model()
logger = logging.getLogger(__name__)

class ChatbotAIService:
    """AI Service for processing chatbot messages"""
    
    def __init__(self):
        self.api_key = getattr(settings, 'OPENAI_API_KEY', '')
        self.model = getattr(settings, 'CHATBOT_MODEL', 'gpt-3.5-turbo')
        self.max_tokens = getattr(settings, 'CHATBOT_MAX_TOKENS', 150)
        self.temperature = getattr(settings, 'CHATBOT_TEMPERATURE', 0.7)
        self.similarity_threshold = getattr(settings, 'FAQ_SIMILARITY_THRESHOLD', 0.8)
        self.enable_llm_fallback = getattr(settings, 'ENABLE_LLM_FALLBACK', True)
        
        # Initialize OpenAI if available and configured
        if HAS_OPENAI and self.api_key:
            openai.api_key = self.api_key
        
    def validate_user_access(self, user) -> bool:
        """Check if user can access chatbot"""
        # Allow anonymous users for landing page chatbot
        if not user.is_authenticated:
            return True  # Allow anonymous users on landing page
        
        # Allow all authenticated users
        return True

    def get_user_context(self, user) -> str:
        """Get user context for personalized responses"""
        if not user.is_authenticated:
            return "anonymous_visitor"
        elif hasattr(user, 'student') and user.student:
            return "student"
        elif hasattr(user, 'teacher') and user.teacher:
            return "teacher"
        elif user.is_staff or user.is_superuser:
            return "admin"
        else:
            return "authenticated_user"
    
    def check_rate_limit(self, user) -> bool:
        """Check if user has exceeded rate limit"""
        if user.is_staff or user.is_superuser:
            return True
            
        cache_key = f"chatbot_rate_limit_{user.id}"
        current_count = cache.get(cache_key, 0)
        
        # Allow 50 messages per hour for regular users
        rate_limit = 50
        
        return current_count < rate_limit
    
    def increment_rate_limit(self, user):
        """Increment user's rate limit counter"""
        if user.is_staff or user.is_superuser:
            return
            
        cache_key = f"chatbot_rate_limit_{user.id}"
        current_count = cache.get(cache_key, 0)
        cache.set(cache_key, current_count + 1, 3600)  # 1 hour
    
    def suggest_faqs(self, user, limit: int = 5) -> List:
        """Get suggested FAQs for user"""
        from ..models import FAQ
        
        faqs = FAQ.objects.filter(
            is_active=True,
            is_featured=True
        ).order_by('-priority', '-created')[:limit]
        
        return list(faqs)
    
    def search_faqs(self, query: str, limit: int = 3) -> List:
        """Search FAQs by query"""
        from ..models import FAQ
        
        # Simple text search - can be enhanced with vector search later
        faqs = FAQ.objects.filter(
            Q(question__icontains=query) |
            Q(answer__icontains=query) |
            Q(keywords__icontains=query),
            is_active=True
        ).order_by('-priority')[:limit]
        
        return list(faqs)
    
    def process_user_message(self, user, message_content: str, conversation) -> Dict[str, Any]:
        """Process user message and generate AI response"""
        try:
            # First, try to find matching FAQ
            matching_faqs = self.search_faqs(message_content)
            
            if matching_faqs:
                # Use FAQ response
                best_faq = matching_faqs[0]
                response_content = best_faq.answer
                source = "faq"
                confidence = 0.85
                matched_faq = best_faq
            else:
                # Fallback to AI response or simple response
                if HAS_OPENAI and self.api_key and self.enable_llm_fallback:
                    response_content = self._generate_ai_response(user, message_content, conversation)
                    source = "ai"
                    confidence = 0.75
                else:
                    # Simple fallback response
                    response_content = self._generate_fallback_response(message_content)
                    source = "fallback"
                    confidence = 0.50
                
                matched_faq = None
            
            return {
                'content': response_content,
                'source': source,
                'confidence': confidence,
                'matched_faq': matched_faq,
                'metadata': {
                    'processing_time': timezone.now(),
                    'user_id': user.id
                }
            }
            
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")
            return {
                'content': "I'm having trouble processing your message right now. Please try again later.",
                'source': "error",
                'confidence': 0.0,
                'matched_faq': None,
                'metadata': {
                    'error': str(e),
                    'processing_time': timezone.now(),
                    'user_id': user.id
                }
            }
    
    def _generate_ai_response(self, user, message_content: str, conversation) -> str:
        """Generate AI response using OpenAI"""
        try:
            # Build context from conversation history
            context = self._build_conversation_context(conversation)
            
            # Create system prompt for school management context
            system_prompt = """You are a helpful AI assistant for a school management system. 
            You can help with questions about:
            - Student enrollment and registration
            - Academic schedules and courses
            - Teacher information
            - School policies and procedures
            - General school-related inquiries
            
            Please provide helpful, accurate, and professional responses. 
            If you're unsure about specific school policies, suggest contacting the administration."""
            
            messages = [
                {"role": "system", "content": system_prompt},
                *context,
                {"role": "user", "content": message_content}
            ]
            
            response = openai.ChatCompletion.create(
                model=self.model,
                messages=messages,
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            return self._generate_fallback_response(message_content)
    
    def _build_conversation_context(self, conversation, max_messages: int = 10):
        """Build conversation context for AI"""
        messages = conversation.messages.order_by('-created')[:max_messages]
        context = []
        
        for message in reversed(messages):
            role = "user" if message.is_from_user else "assistant"
            context.append({
                "role": role,
                "content": message.content
            })
        
        return context
    
    def _generate_fallback_response(self, message_content: str) -> str:
        """Generate simple fallback response when AI is not available"""
        message_lower = message_content.lower()
        
        # Simple keyword-based responses
        if any(word in message_lower for word in ['hello', 'hi', 'hey', 'good morning', 'good afternoon']):
            return "Hello! I'm here to help you with school-related questions. How can I assist you today?"
        
        elif any(word in message_lower for word in ['thank', 'thanks']):
            return "You're welcome! Is there anything else I can help you with?"
        
        elif any(word in message_lower for word in ['help', 'support']):
            return "I'm here to help! You can ask me about student enrollment, courses, schedules, or general school information."
        
        elif any(word in message_lower for word in ['course', 'class', 'subject']):
            return "For course information, you can check the academic section or contact your academic advisor. Is there something specific you'd like to know?"
        
        elif any(word in message_lower for word in ['schedule', 'timetable']):
            return "Schedule information is available in your student portal. You can also contact the registrar's office for assistance."
        
        elif any(word in message_lower for word in ['admission', 'enroll', 'register']):
            return "For admission and enrollment questions, please contact the admissions office. They can provide detailed information about the application process."
        
        else:
            return "Thank you for your question. For specific information, please contact the school administration or check the relevant section in your dashboard."
    
    def clear_cache(self):
        """Clear AI service cache"""
        # Clear relevant caches when settings change
        cache.clear()
        logger.info("AI service cache cleared")


class ConversationManager:
    """Manager for handling conversations and messages"""
    
    @staticmethod
    def get_or_create_conversation(user, session_key=None):
        """Get or create conversation for user"""
        from ..models import Conversation
        
        # Try to get active conversation
        conversation = Conversation.objects.filter(
            user=user,
            is_active=True
        ).first()
        
        if not conversation:
            conversation = Conversation.objects.create(
                user=user,
                session_key=session_key or str(uuid.uuid4()),
                is_active=True,
                started_at=timezone.now()
            )
        
        return conversation
    
    @staticmethod
    def add_message(conversation, content: str, is_from_user: bool, 
                   response_source: str = None, confidence_score: float = None, 
                   matched_faq=None, **kwargs):
        """Add message to conversation"""
        from ..models import Message
        
        with transaction.atomic():
            message = Message.objects.create(
                conversation=conversation,
                content=content,
                is_from_user=is_from_user,
                response_source=response_source,
                confidence_score=confidence_score,
                matched_faq=matched_faq,
                created=timezone.now()
            )
            
            # Update conversation last activity
            conversation.last_message_at = timezone.now()
            conversation.save(update_fields=['last_message_at'])
        
        return message
    
    @staticmethod
    def end_conversation(conversation):
        """End conversation"""
        conversation.is_active = False
        conversation.ended_at = timezone.now()
        conversation.save(update_fields=['is_active', 'ended_at'])


# Service factory functions
def get_ai_service():
    """Get AI service instance"""
    return ChatbotAIService

def get_conversation_manager():
    """Get conversation manager instance"""
    return ConversationManager