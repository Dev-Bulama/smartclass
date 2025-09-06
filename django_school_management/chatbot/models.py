from django.db import models
from django.conf import settings
from django.utils import timezone
from model_utils.models import TimeStampedModel
from ckeditor_uploader.fields import RichTextUploadingField
import uuid


class FAQCategory(TimeStampedModel):
    """Categories for organizing FAQ entries"""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, blank=True, help_text="Font Awesome icon class (e.g., fas fa-book)")
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0, help_text="Display order (lower numbers first)")

    class Meta:
        ordering = ['order', 'name']
        verbose_name = 'FAQ Category'
        verbose_name_plural = 'FAQ Categories'

    def __str__(self):
        return self.name


class FAQ(TimeStampedModel):
    """Frequently Asked Questions with AI-powered matching"""
    category = models.ForeignKey(FAQCategory, on_delete=models.CASCADE, related_name='faqs')
    question = models.TextField(help_text="The question users might ask")
    answer = RichTextUploadingField(help_text="Detailed answer to the question")
    keywords = models.TextField(
        blank=True, 
        help_text="Comma-separated keywords for better matching (optional)"
    )
    
    # User targeting
    target_roles = models.CharField(
        max_length=200,
        blank=True,
        help_text="Comma-separated roles (student,teacher,admin) - empty means all users"
    )
    
    # Analytics
    view_count = models.PositiveIntegerField(default=0)
    last_accessed = models.DateTimeField(blank=True, null=True)
    
    # Status
    is_active = models.BooleanField(default=True)
    priority = models.PositiveIntegerField(default=0, help_text="Higher priority FAQs shown first")
    
    # Meta
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_faqs'
    )

    class Meta:
        ordering = ['-priority', '-created']
        verbose_name = 'FAQ'
        verbose_name_plural = 'FAQs'

    def __str__(self):
        return f"{self.question[:80]}..."

    def increment_view_count(self):
        """Increment view count and update last accessed time"""
        self.view_count += 1
        self.last_accessed = timezone.now()
        self.save(update_fields=['view_count', 'last_accessed'])

    def get_keywords_list(self):
        """Return keywords as a list"""
        if self.keywords:
            return [k.strip() for k in self.keywords.split(',') if k.strip()]
        return []

    def get_target_roles_list(self):
        """Return target roles as a list"""
        if self.target_roles:
            return [r.strip() for r in self.target_roles.split(',') if r.strip()]
        return []

    def is_relevant_for_user(self, user):
        """Check if this FAQ is relevant for the given user"""
        if not self.target_roles:
            return True  # Available for all users
        
        user_roles = []
        if hasattr(user, 'requested_role'):
            user_roles.append(user.requested_role)
        if user.is_staff:
            user_roles.append('admin')
        
        target_roles = self.get_target_roles_list()
        return any(role in target_roles for role in user_roles)


class Conversation(TimeStampedModel):
    """Chat conversation between user and AI chatbot"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='conversations'
    )
    title = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    last_message_at = models.DateTimeField(auto_now=True)
    
    # Session tracking
    session_key = models.CharField(max_length=40, blank=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.TextField(blank=True)
    
    # Analytics
    message_count = models.PositiveIntegerField(default=0)
    satisfaction_rating = models.PositiveSmallIntegerField(
        choices=[(1, 'Very Poor'), (2, 'Poor'), (3, 'Average'), (4, 'Good'), (5, 'Excellent')],
        null=True,
        blank=True
    )
    feedback = models.TextField(blank=True)

    class Meta:
        ordering = ['-last_message_at']
        verbose_name = 'Conversation'
        verbose_name_plural = 'Conversations'

    def __str__(self):
        title = self.title or f"Conversation with {self.user.get_full_name() or self.user.username}"
        return f"{title} ({self.message_count} messages)"

    def generate_title(self):
        """Auto-generate conversation title from first user message"""
        first_message = self.messages.filter(is_from_user=True).first()
        if first_message and not self.title:
            self.title = first_message.content[:50] + "..." if len(first_message.content) > 50 else first_message.content
            self.save(update_fields=['title'])

    def increment_message_count(self):
        """Increment message count"""
        self.message_count += 1
        self.save(update_fields=['message_count', 'last_message_at'])


class Message(TimeStampedModel):
    """Individual messages within a conversation"""
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    content = models.TextField()
    is_from_user = models.BooleanField(default=True)
    
    # AI Response metadata
    response_source = models.CharField(
        max_length=20,
        choices=[
            ('faq', 'FAQ Match'),
            ('openai', 'OpenAI GPT'),
            ('fallback', 'Fallback Response'),
            ('system', 'System Message')
        ],
        default='faq'
    )
    confidence_score = models.FloatField(
        default=0.0,
        help_text="Confidence score for FAQ matching (0.0 to 1.0)"
    )
    
    # FAQ relationship
    matched_faq = models.ForeignKey(
        FAQ,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='messages'
    )
    
    # OpenAI metadata
    openai_model = models.CharField(max_length=50, blank=True)
    openai_tokens_used = models.PositiveIntegerField(default=0)
    response_time_ms = models.PositiveIntegerField(default=0)
    
    # Status
    is_processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    
    # User feedback
    user_rating = models.PositiveSmallIntegerField(
        choices=[(1, 'Unhelpful'), (2, 'Somewhat Helpful'), (3, 'Helpful'), (4, 'Very Helpful')],
        null=True,
        blank=True
    )

    class Meta:
        ordering = ['created']
        verbose_name = 'Message'
        verbose_name_plural = 'Messages'

    def __str__(self):
        sender = "User" if self.is_from_user else "AI"
        content_preview = self.content[:50] + "..." if len(self.content) > 50 else self.content
        return f"{sender}: {content_preview}"

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        
        if is_new:
            # Update conversation message count and generate title if needed
            self.conversation.increment_message_count()
            if self.is_from_user and self.conversation.message_count == 1:
                self.conversation.generate_title()


class ChatbotSettings(TimeStampedModel):
    """Global chatbot configuration settings"""
    # Appearance
    widget_title = models.CharField(max_length=100, default="SmartClass Assistant")
    welcome_message = models.TextField(
        default="Hello! I'm your SmartClass AI assistant. How can I help you today?"
    )
    widget_color = models.CharField(max_length=7, default="#007bff", help_text="Hex color code")
    widget_position = models.CharField(
        max_length=20,
        choices=[('bottom-right', 'Bottom Right'), ('bottom-left', 'Bottom Left')],
        default='bottom-right'
    )
    
    # Behavior
    is_enabled = models.BooleanField(default=True)
    enable_faq_suggestions = models.BooleanField(default=True)
    enable_typing_indicator = models.BooleanField(default=True)
    auto_open_delay = models.PositiveIntegerField(
        default=0, 
        help_text="Auto-open widget after X seconds (0 = disabled)"
    )
    
    # AI Configuration
    enable_openai_fallback = models.BooleanField(default=True)
    faq_similarity_threshold = models.FloatField(
        default=0.8,
        help_text="Minimum similarity score for FAQ matching (0.0 to 1.0)"
    )
    max_conversation_length = models.PositiveIntegerField(
        default=50,
        help_text="Maximum messages per conversation"
    )
    
    # Restrictions
    allowed_roles = models.CharField(
        max_length=200,
        default="student,teacher,admin",
        help_text="Comma-separated roles that can use chatbot"
    )
    rate_limit_messages = models.PositiveIntegerField(
        default=30,
        help_text="Maximum messages per user per hour"
    )
    
    # Maintenance
    is_singleton = models.BooleanField(default=True, editable=False)

    class Meta:
        verbose_name = 'Chatbot Settings'
        verbose_name_plural = 'Chatbot Settings'

    def save(self, *args, **kwargs):
        # Ensure only one settings instance exists
        if not self.pk and ChatbotSettings.objects.exists():
            raise ValueError("Only one ChatbotSettings instance is allowed")
        super().save(*args, **kwargs)

    @classmethod
    def get_settings(cls):
        """Get or create the singleton settings instance"""
        settings, created = cls.objects.get_or_create(
            is_singleton=True,
            defaults={
                'widget_title': 'SmartClass Assistant',
                'welcome_message': "Hello! I'm your SmartClass AI assistant. How can I help you today?",
            }
        )
        return settings

    def __str__(self):
        return f"Chatbot Settings ({'Enabled' if self.is_enabled else 'Disabled'})"

    def get_allowed_roles_list(self):
        """Return allowed roles as a list"""
        if self.allowed_roles:
            return [r.strip() for r in self.allowed_roles.split(',') if r.strip()]
        return []

    def can_user_access(self, user):
        """Check if user can access the chatbot"""
        if not self.is_enabled:
            return False
        
        allowed_roles = self.get_allowed_roles_list()
        if not allowed_roles:
            return True  # No restrictions
        
        user_roles = []
        if hasattr(user, 'requested_role'):
            user_roles.append(user.requested_role)
        if user.is_staff:
            user_roles.append('admin')
        
        return any(role in allowed_roles for role in user_roles)


class ChatbotAnalytics(TimeStampedModel):
    """Analytics and usage statistics for the chatbot"""
    date = models.DateField(unique=True)
    
    # Usage metrics
    total_conversations = models.PositiveIntegerField(default=0)
    total_messages = models.PositiveIntegerField(default=0)
    unique_users = models.PositiveIntegerField(default=0)
    
    # Response sources
    faq_responses = models.PositiveIntegerField(default=0)
    openai_responses = models.PositiveIntegerField(default=0)
    fallback_responses = models.PositiveIntegerField(default=0)
    
    # Performance
    avg_response_time_ms = models.PositiveIntegerField(default=0)
    openai_tokens_used = models.PositiveIntegerField(default=0)
    openai_cost_usd = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    
    # User satisfaction
    avg_satisfaction_rating = models.FloatField(default=0.0)
    total_ratings = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-date']
        verbose_name = 'Chatbot Analytics'
        verbose_name_plural = 'Chatbot Analytics'

    def __str__(self):
        return f"Analytics for {self.date}"

    @classmethod
    def get_or_create_today(cls):
        """Get or create analytics entry for today"""
        today = timezone.now().date()
        analytics, created = cls.objects.get_or_create(date=today)
        return analytics