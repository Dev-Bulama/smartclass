from django import forms
from django.core.exceptions import ValidationError
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout, Field, Fieldset, Div, Submit, HTML
from crispy_forms.bootstrap import PrependedText, AppendedText
from .models import FAQ, FAQCategory, Conversation, Message, ChatbotSettings


class ChatMessageForm(forms.Form):
    """Form for sending messages in the chat interface"""
    message = forms.CharField(
        max_length=1000,
        widget=forms.TextInput(attrs={
            'placeholder': 'Type your message here...',
            'class': 'form-control chat-input',
            'autocomplete': 'off',
            'data-max-length': '1000'
        }),
        label='',
        strip=True
    )
    
    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.form_class = 'chat-message-form'
        self.helper.layout = Layout(
            Div(
                Field('message', css_class='chat-input'),
                css_class='input-group'
            )
        )

    def clean_message(self):
        message = self.cleaned_data.get('message')
        if not message or not message.strip():
            raise ValidationError("Message cannot be empty.")
        
        # Check for inappropriate content (basic filtering)
        banned_words = ['spam', 'abuse']  # Add more as needed
        if any(word in message.lower() for word in banned_words):
            raise ValidationError("Message contains inappropriate content.")
        
        return message.strip()


class ConversationFeedbackForm(forms.ModelForm):
    """Form for user feedback on conversations"""
    
    class Meta:
        model = Conversation
        fields = ['satisfaction_rating', 'feedback']
        widgets = {
            'satisfaction_rating': forms.RadioSelect(choices=[
                (1, '😞 Very Poor'),
                (2, '😐 Poor'), 
                (3, '😊 Average'),
                (4, '😃 Good'),
                (5, '🤩 Excellent')
            ]),
            'feedback': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Tell us how we can improve...'
            })
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.layout = Layout(
            Fieldset(
                'Rate Your Experience',
                Field('satisfaction_rating', css_class='rating-field'),
                Field('feedback', css_class='feedback-field'),
            ),
            Submit('submit', 'Submit Feedback', css_class='btn btn-primary')
        )


class MessageRatingForm(forms.ModelForm):
    """Form for rating individual messages"""
    
    class Meta:
        model = Message
        fields = ['user_rating']
        widgets = {
            'user_rating': forms.RadioSelect(choices=[
                (1, '👎 Unhelpful'),
                (2, '🤷 Somewhat Helpful'),
                (3, '👍 Helpful'),
                (4, '⭐ Very Helpful')
            ])
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.form_class = 'message-rating-form'


class FAQForm(forms.ModelForm):
    """Form for creating and editing FAQs"""
    
    class Meta:
        model = FAQ
        fields = [
            'category', 'question', 'answer', 'keywords', 
            'target_roles', 'priority', 'is_active'
        ]
        widgets = {
            'question': forms.Textarea(attrs={'rows': 3}),
            'keywords': forms.TextInput(attrs={
                'placeholder': 'Enter keywords separated by commas'
            }),
            'target_roles': forms.TextInput(attrs={
                'placeholder': 'student,teacher,admin (leave empty for all users)'
            }),
            'priority': forms.NumberInput(attrs={'min': 0, 'max': 100})
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.layout = Layout(
            Fieldset(
                'FAQ Content',
                Field('category'),
                Field('question'),
                Field('answer'),
                Field('keywords', 
                      help_text="Add keywords to improve search matching"),
            ),
            Fieldset(
                'Settings',
                Field('target_roles',
                      help_text="Specify user roles or leave empty for all users"),
                Field('priority',
                      help_text="Higher priority FAQs appear first in search"),
                Field('is_active'),
            ),
            Submit('submit', 'Save FAQ', css_class='btn btn-primary')
        )

    def clean_target_roles(self):
        target_roles = self.cleaned_data.get('target_roles', '')
        if target_roles:
            valid_roles = ['student', 'teacher', 'admin', 'editor', 'academic_officer']
            roles = [role.strip() for role in target_roles.split(',')]
            invalid_roles = [role for role in roles if role not in valid_roles]
            if invalid_roles:
                raise ValidationError(
                    f"Invalid roles: {', '.join(invalid_roles)}. "
                    f"Valid roles are: {', '.join(valid_roles)}"
                )
        return target_roles


class FAQCategoryForm(forms.ModelForm):
    """Form for creating and editing FAQ categories"""
    
    class Meta:
        model = FAQCategory
        fields = ['name', 'description', 'icon', 'is_active', 'order']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'icon': forms.TextInput(attrs={
                'placeholder': 'fas fa-question-circle'
            })
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.layout = Layout(
            Field('name'),
            Field('description'),
            Field('icon', help_text="Font Awesome icon class (e.g., fas fa-book)"),
            Field('order', help_text="Lower numbers appear first"),
            Field('is_active'),
            Submit('submit', 'Save Category', css_class='btn btn-primary')
        )


class ChatbotSettingsForm(forms.ModelForm):
    """Form for configuring chatbot settings"""
    
    class Meta:
        model = ChatbotSettings
        fields = [
            'widget_title', 'welcome_message', 'widget_color', 'widget_position',
            'is_enabled', 'enable_faq_suggestions', 'enable_typing_indicator',
            'auto_open_delay', 'enable_openai_fallback', 'faq_similarity_threshold',
            'max_conversation_length', 'allowed_roles', 'rate_limit_messages'
        ]
        widgets = {
            'welcome_message': forms.Textarea(attrs={'rows': 3}),
            'widget_color': forms.TextInput(attrs={'type': 'color'}),
            'auto_open_delay': forms.NumberInput(attrs={'min': 0, 'max': 60}),
            'faq_similarity_threshold': forms.NumberInput(attrs={
                'min': 0, 'max': 1, 'step': 0.1
            }),
            'max_conversation_length': forms.NumberInput(attrs={'min': 10, 'max': 200}),
            'rate_limit_messages': forms.NumberInput(attrs={'min': 1, 'max': 1000})
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.layout = Layout(
            Fieldset(
                'Appearance',
                Field('widget_title'),
                Field('welcome_message'),
                Field('widget_color'),
                Field('widget_position'),
                Field('auto_open_delay', 
                      help_text="Seconds to wait before auto-opening (0 = disabled)"),
            ),
            Fieldset(
                'Behavior',
                Field('is_enabled'),
                Field('enable_faq_suggestions'),
                Field('enable_typing_indicator'),
                Field('max_conversation_length'),
            ),
            Fieldset(
                'AI Configuration',
                Field('enable_openai_fallback'),
                Field('faq_similarity_threshold',
                      help_text="Minimum similarity score for FAQ matching"),
            ),
            Fieldset(
                'Access Control',
                Field('allowed_roles',
                      help_text="Comma-separated user roles"),
                Field('rate_limit_messages',
                      help_text="Maximum messages per user per hour"),
            ),
            Submit('submit', 'Save Settings', css_class='btn btn-primary')
        )

    def clean_faq_similarity_threshold(self):
        threshold = self.cleaned_data.get('faq_similarity_threshold')
        if threshold is not None and (threshold < 0 or threshold > 1):
            raise ValidationError("Similarity threshold must be between 0 and 1.")
        return threshold

    def clean_allowed_roles(self):
        allowed_roles = self.cleaned_data.get('allowed_roles', '')
        if allowed_roles:
            valid_roles = ['student', 'teacher', 'admin', 'editor', 'academic_officer']
            roles = [role.strip() for role in allowed_roles.split(',')]
            invalid_roles = [role for role in roles if role not in valid_roles]
            if invalid_roles:
                raise ValidationError(
                    f"Invalid roles: {', '.join(invalid_roles)}. "
                    f"Valid roles are: {', '.join(valid_roles)}"
                )
        return allowed_roles


class FAQSearchForm(forms.Form):
    """Form for searching FAQs"""
    query = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={
            'placeholder': 'Search FAQs...',
            'class': 'form-control',
            'autocomplete': 'off'
        }),
        label='',
        required=False
    )
    category = forms.ModelChoiceField(
        queryset=FAQCategory.objects.filter(is_active=True),
        required=False,
        empty_label="All Categories",
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'get'
        self.helper.form_class = 'faq-search-form'
        self.helper.layout = Layout(
            Div(
                Div(Field('query'), css_class='col-md-8'),
                Div(Field('category'), css_class='col-md-4'),
                css_class='row'
            )
        )


class ConversationSearchForm(forms.Form):
    """Form for searching conversations in admin"""
    user = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Search by username or email...',
            'class': 'form-control'
        })
    )
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-control'
        })
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-control'
        })
    )
    satisfaction_rating = forms.ChoiceField(
        choices=[('', 'Any Rating')] + Conversation._meta.get_field('satisfaction_rating').choices,
        required=False,
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'get'
        self.helper.layout = Layout(
            Div(
                Div(Field('user'), css_class='col-md-6'),
                Div(Field('satisfaction_rating'), css_class='col-md-6'),
                css_class='row'
            ),
            Div(
                Div(Field('date_from'), css_class='col-md-6'),
                Div(Field('date_to'), css_class='col-md-6'),
                css_class='row'
            ),
            Submit('search', 'Search', css_class='btn btn-primary')
        )

    def clean(self):
        cleaned_data = super().clean()
        date_from = cleaned_data.get('date_from')
        date_to = cleaned_data.get('date_to')
        
        if date_from and date_to and date_from > date_to:
            raise ValidationError("Start date must be before end date.")
        
        return cleaned_data


class BulkFAQImportForm(forms.Form):
    """Form for bulk importing FAQs from CSV"""
    csv_file = forms.FileField(
        help_text="Upload a CSV file with columns: category, question, answer, keywords, target_roles, priority",
        widget=forms.FileInput(attrs={
            'accept': '.csv',
            'class': 'form-control-file'
        })
    )
    overwrite_existing = forms.BooleanField(
        required=False,
        initial=False,
        help_text="Overwrite existing FAQs with the same question"
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.helper = FormHelper()
        self.helper.form_method = 'post'
        self.helper.form_enctype = 'multipart/form-data'
        self.helper.layout = Layout(
            Field('csv_file'),
            Field('overwrite_existing'),
            Submit('import', 'Import FAQs', css_class='btn btn-primary')
        )

    def clean_csv_file(self):
        csv_file = self.cleaned_data.get('csv_file')
        if csv_file:
            if not csv_file.name.endswith('.csv'):
                raise ValidationError("Please upload a CSV file.")
            
            # Check file size (max 5MB)
            if csv_file.size > 5 * 1024 * 1024:
                raise ValidationError("File size must be less than 5MB.")
        
        return csv_file