from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.core.cache import cache
from django.utils import timezone
from django.db.models import Count, Avg
import logging

from .models import FAQ, Message, Conversation, ChatbotAnalytics

logger = logging.getLogger(__name__)


@receiver(post_save, sender=FAQ)
def clear_faq_cache(sender, instance, **kwargs):
    """Clear FAQ cache when FAQ is saved"""
    cache.delete('chatbot_active_faqs')
    logger.info(f"FAQ cache cleared after saving FAQ: {instance.id}")


@receiver(post_delete, sender=FAQ)
def clear_faq_cache_on_delete(sender, instance, **kwargs):
    """Clear FAQ cache when FAQ is deleted"""
    cache.delete('chatbot_active_faqs')
    logger.info(f"FAQ cache cleared after deleting FAQ: {instance.id}")


@receiver(post_save, sender=Message)
def update_analytics_on_message(sender, instance, created, **kwargs):
    """Update daily analytics when a new message is created"""
    if created:
        try:
            # Get or create today's analytics
            today = timezone.now().date()
            analytics, created = ChatbotAnalytics.objects.get_or_create(
                date=today,
                defaults={
                    'total_conversations': 0,
                    'total_messages': 0,
                    'unique_users': 0,
                    'faq_responses': 0,
                    'openai_responses': 0,
                    'fallback_responses': 0,
                    'avg_response_time_ms': 0,
                    'openai_tokens_used': 0,
                    'openai_cost_usd': 0,
                    'avg_satisfaction_rating': 0.0,
                    'total_ratings': 0
                }
            )
            
            # Update message count
            analytics.total_messages += 1
            
            # Update response type counts (only for AI messages)
            if not instance.is_from_user:
                if instance.response_source == 'faq':
                    analytics.faq_responses += 1
                elif instance.response_source == 'openai':
                    analytics.openai_responses += 1
                    analytics.openai_tokens_used += instance.openai_tokens_used
                    
                    # Calculate OpenAI cost (rough estimate)
                    # GPT-3.5-turbo: ~$0.002 per 1K tokens
                    cost_per_token = 0.000002
                    analytics.openai_cost_usd += instance.openai_tokens_used * cost_per_token
                else:
                    analytics.fallback_responses += 1
                
                # Update average response time
                if instance.response_time_ms > 0:
                    total_responses = analytics.faq_responses + analytics.openai_responses + analytics.fallback_responses
                    if total_responses > 1:
                        analytics.avg_response_time_ms = (
                            (analytics.avg_response_time_ms * (total_responses - 1) + instance.response_time_ms) 
                            / total_responses
                        )
                    else:
                        analytics.avg_response_time_ms = instance.response_time_ms
            
            # Update unique users count
            unique_users_today = Conversation.objects.filter(
                last_message_at__date=today
            ).values('user').distinct().count()
            analytics.unique_users = unique_users_today
            
            # Update total conversations count
            conversations_today = Conversation.objects.filter(
                created__date=today
            ).count()
            analytics.total_conversations = conversations_today
            
            analytics.save()
            
        except Exception as e:
            logger.error(f"Error updating analytics for message {instance.id}: {str(e)}")


@receiver(post_save, sender=Conversation)
def update_satisfaction_analytics(sender, instance, **kwargs):
    """Update satisfaction ratings in analytics when conversation is rated"""
    if instance.satisfaction_rating:
        try:
            # Get today's analytics
            today = timezone.now().date()
            analytics, created = ChatbotAnalytics.objects.get_or_create(
                date=today,
                defaults={
                    'avg_satisfaction_rating': 0.0,
                    'total_ratings': 0
                }
            )
            
            # Recalculate satisfaction rating for today
            today_ratings = Conversation.objects.filter(
                last_message_at__date=today,
                satisfaction_rating__isnull=False
            ).aggregate(
                avg_rating=Avg('satisfaction_rating'),
                total_ratings=Count('satisfaction_rating')
            )
            
            analytics.avg_satisfaction_rating = today_ratings['avg_rating'] or 0.0
            analytics.total_ratings = today_ratings['total_ratings'] or 0
            analytics.save()
            
        except Exception as e:
            logger.error(f"Error updating satisfaction analytics: {str(e)}")


@receiver(post_save, sender=Message)
def auto_end_long_conversations(sender, instance, created, **kwargs):
    """Automatically end conversations that exceed the maximum length"""
    if created and instance.conversation:
        try:
            from .models import ChatbotSettings
            settings = ChatbotSettings.get_settings()
            
            if (instance.conversation.message_count >= settings.max_conversation_length and 
                instance.conversation.is_active):
                
                instance.conversation.is_active = False
                instance.conversation.save()
                
                # Add a system message about the conversation ending
                Message.objects.create(
                    conversation=instance.conversation,
                    content="This conversation has reached the maximum length and will now end. Feel free to start a new conversation if you need further assistance.",
                    is_from_user=False,
                    response_source='system'
                )
                
                logger.info(f"Auto-ended conversation {instance.conversation.id} due to length limit")
                
        except Exception as e:
            logger.error(f"Error auto-ending conversation: {str(e)}")


@receiver(post_save, sender=FAQ)
def log_faq_changes(sender, instance, created, **kwargs):
    """Log FAQ creation and updates for audit purposes"""
    if created:
        logger.info(f"New FAQ created: {instance.id} - {instance.question[:50]}...")
    else:
        logger.info(f"FAQ updated: {instance.id} - {instance.question[:50]}...")


@receiver(post_delete, sender=FAQ)
def log_faq_deletion(sender, instance, **kwargs):
    """Log FAQ deletion for audit purposes"""
    logger.info(f"FAQ deleted: {instance.id} - {instance.question[:50]}...")


@receiver(post_save, sender=Conversation)
def log_new_conversations(sender, instance, created, **kwargs):
    """Log new conversations for monitoring"""
    if created:
        logger.info(f"New conversation started: {instance.id} by user {instance.user.username}")


@receiver(post_save, sender=Message)
def detect_spam_patterns(sender, instance, created, **kwargs):
    """Detect potential spam patterns in messages"""
    if created and instance.is_from_user:
        try:
            # Check for rapid message sending
            recent_messages = Message.objects.filter(
                conversation__user=instance.conversation.user,
                is_from_user=True,
                created__gte=timezone.now() - timezone.timedelta(minutes=1)
            ).count()
            
            if recent_messages > 10:
                logger.warning(
                    f"Potential spam detected: User {instance.conversation.user.username} "
                    f"sent {recent_messages} messages in the last minute"
                )
            
            # Check for message length patterns
            if len(instance.content) > 500:
                logger.info(f"Long message detected from user {instance.conversation.user.username}")
            
            # Check for repeated content
            recent_identical = Message.objects.filter(
                conversation__user=instance.conversation.user,
                is_from_user=True,
                content=instance.content,
                created__gte=timezone.now() - timezone.timedelta(hours=1)
            ).count()
            
            if recent_identical > 3:
                logger.warning(
                    f"Repeated message pattern detected: User {instance.conversation.user.username} "
                    f"sent identical message {recent_identical} times"
                )
                
        except Exception as e:
            logger.error(f"Error in spam detection: {str(e)}")


@receiver(post_save, sender=Message)
def update_conversation_title(sender, instance, created, **kwargs):
    """Update conversation title based on first user message"""
    if created and instance.is_from_user and not instance.conversation.title:
        try:
            # Set title to first 50 characters of the message
            title = instance.content[:50]
            if len(instance.content) > 50:
                title += "..."
            
            instance.conversation.title = title
            instance.conversation.save(update_fields=['title'])
            
        except Exception as e:
            logger.error(f"Error updating conversation title: {str(e)}")


# Custom signal for FAQ view tracking
from django.dispatch import Signal

faq_viewed = Signal()

@receiver(faq_viewed)
def handle_faq_viewed(sender, faq, user, **kwargs):
    """Handle FAQ view events for analytics"""
    try:
        logger.info(f"FAQ {faq.id} viewed by user {user.username if user.is_authenticated else 'anonymous'}")
        
        # Update daily analytics
        today = timezone.now().date()
        analytics, created = ChatbotAnalytics.objects.get_or_create(
            date=today,
            defaults={'faq_responses': 0}
        )
        
        # This could be expanded to track FAQ views separately from responses
        
    except Exception as e:
        logger.error(f"Error handling FAQ view: {str(e)}")


# Cleanup signal for old conversations
from django.core.management.base import BaseCommand
from django.db.models.signals import post_migrate

@receiver(post_migrate)
def setup_periodic_cleanup(sender, **kwargs):
    """Set up periodic cleanup tasks after migration"""
    if sender.name == 'django_school_management.chatbot':
        logger.info("Chatbot app migrated, cleanup tasks ready")
        # This is where you might set up periodic tasks with Celery
        # For now, we'll just log that the system is ready