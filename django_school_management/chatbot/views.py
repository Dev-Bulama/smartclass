import json
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponseForbidden
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.core.paginator import Paginator
from django.contrib import messages
from django.urls import reverse
from django.utils import timezone
from django.db.models import Q, Count, Avg
from django.template.loader import render_to_string

from .models import (
    FAQ, FAQCategory, Conversation, Message, 
    ChatbotSettings, ChatbotAnalytics
)
from .forms import (
    ChatMessageForm, ConversationFeedbackForm, MessageRatingForm,
    FAQForm, FAQCategoryForm, ChatbotSettingsForm, FAQSearchForm
)
# from .services import ChatbotAIService, ConversationManager
from .services import get_ai_service, get_conversation_manager

ChatbotAIService = get_ai_service()
ConversationManager = get_conversation_manager()

# =========================== CHAT INTERFACE VIEWS ===========================

@login_required
def chat_interface(request):
    """Main chat interface page"""
    settings = ChatbotSettings.get_settings()
    ai_service = ChatbotAIService()
    
    # Check if user can access chatbot
    if not ai_service.validate_user_access(request.user):
        return HttpResponseForbidden("You don't have permission to access the chatbot.")
    
    # Get or create conversation
    conversation = ConversationManager.get_or_create_conversation(
        user=request.user,
        session_key=request.session.session_key
    )
    
    # Get suggested FAQs
    suggested_faqs = ai_service.suggest_faqs(request.user, limit=5)
    
    context = {
        'conversation': conversation,
        'settings': settings,
        'suggested_faqs': suggested_faqs,
        'form': ChatMessageForm(user=request.user)
    }
    
    return render(request, 'chatbot/chat_interface.html', context)


@login_required
@require_http_methods(["POST"])
def send_message(request):
    """Send a message in the chat"""
    ai_service = ChatbotAIService()
    
    # Validate access
    if not ai_service.validate_user_access(request.user):
        return JsonResponse({'error': 'Access denied'}, status=403)
    
    # Check rate limit
    if not ai_service.check_rate_limit(request.user):
        return JsonResponse({
            'error': 'Rate limit exceeded. Please wait before sending more messages.'
        }, status=429)
    
    form = ChatMessageForm(request.POST, user=request.user)
    if not form.is_valid():
        return JsonResponse({'error': 'Invalid message'}, status=400)
    
    message_content = form.cleaned_data['message']
    
    try:
        # Get or create conversation
        conversation = ConversationManager.get_or_create_conversation(
            user=request.user,
            session_key=request.session.session_key
        )
        
        # Add user message
        user_message = ConversationManager.add_message(
            conversation=conversation,
            content=message_content,
            is_from_user=True
        )
        
        # Process message and get AI response
        response_data = ai_service.process_user_message(
            user=request.user,
            message_content=message_content,
            conversation=conversation
        )
        
        # Add AI response message
        ai_message = ConversationManager.add_message(
            conversation=conversation,
            content=response_data['content'],
            is_from_user=False,
            response_source=response_data['source'],
            confidence_score=response_data['confidence'],
            matched_faq=response_data['matched_faq'],
            **response_data['metadata']
        )
        
        # Increment rate limit
        ai_service.increment_rate_limit(request.user)
        
        # Prepare response
        response = {
            'success': True,
            'user_message': {
                'id': user_message.id,
                'content': user_message.content,
                'timestamp': user_message.created.isoformat()
            },
            'ai_message': {
                'id': ai_message.id,
                'content': ai_message.content,
                'source': ai_message.response_source,
                'confidence': ai_message.confidence_score,
                'timestamp': ai_message.created.isoformat()
            }
        }
        
        return JsonResponse(response)
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def conversation_history(request, conversation_id=None):
    """View conversation history"""
    if conversation_id:
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            user=request.user
        )
        conversations = [conversation]
    else:
        conversations = Conversation.objects.filter(
            user=request.user
        ).order_by('-last_message_at')
        
        paginator = Paginator(conversations, 20)
        page_number = request.GET.get('page')
        conversations = paginator.get_page(page_number)
    
    context = {
        'conversations': conversations,
        'single_conversation': conversation_id is not None
    }
    
    return render(request, 'chatbot/conversation_history.html', context)


@login_required
@require_http_methods(["POST"])
def rate_message(request, message_id):
    """Rate an AI message"""
    message = get_object_or_404(
        Message,
        id=message_id,
        conversation__user=request.user,
        is_from_user=False
    )
    
    form = MessageRatingForm(request.POST, instance=message)
    if form.is_valid():
        form.save()
        return JsonResponse({'success': True})
    
    return JsonResponse({'error': 'Invalid rating'}, status=400)


@login_required
@require_http_methods(["POST"])
def end_conversation(request, conversation_id):
    """End a conversation"""
    conversation = get_object_or_404(
        Conversation,
        id=conversation_id,
        user=request.user
    )
    
    ConversationManager.end_conversation(conversation)
    
    return JsonResponse({'success': True})


@login_required
def conversation_feedback(request, conversation_id):
    """Submit feedback for a conversation"""
    conversation = get_object_or_404(
        Conversation,
        id=conversation_id,
        user=request.user
    )
    
    if request.method == 'POST':
        form = ConversationFeedbackForm(request.POST, instance=conversation)
        if form.is_valid():
            form.save()
            messages.success(request, 'Thank you for your feedback!')
            return redirect('chatbot:chat_interface')
    else:
        form = ConversationFeedbackForm(instance=conversation)
    
    context = {
        'form': form,
        'conversation': conversation
    }
    
    return render(request, 'chatbot/conversation_feedback.html', context)


# =========================== FAQ VIEWS ===========================

def faq_list(request):
    """Public FAQ list"""
    form = FAQSearchForm(request.GET)
    faqs = FAQ.objects.filter(is_active=True).select_related('category')
    
    if form.is_valid():
        query = form.cleaned_data.get('query')
        category = form.cleaned_data.get('category')
        
        if query:
            faqs = faqs.filter(
                Q(question__icontains=query) |
                Q(answer__icontains=query) |
                Q(keywords__icontains=query)
            )
        
        if category:
            faqs = faqs.filter(category=category)
    
    # Filter by user role if logged in
    if request.user.is_authenticated:
        filtered_faqs = []
        for faq in faqs:
            if faq.is_relevant_for_user(request.user):
                filtered_faqs.append(faq)
        faqs = filtered_faqs
    
    categories = FAQCategory.objects.filter(is_active=True).order_by('order')
    
    paginator = Paginator(faqs, 20)
    page_number = request.GET.get('page')
    faqs = paginator.get_page(page_number)
    
    context = {
        'faqs': faqs,
        'categories': categories,
        'form': form
    }
    
    return render(request, 'chatbot/faq_list.html', context)


def faq_detail(request, faq_id):
    """FAQ detail view"""
    faq = get_object_or_404(FAQ, id=faq_id, is_active=True)
    
    # Check if user can view this FAQ
    if request.user.is_authenticated and not faq.is_relevant_for_user(request.user):
        return HttpResponseForbidden("You don't have permission to view this FAQ.")
    
    # Increment view count
    faq.increment_view_count()
    
    # Get related FAQs
    related_faqs = FAQ.objects.filter(
        category=faq.category,
        is_active=True
    ).exclude(id=faq.id)[:5]
    
    context = {
        'faq': faq,
        'related_faqs': related_faqs
    }
    
    return render(request, 'chatbot/faq_detail.html', context)


# =========================== ADMIN VIEWS ===========================

@staff_member_required
def admin_dashboard(request):
    """Chatbot admin dashboard"""
    # Get statistics
    total_conversations = Conversation.objects.count()
    total_messages = Message.objects.count()
    total_faqs = FAQ.objects.filter(is_active=True).count()
    active_users_today = Conversation.objects.filter(
        last_message_at__date=timezone.now().date()
    ).values('user').distinct().count()
    
    # Get satisfaction ratings
    satisfaction_stats = Conversation.objects.exclude(
        satisfaction_rating__isnull=True
    ).aggregate(
        avg_rating=Avg('satisfaction_rating'),
        total_ratings=Count('satisfaction_rating')
    )
    
    # Popular FAQs
    popular_faqs = FAQ.objects.filter(
        is_active=True,
        view_count__gt=0
    ).order_by('-view_count')[:10]
    
    # Recent conversations
    recent_conversations = Conversation.objects.select_related('user').order_by(
        '-last_message_at'
    )[:10]
    
    # Response source distribution
    response_stats = Message.objects.filter(
        is_from_user=False
    ).values('response_source').annotate(
        count=Count('response_source')
    )
    
    context = {
        'total_conversations': total_conversations,
        'total_messages': total_messages,
        'total_faqs': total_faqs,
        'active_users_today': active_users_today,
        'satisfaction_stats': satisfaction_stats,
        'popular_faqs': popular_faqs,
        'recent_conversations': recent_conversations,
        'response_stats': response_stats,
    }
    
    return render(request, 'chatbot/admin/dashboard.html', context)


@staff_member_required
def admin_faq_manage(request):
    """Manage FAQs"""
    faqs = FAQ.objects.select_related('category', 'created_by').order_by(
        '-priority', '-created'
    )
    
    # Filter by search
    search = request.GET.get('search')
    if search:
        faqs = faqs.filter(
            Q(question__icontains=search) |
            Q(answer__icontains=search) |
            Q(keywords__icontains=search)
        )
    
    # Filter by category
    category_id = request.GET.get('category')
    if category_id:
        faqs = faqs.filter(category_id=category_id)
    
    categories = FAQCategory.objects.all()
    
    paginator = Paginator(faqs, 20)
    page_number = request.GET.get('page')
    faqs = paginator.get_page(page_number)
    
    context = {
        'faqs': faqs,
        'categories': categories,
        'search': search,
        'selected_category': category_id
    }
    
    return render(request, 'chatbot/admin/faq_manage.html', context)


@staff_member_required
def admin_faq_create(request):
    """Create new FAQ"""
    if request.method == 'POST':
        form = FAQForm(request.POST)
        if form.is_valid():
            faq = form.save(commit=False)
            faq.created_by = request.user
            faq.save()
            messages.success(request, 'FAQ created successfully!')
            return redirect('chatbot:admin_faq_manage')
    else:
        form = FAQForm()
    
    context = {'form': form}
    return render(request, 'chatbot/admin/faq_form.html', context)


@staff_member_required
def admin_faq_edit(request, faq_id):
    """Edit FAQ"""
    faq = get_object_or_404(FAQ, id=faq_id)
    
    if request.method == 'POST':
        form = FAQForm(request.POST, instance=faq)
        if form.is_valid():
            form.save()
            messages.success(request, 'FAQ updated successfully!')
            return redirect('chatbot:admin_faq_manage')
    else:
        form = FAQForm(instance=faq)
    
    context = {'form': form, 'faq': faq}
    return render(request, 'chatbot/admin/faq_form.html', context)


@staff_member_required
def admin_settings(request):
    """Chatbot settings"""
    settings = ChatbotSettings.get_settings()
    
    if request.method == 'POST':
        form = ChatbotSettingsForm(request.POST, instance=settings)
        if form.is_valid():
            form.save()
            # Clear cache when settings change
            ai_service = ChatbotAIService()
            ai_service.clear_cache()
            messages.success(request, 'Settings updated successfully!')
            return redirect('chatbot:admin_settings')
    else:
        form = ChatbotSettingsForm(instance=settings)
    
    context = {'form': form, 'settings': settings}
    return render(request, 'chatbot/admin/settings.html', context)


@staff_member_required
def admin_analytics(request):
    """Analytics dashboard"""
    # Get date range
    days = int(request.GET.get('days', 30))
    end_date = timezone.now().date()
    start_date = end_date - timezone.timedelta(days=days)
    
    # Get analytics data
    analytics_data = ChatbotAnalytics.objects.filter(
        date__range=[start_date, end_date]
    ).order_by('date')
    
    # Aggregate statistics
    total_stats = analytics_data.aggregate(
        total_conversations=Count('total_conversations'),
        total_messages=Count('total_messages'),
        total_users=Count('unique_users'),
        avg_satisfaction=Avg('avg_satisfaction_rating')
    )
    
    context = {
        'analytics_data': analytics_data,
        'total_stats': total_stats,
        'days': days,
        'start_date': start_date,
        'end_date': end_date
    }
    
    return render(request, 'chatbot/admin/analytics.html', context)


# =========================== API VIEWS ===========================

@login_required
@require_http_methods(["GET"])
def api_conversation_messages(request, conversation_id):
    """Get messages for a conversation (API endpoint)"""
    conversation = get_object_or_404(
        Conversation,
        id=conversation_id,
        user=request.user
    )
    
    messages = conversation.messages.order_by('created')
    
    messages_data = []
    for message in messages:
        messages_data.append({
            'id': message.id,
            'content': message.content,
            'is_from_user': message.is_from_user,
            'source': message.response_source,
            'confidence': message.confidence_score,
            'timestamp': message.created.isoformat(),
            'user_rating': message.user_rating
        })
    
    return JsonResponse({
        'conversation_id': str(conversation.id),
        'messages': messages_data
    })


@login_required
@require_http_methods(["GET"])
def api_faq_suggestions(request):
    """Get FAQ suggestions for user"""
    ai_service = ChatbotAIService()
    suggested_faqs = ai_service.suggest_faqs(request.user, limit=10)
    
    suggestions = []
    for faq in suggested_faqs:
        suggestions.append({
            'id': faq.id,
            'question': faq.question,
            'category': faq.category.name,
            'priority': faq.priority
        })
    
    return JsonResponse({'suggestions': suggestions})


@require_http_methods(["GET"])
def api_chatbot_status(request):
    """Get chatbot status and settings"""
    settings = ChatbotSettings.get_settings()
    
    status = {
        'enabled': settings.is_enabled,
        'widget_title': settings.widget_title,
        'welcome_message': settings.welcome_message,
        'widget_color': settings.widget_color,
        'widget_position': settings.widget_position,
        'enable_faq_suggestions': settings.enable_faq_suggestions,
        'enable_typing_indicator': settings.enable_typing_indicator,
        'auto_open_delay': settings.auto_open_delay
    }
    
    # Check user access if authenticated
    if request.user.is_authenticated:
        ai_service = ChatbotAIService()
        status['user_can_access'] = ai_service.validate_user_access(request.user)
    else:
        status['user_can_access'] = False
    
    return JsonResponse(status)