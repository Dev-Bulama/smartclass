from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils import timezone
from django.db.models import Count, Avg
from django.http import HttpResponse
import csv
from .models import (
    FAQCategory, FAQ, Conversation, Message, 
    ChatbotSettings, ChatbotAnalytics
)


@admin.register(FAQCategory)
class FAQCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'faq_count', 'is_active', 'order', 'created']
    list_filter = ['is_active', 'created']
    search_fields = ['name', 'description']
    list_editable = ['is_active', 'order']
    ordering = ['order', 'name']
    
    def faq_count(self, obj):
        return obj.faqs.count()
    faq_count.short_description = 'FAQ Count'

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('faqs')


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ['created', 'response_source', 'confidence_score', 'matched_faq']
    fields = ['content', 'is_from_user', 'response_source', 'confidence_score', 'matched_faq', 'created']
    
    def has_add_permission(self, request, obj=None):
        return False


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = [
        'question_preview', 'category', 'target_roles', 'view_count', 
        'priority', 'is_active', 'created_by', 'created'
    ]
    list_filter = [
        'category', 'is_active', 'priority', 'created', 'target_roles'
    ]
    search_fields = ['question', 'answer', 'keywords']
    list_editable = ['is_active', 'priority']
    readonly_fields = ['view_count', 'last_accessed', 'created', 'modified']
    filter_horizontal = []
    ordering = ['-priority', '-created']
    
    fieldsets = (
        ('Content', {
            'fields': ('category', 'question', 'answer', 'keywords')
        }),
        ('Targeting', {
            'fields': ('target_roles', 'priority', 'is_active')
        }),
        ('Analytics', {
            'fields': ('view_count', 'last_accessed'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('created_by', 'created', 'modified'),
            'classes': ('collapse',)
        })
    )
    
    def question_preview(self, obj):
        return obj.question[:80] + "..." if len(obj.question) > 80 else obj.question
    question_preview.short_description = 'Question'
    
    def save_model(self, request, obj, form, change):
        if not change:  # New object
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('category', 'created_by')


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = [
        'title_preview', 'user', 'message_count', 'satisfaction_rating',
        'is_active', 'last_message_at'
    ]
    list_filter = [
        'is_active', 'satisfaction_rating', 'last_message_at', 'created'
    ]
    search_fields = ['title', 'user__username', 'user__email']
    readonly_fields = [
        'id', 'message_count', 'last_message_at', 'session_key', 'created', 'modified'
    ]
    inlines = [MessageInline]
    ordering = ['-last_message_at']
    
    fieldsets = (
        ('Conversation Details', {
            'fields': ('id', 'user', 'title', 'is_active', 'message_count')
        }),
        ('Feedback', {
            'fields': ('satisfaction_rating', 'feedback')
        }),
        ('Technical Details', {
            'fields': ('session_key', 'ip_address', 'user_agent'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created', 'modified', 'last_message_at'),
            'classes': ('collapse',)
        })
    )
    
    def title_preview(self, obj):
        if obj.title:
            return obj.title[:50] + "..." if len(obj.title) > 50 else obj.title
        return f"Conversation with {obj.user.get_full_name() or obj.user.username}"
    title_preview.short_description = 'Title'
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user')

    actions = ['export_conversations_csv', 'mark_inactive']

    def export_conversations_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="conversations.csv"'
        
        writer = csv.writer(response)
        writer.writerow([
            'ID', 'User', 'Title', 'Message Count', 'Satisfaction Rating', 
            'Created', 'Last Message'
        ])
        
        for conversation in queryset:
            writer.writerow([
                str(conversation.id),
                conversation.user.get_full_name() or conversation.user.username,
                conversation.title or 'Untitled',
                conversation.message_count,
                conversation.satisfaction_rating or 'No rating',
                conversation.created.strftime('%Y-%m-%d %H:%M'),
                conversation.last_message_at.strftime('%Y-%m-%d %H:%M'),
            ])
        
        return response
    export_conversations_csv.short_description = "Export selected conversations to CSV"

    def mark_inactive(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} conversations marked as inactive.')
    mark_inactive.short_description = "Mark selected conversations as inactive"


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = [
        'content_preview', 'conversation_link', 'is_from_user', 
        'response_source', 'confidence_score', 'user_rating', 'created'
    ]
    list_filter = [
        'is_from_user', 'response_source', 'user_rating', 'is_processed', 'created'
    ]
    search_fields = ['content', 'conversation__title', 'conversation__user__username']
    readonly_fields = [
        'conversation', 'response_time_ms', 'openai_tokens_used', 'created', 'modified'
    ]
    ordering = ['-created']
    
    fieldsets = (
        ('Message Content', {
            'fields': ('conversation', 'content', 'is_from_user')
        }),
        ('AI Response Details', {
            'fields': (
                'response_source', 'confidence_score', 'matched_faq',
                'openai_model', 'openai_tokens_used', 'response_time_ms'
            ),
            'classes': ('collapse',)
        }),
        ('Processing Status', {
            'fields': ('is_processed', 'processing_error'),
            'classes': ('collapse',)
        }),
        ('User Feedback', {
            'fields': ('user_rating',)
        }),
        ('Timestamps', {
            'fields': ('created', 'modified'),
            'classes': ('collapse',)
        })
    )
    
    def content_preview(self, obj):
        return obj.content[:100] + "..." if len(obj.content) > 100 else obj.content
    content_preview.short_description = 'Content'
    
    def conversation_link(self, obj):
        url = reverse('admin:chatbot_conversation_change', args=[obj.conversation.id])
        return format_html('<a href="{}">{}</a>', url, obj.conversation.title or 'View Conversation')
    conversation_link.short_description = 'Conversation'
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'conversation', 'conversation__user', 'matched_faq'
        )


@admin.register(ChatbotSettings)
class ChatbotSettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        ('Appearance', {
            'fields': (
                'widget_title', 'welcome_message', 'widget_color', 
                'widget_position', 'auto_open_delay'
            )
        }),
        ('Behavior', {
            'fields': (
                'is_enabled', 'enable_faq_suggestions', 
                'enable_typing_indicator', 'max_conversation_length'
            )
        }),
        ('AI Configuration', {
            'fields': (
                'enable_openai_fallback', 'faq_similarity_threshold'
            )
        }),
        ('Access Control', {
            'fields': ('allowed_roles', 'rate_limit_messages')
        })
    )
    
    def has_add_permission(self, request):
        # Only allow one settings instance
        return not ChatbotSettings.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ChatbotAnalytics)
class ChatbotAnalyticsAdmin(admin.ModelAdmin):
    list_display = [
        'date', 'total_conversations', 'total_messages', 'unique_users',
        'faq_responses', 'openai_responses', 'avg_satisfaction_rating'
    ]
    list_filter = ['date']
    readonly_fields = [
        'date', 'total_conversations', 'total_messages', 'unique_users',
        'faq_responses', 'openai_responses', 'fallback_responses',
        'avg_response_time_ms', 'openai_tokens_used', 'openai_cost_usd',
        'avg_satisfaction_rating', 'total_ratings'
    ]
    ordering = ['-date']
    
    def has_add_permission(self, request):
        return False
    
    def has_delete_permission(self, request, obj=None):
        return False
    
    def has_change_permission(self, request, obj=None):
        return False


# Custom admin site configuration
class ChatbotAdminConfig:
    """Configuration for chatbot admin interface"""
    
    @staticmethod
    def customize_admin_site():
        """Customize the admin site for better chatbot management"""
        admin.site.site_header = "SmartClass Chatbot Administration"
        admin.site.site_title = "Chatbot Admin"
        admin.site.index_title = "AI Chatbot Management"


# Additional admin views for analytics and reporting
class ChatbotStatsAdmin:
    """Additional statistics and reporting views"""
    
    @staticmethod
    def get_dashboard_stats():
        """Get key statistics for admin dashboard"""
        today = timezone.now().date()
        
        # Get today's analytics
        today_analytics = ChatbotAnalytics.objects.filter(date=today).first()
        
        # Get overall statistics
        total_conversations = Conversation.objects.count()
        total_messages = Message.objects.count()
        total_faqs = FAQ.objects.filter(is_active=True).count()
        
        # Get satisfaction ratings
        satisfaction_stats = Conversation.objects.exclude(
            satisfaction_rating__isnull=True
        ).aggregate(
            avg_rating=Avg('satisfaction_rating'),
            total_ratings=Count('satisfaction_rating')
        )
        
        # Popular FAQs
        popular_faqs = FAQ.objects.filter(
            is_active=True, view_count__gt=0
        ).order_by('-view_count')[:5]
        
        return {
            'today_analytics': today_analytics,
            'total_conversations': total_conversations,
            'total_messages': total_messages,
            'total_faqs': total_faqs,
            'satisfaction_stats': satisfaction_stats,
            'popular_faqs': popular_faqs,
        }


# Initialize admin customization
try:
    ChatbotAdminConfig.customize_admin_site()
except:
    pass  # Ignore errors during initial migrations