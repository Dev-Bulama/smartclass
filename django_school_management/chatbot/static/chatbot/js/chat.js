/**
 * ChatApp - Main chatbot interface JavaScript
 */
class ChatApp {
    constructor(options = {}) {
        this.conversationId = options.conversationId || null;
        this.sendMessageUrl = options.sendMessageUrl || '/chatbot/chat/send/';
        this.csrfToken = options.csrfToken || '';
        this.settings = options.settings || {};
        
        // State
        this.isTyping = false;
        this.messageQueue = [];
        this.retryCount = 0;
        this.maxRetries = 3;
        
        // Elements
        this.chatMessages = null;
        this.messageInput = null;
        this.sendButton = null;
        this.chatForm = null;
        this.typingIndicator = null;
        
        // Configuration
        this.enableSounds = true;
        this.enableAnimations = true;
        this.autoScroll = true;
        this.typingDelay = 1000;
        
        // Initialize
        this.bindElements();
        this.bindEvents();
        this.setupNotifications();
    }
    
    /**
     * Initialize the chat application
     */
    init() {
        console.log('ChatApp initialized');
        this.loadConversationHistory();
        this.setupKeyboardShortcuts();
        this.enableAutoResize();
        
        // Focus input after a short delay
        setTimeout(() => {
            if (this.messageInput) {
                this.messageInput.focus();
            }
        }, 500);
    }
    
    /**
     * Bind DOM elements
     */
    bindElements() {
        this.chatMessages = document.getElementById('chat-messages');
        this.messageInput = document.getElementById('message-input');
        this.sendButton = document.getElementById('send-btn');
        this.chatForm = document.getElementById('chat-form');
        this.typingIndicator = document.getElementById('typing-indicator');
    }
    
    /**
     * Bind event listeners
     */
    bindEvents() {
        if (this.chatForm) {
            this.chatForm.addEventListener('submit', (e) => {
                e.preventDefault();
                this.sendMessage();
            });
        }
        
        if (this.messageInput) {
            this.messageInput.addEventListener('keypress', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    this.sendMessage();
                }
            });
            
            this.messageInput.addEventListener('input', () => {
                this.handleInputChange();
            });
            
            this.messageInput.addEventListener('paste', (e) => {
                setTimeout(() => this.handleInputChange(), 0);
            });
        }
        
        // FAQ suggestions
        document.querySelectorAll('.faq-suggestion').forEach(suggestion => {
            suggestion.addEventListener('click', () => {
                const question = suggestion.dataset.question;
                if (question && this.messageInput) {
                    this.messageInput.value = question;
                    this.sendMessage();
                }
            });
        });
        
        // Quick actions
        document.querySelectorAll('.quick-action').forEach(button => {
            button.addEventListener('click', () => {
                const message = button.dataset.message;
                if (message && this.messageInput) {
                    this.messageInput.value = message;
                    this.sendMessage();
                }
            });
        });
        
        // Message rating
        document.addEventListener('click', (e) => {
            if (e.target.closest('.rating-btn')) {
                this.handleMessageRating(e.target.closest('.rating-btn'));
            }
        });
        
        // Copy functionality
        document.addEventListener('click', (e) => {
            if (e.target.closest('.copy-message')) {
                this.copyMessage(e.target.closest('.copy-message'));
            }
        });
    }
    
    /**
     * Send a message
     */
    async sendMessage() {
        const message = this.messageInput.value.trim();
        
        if (!message || this.isTyping) {
            return;
        }
        
        // Validate message length
        if (message.length > 1000) {
            this.showError('Message is too long. Please keep it under 1000 characters.');
            return;
        }
        
        // Add user message to UI
        this.addMessage(message, true);
        this.messageInput.value = '';
        this.updateSendButton(false);
        
        // Show typing indicator
        if (this.settings.enableTypingIndicator) {
            this.showTypingIndicator();
        }
        
        try {
            const response = await this.makeRequest(message);
            
            if (response.success) {
                this.addMessage(response.ai_message.content, false, {
                    source: response.ai_message.source,
                    confidence: response.ai_message.confidence,
                    messageId: response.ai_message.id
                });
                
                this.retryCount = 0;
                this.playSound('message');
            } else {
                throw new Error(response.error || 'Unknown error occurred');
            }
        } catch (error) {
            console.error('Chat error:', error);
            this.handleSendError(error, message);
        } finally {
            this.hideTypingIndicator();
            this.updateSendButton(true);
        }
    }
    
    /**
     * Make API request to send message
     */
    async makeRequest(message) {
        const formData = new FormData();
        formData.append('message', message);
        
        const response = await fetch(this.sendMessageUrl, {
            method: 'POST',
            headers: {
                'X-CSRFToken': this.csrfToken,
            },
            body: formData
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        return await response.json();
    }
    
    /**
     * Add message to chat interface
     */
    addMessage(content, isUser, metadata = {}) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${isUser ? 'user-message' : 'ai-message'}`;
        
        if (this.enableAnimations) {
            messageDiv.classList.add('fade-in');
        }
        
        const avatarIcon = isUser ? 'user' : 'robot';
        const timestamp = new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
        
        let metaHtml = `<span class="message-time">${timestamp}</span>`;
        
        if (!isUser && metadata.source) {
            const sourceIcon = this.getSourceIcon(metadata.source);
            metaHtml += `<span class="message-source" title="${metadata.source}">
                <i class="${sourceIcon}"></i>
            </span>`;
            
            if (metadata.messageId) {
                metaHtml += `
                    <div class="message-rating" data-message-id="${metadata.messageId}">
                        <button class="btn btn-sm rating-btn" data-rating="3" title="Helpful">
                            <i class="fas fa-thumbs-up"></i>
                        </button>
                        <button class="btn btn-sm rating-btn" data-rating="1" title="Unhelpful">
                            <i class="fas fa-thumbs-down"></i>
                        </button>
                    </div>
                `;
            }
        }
        
        messageDiv.innerHTML = `
            <div class="message-avatar">
                <i class="fas fa-${avatarIcon}"></i>
            </div>
            <div class="message-content">
                <div class="message-text">${this.formatMessage(content)}</div>
                <div class="message-meta">
                    ${metaHtml}
                </div>
            </div>
        `;
        
        if (this.chatMessages) {
            this.chatMessages.appendChild(messageDiv);
            
            if (this.autoScroll) {
                this.scrollToBottom();
            }
        }
        
        return messageDiv;
    }
    
    /**
     * Format message content
     */
    formatMessage(content) {
        // Basic HTML escaping for security
        const escaped = content
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
        
        // Convert line breaks to <br>
        return escaped.replace(/\n/g, '<br>');
    }
    
    /**
     * Get icon for message source
     */
    getSourceIcon(source) {
        const icons = {
            'faq': 'fas fa-book',
            'openai': 'fas fa-brain',
            'fallback': 'fas fa-question'
        };
        return icons[source] || 'fas fa-robot';
    }
    
    /**
     * Show typing indicator
     */
    showTypingIndicator() {
        if (this.typingIndicator) {
            this.typingIndicator.style.display = 'flex';
            this.scrollToBottom();
        }
        this.isTyping = true;
    }
    
    /**
     * Hide typing indicator
     */
    hideTypingIndicator() {
        if (this.typingIndicator) {
            this.typingIndicator.style.display = 'none';
        }
        this.isTyping = false;
    }
    
    /**
     * Scroll chat to bottom
     */
    scrollToBottom() {
        if (this.chatMessages) {
            this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        }
    }
    
    /**
     * Handle input changes
     */
    handleInputChange() {
        const hasText = this.messageInput.value.trim().length > 0;
        this.updateSendButton(hasText);
        
        // Auto-resize textarea
        this.autoResizeInput();
    }
    
    /**
     * Update send button state
     */
    updateSendButton(enabled) {
        if (this.sendButton) {
            this.sendButton.disabled = !enabled;
            this.sendButton.classList.toggle('btn-primary', enabled);
            this.sendButton.classList.toggle('btn-secondary', !enabled);
        }
    }
    
    /**
     * Auto-resize input field
     */
    autoResizeInput() {
        if (this.messageInput) {
            this.messageInput.style.height = 'auto';
            this.messageInput.style.height = Math.min(this.messageInput.scrollHeight, 100) + 'px';
        }
    }
    
    /**
     * Handle send error
     */
    handleSendError(error, originalMessage) {
        let errorMessage = 'Sorry, I encountered an error. Please try again.';
        
        if (error.message.includes('429')) {
            errorMessage = 'You\'re sending messages too quickly. Please wait a moment and try again.';
        } else if (error.message.includes('403')) {
            errorMessage = 'You don\'t have permission to use the chatbot.';
        } else if (error.message.includes('network') || error.message.includes('fetch')) {
            errorMessage = 'Network error. Please check your connection and try again.';
        }
        
        this.addMessage(errorMessage, false, { source: 'error' });
        
        // Retry logic
        if (this.retryCount < this.maxRetries && !error.message.includes('403')) {
            this.retryCount++;
            this.showRetryOption(originalMessage);
        }
    }
    
    /**
     * Show retry option
     */
    showRetryOption(originalMessage) {
        const retryDiv = document.createElement('div');
        retryDiv.className = 'chat-retry';
        retryDiv.innerHTML = `
            <button class="btn btn-sm btn-outline-primary retry-btn" data-message="${originalMessage}">
                <i class="fas fa-redo"></i> Retry
            </button>
        `;
        
        retryDiv.querySelector('.retry-btn').addEventListener('click', () => {
            this.messageInput.value = originalMessage;
            this.sendMessage();
            retryDiv.remove();
        });
        
        if (this.chatMessages) {
            this.chatMessages.appendChild(retryDiv);
            this.scrollToBottom();
        }
    }
    
    /**
     * Handle message rating
     */
    async handleMessageRating(button) {
        const rating = button.dataset.rating;
        const messageId = button.closest('.message-rating').dataset.messageId;
        
        try {
            const response = await fetch(`/chatbot/chat/rate/${messageId}/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'X-CSRFToken': this.csrfToken,
                },
                body: `user_rating=${rating}`
            });
            
            if (response.ok) {
                // Update UI
                button.closest('.message-rating').querySelectorAll('.rating-btn').forEach(btn => {
                    btn.classList.remove('active');
                });
                button.classList.add('active');
                
                this.showToast('Thank you for your feedback!', 'success');
            }
        } catch (error) {
            console.error('Rating error:', error);
            this.showToast('Failed to save rating. Please try again.', 'error');
        }
    }
    
    /**
     * Copy message content
     */
    copyMessage(button) {
        const messageText = button.closest('.message').querySelector('.message-text').textContent;
        
        navigator.clipboard.writeText(messageText).then(() => {
            this.showToast('Message copied to clipboard!', 'success');
        }).catch(() => {
            this.showToast('Failed to copy message.', 'error');
        });
    }
    
    /**
     * Setup keyboard shortcuts
     */
    setupKeyboardShortcuts() {
        document.addEventListener('keydown', (e) => {
            // Ctrl/Cmd + Enter to send message
            if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                e.preventDefault();
                this.sendMessage();
            }
            
            // Escape to clear input
            if (e.key === 'Escape' && this.messageInput) {
                this.messageInput.value = '';
                this.messageInput.blur();
            }
        });
    }
    
    /**
     * Enable auto-resize for input
     */
    enableAutoResize() {
        if (this.messageInput) {
            this.messageInput.addEventListener('input', () => {
                this.autoResizeInput();
            });
        }
    }
    
    /**
     * Setup notifications
     */
    setupNotifications() {
        // Request notification permission if supported
        if ('Notification' in window && Notification.permission === 'default') {
            Notification.requestPermission();
        }
    }
    
    /**
     * Show notification
     */
    showNotification(title, body) {
        if ('Notification' in window && Notification.permission === 'granted') {
            new Notification(title, {
                body: body,
                icon: '/static/chatbot/images/robot-icon.png'
            });
        }
    }
    
    /**
     * Show toast message
     */
    showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `alert alert-${type} alert-dismissible fade show chat-toast`;
        toast.style.cssText = 'position: fixed; top: 20px; right: 20px; z-index: 9999; min-width: 300px;';
        toast.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        document.body.appendChild(toast);
        
        setTimeout(() => {
            toast.remove();
        }, 3000);
    }
    
    /**
     * Show error message
     */
    showError(message) {
        this.showToast(message, 'danger');
    }
    
    /**
     * Play sound
     */
    playSound(type) {
        if (!this.enableSounds) return;
        
        // Simple beep sound for notifications
        if (window.AudioContext || window.webkitAudioContext) {
            const audioContext = new (window.AudioContext || window.webkitAudioContext)();
            const oscillator = audioContext.createOscillator();
            const gainNode = audioContext.createGain();
            
            oscillator.connect(gainNode);
            gainNode.connect(audioContext.destination);
            
            oscillator.frequency.value = 800;
            oscillator.type = 'sine';
            
            gainNode.gain.setValueAtTime(0.3, audioContext.currentTime);
            gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.1);
            
            oscillator.start(audioContext.currentTime);
            oscillator.stop(audioContext.currentTime + 0.1);
        }
    }
    
    /**
     * Load conversation history
     */
    loadConversationHistory() {
        // This method can be extended to load message history via AJAX
        // For now, messages are loaded server-side in the template
        console.log('Conversation history loaded');
    }
    
    /**
     * Clear chat
     */
    clearChat() {
        if (this.chatMessages) {
            const messages = this.chatMessages.querySelectorAll('.message:not(.ai-message:first-child)');
            messages.forEach(message => message.remove());
        }
        
        if (this.messageInput) {
            this.messageInput.value = '';
            this.messageInput.focus();
        }
    }
    
    /**
     * End conversation
     */
    async endConversation() {
        if (!this.conversationId) return;
        
        try {
            const response = await fetch(`/chatbot/chat/end/${this.conversationId}/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': this.csrfToken,
                }
            });
            
            if (response.ok) {
                this.showToast('Conversation ended successfully.', 'success');
                setTimeout(() => {
                    window.location.reload();
                }, 1500);
            }
        } catch (error) {
            console.error('Error ending conversation:', error);
            this.showToast('Failed to end conversation.', 'error');
        }
    }
}

// Global functions for template use
function clearChat() {
    if (window.chatApp) {
        window.chatApp.clearChat();
    }
}

function endConversation() {
    if (window.chatApp && confirm('Are you sure you want to end this conversation?')) {
        window.chatApp.endConversation();
    }
}

// Auto-initialize if elements are present
document.addEventListener('DOMContentLoaded', function() {
    if (document.getElementById('chat-messages')) {
        // Chat app will be initialized from the template with specific configuration
        console.log('Chat interface detected, waiting for initialization...');
    }
});