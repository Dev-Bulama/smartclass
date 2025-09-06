/**
 * Enhanced Landing Page JavaScript
 * Provides modern interactions, animations, and smart features
 */

document.addEventListener('DOMContentLoaded', function() {
    // Initialize all enhanced features
    initScrollAnimations();
    initScrollProgress();
    initCounterAnimations();
    initChatbotWidget();
    initSmoothScrolling();
    initParallaxEffects();
    initLazyLoading();
    initTypingAnimation();
});

/**
 * Scroll-triggered animations for elements
 */
function initScrollAnimations() {
    const observerOptions = {
        threshold: 0.1,
        rootMargin: '0px 0px -50px 0px'
    };

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
                
                // Trigger counter animation for stats
                if (entry.target.classList.contains('stat-number')) {
                    animateCounter(entry.target);
                }
            }
        });
    }, observerOptions);

    // Observe all fade-in elements
    document.querySelectorAll('.fade-in').forEach(el => {
        observer.observe(el);
    });

    // Observe feature cards for staggered animation
    document.querySelectorAll('.feature-card').forEach((card, index) => {
        card.style.animationDelay = `${index * 0.1}s`;
        observer.observe(card);
    });
}

/**
 * Scroll progress indicator
 */
function initScrollProgress() {
    const progressBar = document.createElement('div');
    progressBar.className = 'scroll-progress';
    document.body.prepend(progressBar);

    window.addEventListener('scroll', () => {
        const windowHeight = window.innerHeight;
        const documentHeight = document.documentElement.scrollHeight - windowHeight;
        const scrollTop = window.pageYOffset;
        const progress = (scrollTop / documentHeight) * 100;
        
        progressBar.style.transform = `scaleX(${progress / 100})`;
    });
}

/**
 * Animated counters for statistics
 */
function initCounterAnimations() {
    const counters = document.querySelectorAll('.stat-number');
    
    counters.forEach(counter => {
        counter.setAttribute('data-target', counter.textContent);
        counter.textContent = '0';
    });
}

function animateCounter(element) {
    const target = parseInt(element.getAttribute('data-target'));
    const duration = 2000; // 2 seconds
    const step = target / (duration / 16); // 60fps
    let current = 0;

    const timer = setInterval(() => {
        current += step;
        element.textContent = Math.floor(current).toLocaleString();
        
        if (current >= target) {
            element.textContent = target.toLocaleString();
            clearInterval(timer);
        }
    }, 16);
}

/**
 * Floating chatbot widget functionality
 */
function initChatbotWidget() {
    const chatbotFloat = document.createElement('div');
    chatbotFloat.className = 'chatbot-float';
    chatbotFloat.innerHTML = '<i class="fas fa-robot"></i>';
    chatbotFloat.title = 'Chat with our AI Assistant';
    
    document.body.appendChild(chatbotFloat);

    chatbotFloat.addEventListener('click', function() {
        // Open chatbot modal or redirect to chat page
        openChatbot();
    });
}

function openChatbot() {
    // Create chatbot modal
    const modal = document.createElement('div');
    modal.className = 'chatbot-modal';
    modal.style.cssText = `
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: rgba(0,0,0,0.5);
        z-index: 10000;
        display: flex;
        align-items: center;
        justify-content: center;
        opacity: 0;
        transition: all 0.3s ease;
    `;

    const chatWindow = document.createElement('div');
    chatWindow.className = 'chat-window';
    chatWindow.style.cssText = `
        background: white;
        width: 90%;
        max-width: 500px;
        height: 600px;
        border-radius: 12px;
        box-shadow: 0 20px 60px rgba(0,0,0,0.3);
        display: flex;
        flex-direction: column;
        transform: scale(0.8);
        transition: all 0.3s ease;
    `;

    chatWindow.innerHTML = `
        <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                    color: white; 
                    padding: 20px; 
                    border-radius: 12px 12px 0 0; 
                    display: flex; 
                    justify-content: space-between; 
                    align-items: center;">
            <h3 style="margin: 0;">AI Assistant</h3>
            <button class="close-chat" style="background: none; 
                                            border: none; 
                                            color: white; 
                                            font-size: 24px; 
                                            cursor: pointer;">×</button>
        </div>
        <div style="flex: 1; 
                    padding: 20px; 
                    overflow-y: auto;">
            <div class="chat-messages">
                <div class="bot-message" style="background: #f1f3f4; 
                                               padding: 12px; 
                                               border-radius: 12px; 
                                               margin-bottom: 10px;">
                    👋 Hello! I'm your AI assistant. How can I help you today?
                </div>
            </div>
        </div>
        <div style="padding: 20px; 
                    border-top: 1px solid #eee;">
            <div style="display: flex; 
                        gap: 10px;">
                <input type="text" 
                       placeholder="Type your message..." 
                       style="flex: 1; 
                              padding: 12px; 
                              border: 1px solid #ddd; 
                              border-radius: 6px;">
                <button style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                              color: white; 
                              border: none; 
                              padding: 12px 20px; 
                              border-radius: 6px; 
                              cursor: pointer;">Send</button>
            </div>
        </div>
    `;

    modal.appendChild(chatWindow);
    document.body.appendChild(modal);

    // Animate modal appearance
    setTimeout(() => {
        modal.style.opacity = '1';
        chatWindow.style.transform = 'scale(1)';
    }, 10);

    // Close modal functionality
    modal.querySelector('.close-chat').addEventListener('click', closeChatbot);
    modal.addEventListener('click', function(e) {
        if (e.target === modal) {
            closeChatbot();
        }
    });

    function closeChatbot() {
        modal.style.opacity = '0';
        chatWindow.style.transform = 'scale(0.8)';
        setTimeout(() => {
            document.body.removeChild(modal);
        }, 300);
    }
}

/**
 * Smooth scrolling for navigation links
 */
function initSmoothScrolling() {
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function(e) {
            e.preventDefault();
            const target = document.querySelector(this.getAttribute('href'));
            
            if (target) {
                target.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            }
        });
    });
}

/**
 * Parallax effects for hero section
 */
function initParallaxEffects() {
    window.addEventListener('scroll', () => {
        const scrolled = window.pageYOffset;
        const parallax = document.querySelector('.hero-area');
        
        if (parallax) {
            const speed = scrolled * 0.5;
            parallax.style.transform = `translateY(${speed}px)`;
        }
    });
}

/**
 * Lazy loading for images
 */
function initLazyLoading() {
    const images = document.querySelectorAll('img[data-src]');
    
    const imageObserver = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                img.src = img.dataset.src;
                img.classList.remove('lazy');
                imageObserver.unobserve(img);
            }
        });
    });

    images.forEach(img => imageObserver.observe(img));
}

/**
 * Typing animation for hero text
 */
function initTypingAnimation() {
    const typingElements = document.querySelectorAll('[data-typing]');
    
    typingElements.forEach(element => {
        const text = element.textContent;
        element.textContent = '';
        
        let i = 0;
        const timer = setInterval(() => {
            element.textContent += text.charAt(i);
            i++;
            
            if (i > text.length) {
                clearInterval(timer);
            }
        }, 50);
    });
}

/**
 * Enhanced navbar behavior
 */
window.addEventListener('scroll', function() {
    const navbar = document.querySelector('.navbar');
    if (navbar) {
        if (window.scrollY > 50) {
            navbar.classList.add('navbar-enhanced');
        } else {
            navbar.classList.remove('navbar-enhanced');
        }
    }
});

/**
 * Feature card hover effects
 */
document.addEventListener('mouseover', function(e) {
    if (e.target.closest('.feature-card')) {
        const card = e.target.closest('.feature-card');
        card.style.transform = 'translateY(-10px) scale(1.02)';
    }
});

document.addEventListener('mouseout', function(e) {
    if (e.target.closest('.feature-card')) {
        const card = e.target.closest('.feature-card');
        card.style.transform = 'translateY(0) scale(1)';
    }
});

/**
 * Mobile menu enhancements
 */
function initMobileMenu() {
    const navbarToggler = document.querySelector('.navbar-toggler');
    const navbarCollapse = document.querySelector('.navbar-collapse');
    
    if (navbarToggler) {
        navbarToggler.addEventListener('click', function() {
            navbarCollapse.classList.toggle('show');
        });
    }
}

// Initialize mobile menu
initMobileMenu();

/**
 * Form enhancements
 */
function initFormEnhancements() {
    const forms = document.querySelectorAll('form');
    
    forms.forEach(form => {
        const inputs = form.querySelectorAll('input, textarea');
        
        inputs.forEach(input => {
            input.addEventListener('focus', function() {
                this.parentElement.classList.add('focused');
            });
            
            input.addEventListener('blur', function() {
                if (!this.value) {
                    this.parentElement.classList.remove('focused');
                }
            });
        });
    });
}

// Initialize form enhancements
initFormEnhancements();

/**
 * Performance optimization
 */
function optimizePerformance() {
    // Preload critical images
    const criticalImages = [
        '/static/landing/img/hero-bg.jpg',
        '/static/landing/img/logo.png'
    ];
    
    criticalImages.forEach(src => {
        const link = document.createElement('link');
        link.rel = 'preload';
        link.as = 'image';
        link.href = src;
        document.head.appendChild(link);
    });
}

// Initialize performance optimizations
optimizePerformance();

/**
 * Error handling and fallbacks
 */
window.addEventListener('error', function(e) {
    console.log('Enhanced features error:', e.error);
    // Graceful degradation - ensure basic functionality works
});

// Service Worker registration for PWA features (optional)
if ('serviceWorker' in navigator) {
    window.addEventListener('load', function() {
        navigator.serviceWorker.register('/sw.js')
            .then(function(registration) {
                console.log('SW registered: ', registration);
            })
            .catch(function(registrationError) {
                console.log('SW registration failed: ', registrationError);
            });
    });
}