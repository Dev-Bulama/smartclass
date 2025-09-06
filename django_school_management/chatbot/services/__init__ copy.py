# django_school_management/chatbot/services/__init__.py

"""
Chatbot Services Module

This module provides AI services for the chatbot functionality.
All imports are lazy to avoid Django app loading issues.
"""

# Lazy import functions to avoid Django app loading issues
def get_ai_service():
    """Get the ChatbotAIService class (lazy import)"""
    from .ai_service import ChatbotAIService
    return ChatbotAIService

def get_conversation_manager():
    """Get the ConversationManager class (lazy import)"""
    from .ai_service import ConversationManager
    return ConversationManager

# Do not import at module level to avoid "Apps aren't loaded yet" error
# Use the getter functions above instead