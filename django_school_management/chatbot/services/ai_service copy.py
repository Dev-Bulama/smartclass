import openai
import time
import re
from typing import Dict, List, Optional, Tuple
from difflib import SequenceMatcher
from django.conf import settings
from django.utils import timezone
from django.core.cache import cache
from django.db.models import Q
import logging

from ..models import FAQ, Conversation, Message, ChatbotSettings, ChatbotAnalytics

logger = logging.getLogger(__name__)


class ChatbotAIService:
    """Core AI service for the chatbot system"""
    
    def __init__(self):
        self.settings = ChatbotSettings.get_settings()
        if self.settings.enable_openai_fallback:
            openai.api_key = getattr(settings, 'OPENAI_API_KEY', None)
        
        # Cache keys
        self.faq_cache_key = 'chatbot_active_faqs'
        self.settings_cache_key = 'chatbot_settings'
    
    def process_user_message(self, user, message_content: str, conversation: Conversation) -> Dict:
        """
        Process a user message and generate an appropriate response
        
        Returns:
            Dict containing response data with keys:
            - content: str (response message)
            - source: str (faq/openai/fallback)
            - confidence: float (0.0 to 1.0)
            - matched_faq: FAQ object or None
            - metadata: dict with additional info
        """
        start_time = time.time()
        
        try:
            # Clean and normalize the message
            cleaned_message = self._clean_message(message_content)
            
            # First, try to match with FAQ
            faq_result = self._match_faq(cleaned_message, user)
            
            if faq_result['matched'] and faq_result['confidence'] >= self.settings.faq_similarity_threshold:
                # FAQ match found
                response_data = {
                    'content': faq_result['faq'].answer,
                    'source': 'faq',
                    'confidence': faq_result['confidence'],
                    'matched_faq': faq_result['faq'],
                    'metadata': {
                        'faq_id': faq_result['faq'].id,
                        'category': faq_result['faq'].category.name
                    }
                }
                
                # Update FAQ statistics
                faq_result['faq'].increment_view_count()
                
            elif self.settings.enable_openai_fallback and openai.api_key:
                # Use OpenAI for response
                openai_result = self._get_openai_response(cleaned_message, user, conversation)
                response_data = {
                    'content': openai_result['content'],
                    'source': 'openai',
                    'confidence': 0.9,  # High confidence for OpenAI responses
                    'matched_faq': None,
                    'metadata': {
                        'model': openai_result['model'],
                        'tokens_used': openai_result['tokens_used']
                    }
                }
                
            else:
                # Fallback response
                response_data = {
                    'content': self._get_fallback_response(user),
                    'source': 'fallback',
                    'confidence': 0.5,
                    'matched_faq': None,
                    'metadata': {}
                }
            
            # Calculate response time
            response_time_ms = int((time.time() - start_time) * 1000)
            response_data['metadata']['response_time_ms'] = response_time_ms
            
            # Log the interaction
            self._log_interaction(user, message_content, response_data)
            
            return response_data
            
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")
            return {
                'content': "I'm experiencing some technical difficulties. Please try again later.",
                'source': 'fallback',
                'confidence': 0.0,
                'matched_faq': None,
                'metadata': {'error': str(e)}
            }
    
    def _clean_message(self, message: str) -> str:
        """Clean and normalize user message"""
        # Remove extra whitespace
        message = re.sub(r'\s+', ' ', message.strip())
        
        # Convert to lowercase for matching
        message = message.lower()
        
        # Remove punctuation for better matching
        message = re.sub(r'[^\w\s]', '', message)
        
        return message
    
    def _match_faq(self, message: str, user) -> Dict:
        """
        Match user message with FAQ entries
        
        Returns:
            Dict with keys: matched (bool), faq (FAQ object), confidence (float)
        """
        # Get cached FAQs or fetch from database
        faqs = cache.get(self.faq_cache_key)
        if faqs is None:
            faqs = list(FAQ.objects.filter(is_active=True).select_related('category'))
            cache.set(self.faq_cache_key, faqs, 300)  # Cache for 5 minutes
        
        best_match = None
        best_confidence = 0.0
        
        for faq in faqs:
            # Check if FAQ is relevant for this user
            if not faq.is_relevant_for_user(user):
                continue
            
            # Calculate similarity with question
            question_similarity = self._calculate_similarity(message, faq.question.lower())
            
            # Check keywords if available
            keyword_similarity = 0.0
            if faq.keywords:
                keywords = [k.strip().lower() for k in faq.keywords.split(',')]
                for keyword in keywords:
                    if keyword in message:
                        keyword_similarity = max(keyword_similarity, 1.0)
                    else:
                        keyword_similarity = max(
                            keyword_similarity,
                            self._calculate_similarity(message, keyword)
                        )
            
            # Combine similarities with weights
            overall_similarity = (question_similarity * 0.7) + (keyword_similarity * 0.3)
            
            if overall_similarity > best_confidence:
                best_confidence = overall_similarity
                best_match = faq
        
        return {
            'matched': best_match is not None,
            'faq': best_match,
            'confidence': best_confidence
        }
    
    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """Calculate similarity between two text strings"""
        return SequenceMatcher(None, text1, text2).ratio()
    
    def _get_openai_response(self, message: str, user, conversation: Conversation) -> Dict:
        """Get response from OpenAI GPT"""
        try:
            # Build context from conversation history
            context = self._build_conversation_context(conversation, user)
            
            # Create the messages for OpenAI
            messages = [
                {
                    "role": "system",
                    "content": self._get_system_prompt(user)
                }
            ]
            
            # Add conversation history (last 10 messages)
            for msg in context[-10:]:
                role = "user" if msg.is_from_user else "assistant"
                messages.append({
                    "role": role,
                    "content": msg.content
                })
            
            # Add current message
            messages.append({
                "role": "user",
                "content": message
            })
            
            # Call OpenAI API
            response = openai.ChatCompletion.create(
                model=getattr(settings, 'CHATBOT_MODEL', 'gpt-3.5-turbo'),
                messages=messages,
                max_tokens=getattr(settings, 'CHATBOT_MAX_TOKENS', 150),
                temperature=getattr(settings, 'CHATBOT_TEMPERATURE', 0.7),
                user=str(user.id)  # For OpenAI tracking
            )
            
            return {
                'content': response.choices[0].message.content.strip(),
                'model': response.model,
                'tokens_used': response.usage.total_tokens
            }
            
        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            raise e
    
    def _build_conversation_context(self, conversation: Conversation, user) -> List:
        """Build conversation context for AI"""
        return conversation.messages.order_by('created')
    
    def _get_system_prompt(self, user) -> str:
        """Generate system prompt based on user role"""
        base_prompt = """You are SmartClass AI Assistant, a helpful chatbot for a school management system. 
        You help students, teachers, and administrators with questions about:
        - Academic information (courses, schedules, grades)
        - Administrative processes (enrollment, attendance, records)
        - General school policies and procedures
        - Technical support for the platform
        
        Keep responses concise, helpful, and professional. If you don't know something specific about the school, 
        ask for clarification or suggest they contact the appropriate office."""
        
        # Customize based on user role
        if hasattr(user, 'requested_role'):
            if user.requested_role == 'student':
                base_prompt += "\n\nYou are specifically helping a student. Focus on student-relevant information."
            elif user.requested_role == 'teacher':
                base_prompt += "\n\nYou are helping a teacher. Include information about teaching tools and administrative tasks."
            elif user.requested_role == 'admin':
                base_prompt += "\n\nYou are helping an administrator. Include system management and oversight information."
        
        return base_prompt
    
    def _get_fallback_response(self, user) -> str:
        """Generate fallback response when no match is found"""
        fallback_responses = [
            "I'm not sure I understand your question. Could you please rephrase it?",
            "I don't have information about that specific topic. Would you like me to help you find the right person to contact?",
            "I couldn't find a good answer to your question. Can you provide more details?",
            "That's an interesting question! I might need more context to give you a helpful answer.",
        ]
        
        # Simple rotation based on user ID
        index = hash(str(user.id)) % len(fallback_responses)
        return fallback_responses[index]
    
    def _log_interaction(self, user, message_content: str, response_data: Dict):
        """Log the interaction for analytics"""
        try:
            # Update daily analytics
            analytics = ChatbotAnalytics.get_or_create_today()
            
            if response_data['source'] == 'faq':
                analytics.faq_responses += 1
            elif response_data['source'] == 'openai':
                analytics.openai_responses += 1
                analytics.openai_tokens_used += response_data['metadata'].get('tokens_used', 0)
            else:
                analytics.fallback_responses += 1
            
            analytics.total_messages += 1
            analytics.save()
            
        except Exception as e:
            logger.error(f"Error logging interaction: {str(e)}")
    
    def suggest_faqs(self, user, limit: int = 5) -> List[FAQ]:
        """Suggest relevant FAQs for the user"""
        faqs = FAQ.objects.filter(is_active=True).select_related('category')
        
        # Filter by user role if targeting is specified
        relevant_faqs = []
        for faq in faqs:
            if faq.is_relevant_for_user(user):
                relevant_faqs.append(faq)
        
        # Sort by priority and view count
        relevant_faqs.sort(key=lambda x: (x.priority, x.view_count), reverse=True)
        
        return relevant_faqs[:limit]
    
    def get_conversation_summary(self, conversation: Conversation) -> str:
        """Generate a summary of the conversation"""
        messages = conversation.messages.all()
        if not messages:
            return "No messages in this conversation."
        
        user_messages = [msg.content for msg in messages if msg.is_from_user]
        if not user_messages:
            return "No user messages found."
        
        # Simple summary - take first user message and count
        summary = f"Started with: '{user_messages[0][:100]}...'"
        summary += f" ({len(messages)} messages total)"
        
        return summary
    
    def validate_user_access(self, user) -> bool:
        """Check if user can access the chatbot"""
        return self.settings.can_user_access(user)
    
    def get_rate_limit_key(self, user) -> str:
        """Get cache key for rate limiting"""
        return f"chatbot_rate_limit_{user.id}_{timezone.now().hour}"
    
    def check_rate_limit(self, user) -> bool:
        """Check if user has exceeded rate limit"""
        if not self.settings.rate_limit_messages:
            return True  # No rate limiting
        
        key = self.get_rate_limit_key(user)
        current_count = cache.get(key, 0)
        
        return current_count < self.settings.rate_limit_messages
    
    def increment_rate_limit(self, user):
        """Increment user's rate limit counter"""
        if not self.settings.rate_limit_messages:
            return
        
        key = self.get_rate_limit_key(user)
        current_count = cache.get(key, 0)
        cache.set(key, current_count + 1, 3600)  # Cache for 1 hour
    
    def clear_cache(self):
        """Clear all chatbot-related cache"""
        cache.delete(self.faq_cache_key)
        cache.delete(self.settings_cache_key)


class ConversationManager:
    """Manages conversation lifecycle and operations"""
    
    @staticmethod
    def create_conversation(user, session_key: str = None, ip_address: str = None, 
                          user_agent: str = None) -> Conversation:
        """Create a new conversation"""
        conversation = Conversation.objects.create(
            user=user,
            session_key=session_key,
            ip_address=ip_address,
            user_agent=user_agent
        )
        return conversation
    
    @staticmethod
    def get_or_create_conversation(user, session_key: str = None) -> Conversation:
        """Get active conversation or create new one"""
        # Try to find an active conversation for this user
        conversation = Conversation.objects.filter(
            user=user,
            is_active=True
        ).first()
        
        if not conversation:
            conversation = ConversationManager.create_conversation(
                user=user,
                session_key=session_key
            )
        
        return conversation
    
    @staticmethod
    def add_message(conversation: Conversation, content: str, is_from_user: bool = True,
                   response_source: str = 'faq', confidence_score: float = 0.0,
                   matched_faq: FAQ = None, **metadata) -> Message:
        """Add a message to the conversation"""
        message = Message.objects.create(
            conversation=conversation,
            content=content,
            is_from_user=is_from_user,
            response_source=response_source,
            confidence_score=confidence_score,
            matched_faq=matched_faq,
            openai_model=metadata.get('model', ''),
            openai_tokens_used=metadata.get('tokens_used', 0),
            response_time_ms=metadata.get('response_time_ms', 0)
        )
        return message
    
    @staticmethod
    def end_conversation(conversation: Conversation):
        """End an active conversation"""
        conversation.is_active = False
        conversation.save()
    
    @staticmethod
    def cleanup_old_conversations(days: int = 30):
        """Clean up old conversations"""
        cutoff_date = timezone.now() - timezone.timedelta(days=days)
        old_conversations = Conversation.objects.filter(
            last_message_at__lt=cutoff_date,
            is_active=False
        )
        
        count = old_conversations.count()
        old_conversations.delete()
        
        return count