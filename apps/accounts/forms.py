# apps/accounts/forms.py
from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm, UserCreationForm, UserChangeForm, PasswordResetForm,
)
from .models import (
    User, Milestone, SupportMessage, SponsorRelationship,
    RecoveryPal, RecoveryGroup, GroupMembership, GroupPost,
    GroupChallenge, ChallengeParticipant, ChallengeCheckIn, ChallengeComment
)
from apps.accounts import message_safety_config
# CORRECT - no CustomUserCreationForm here
from .invite_models import WaitlistRequest, InviteCode, SystemSettings
from django.core.exceptions import ValidationError
from django.template import loader
import logging

from .email_service import send_email

logger = logging.getLogger(__name__)
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout, Fieldset, Submit, Div, HTML, Field
from crispy_forms.bootstrap import TabHolder, Tab

class WaitlistRequestForm(forms.ModelForm):
    """Form for users to request waitlist access"""

    class Meta:
        model = WaitlistRequest
        fields = ['first_name', 'last_name',
                  'email', 'reason', 'referral_source']
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'John'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Doe'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'your.email@example.com'
            }),
            'reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Tell us why you\'d like to join MyRecoveryPal...'
            }),
            'referral_source': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Friend, Social Media, Search Engine'
            }),
        }
        help_texts = {
            'email': 'We\'ll send your invite code to this email',
            'reason': 'Optional, but helps us understand our community',
        }

    def clean_email(self):
        email = self.cleaned_data['email'].lower()

        # Check if email already registered
        from .models import User
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(
                'This email is already registered. Please log in instead.'
            )

        # Check if already on waitlist
        if WaitlistRequest.objects.filter(email=email).exists():
            existing = WaitlistRequest.objects.get(email=email)
            if existing.status == 'pending':
                raise forms.ValidationError(
                    'You\'re already on the waitlist! We\'ll review your request soon.'
                )
            elif existing.status == 'approved':
                raise forms.ValidationError(
                    'You\'ve been approved! Check your email for your invite code.'
                )

        return email


class InviteCodeForm(forms.Form):
    """Form for entering invite code during registration"""

    invite_code = forms.CharField(
        max_length=32,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'XXXX-XXXX-XXXX',
            'style': 'text-transform: uppercase; letter-spacing: 2px;'
        }),
        help_text='Enter the invite code you received'
    )

    def clean_invite_code(self):
        code = self.cleaned_data['invite_code'].upper().strip()

        try:
            invite = InviteCode.objects.get(code=code)
            is_valid, message = invite.is_valid()

            if not is_valid:
                raise forms.ValidationError(message)

            return code
        except InviteCode.DoesNotExist:
            raise forms.ValidationError(
                'Invalid invite code. Please check and try again.')


class CustomUserCreationForm(forms.ModelForm):
    """Minimal-friction signup form: email + password only.

    Username is auto-generated server-side (see username_generator.py).
    Sobriety date is captured progressively in the profile/onboarding flow,
    not at signup. Confirm-password is replaced by a show-password toggle
    on the template side.
    """
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'autocomplete': 'email',
            'inputmode': 'email',
            'autocapitalize': 'off',
            'spellcheck': 'false',
            'placeholder': 'you@example.com',
        }),
    )
    password = forms.CharField(
        required=True,
        min_length=8,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password',
            'minlength': '8',
        }),
        help_text='At least 8 characters.',
    )
    # Carried over from the sobriety/clean-time calculators
    # (?sobriety_date=YYYY-MM-DD) so the date the visitor just entered isn't
    # lost at signup. Hidden, so the plain signup page stays email + password.
    sobriety_date = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = User
        fields = ('email',)  # username and password are handled in save()

    @staticmethod
    def parse_carried_date(value):
        """Return a plausible past date from a YYYY-MM-DD string, else None."""
        import datetime
        from django.utils import timezone
        from django.utils.dateparse import parse_date
        try:
            d = parse_date(value or '')
        except ValueError:  # well-formed but impossible, e.g. 2026-02-30
            return None
        # One day of slack: the visitor's local "today" can be ahead of ours.
        latest = timezone.localdate() + datetime.timedelta(days=1)
        if d is None or d.year < 1900 or d > latest:
            return None
        return d

    def carried_date(self):
        """The carried-over date for display on the signup page, if valid."""
        return self.parse_carried_date(self['sobriety_date'].value())

    def clean_sobriety_date(self):
        # Drop a bad value instead of raising: the visitor can't see or fix
        # a hidden field, so an error here would silently block signup.
        return self.parse_carried_date(self.cleaned_data.get('sobriety_date'))

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(
                'An account with this email already exists. Try signing in instead.'
            )
        return email

    def save(self, commit=True):
        from apps.accounts.username_generator import generate_unique_username
        user = User(
            email=self.cleaned_data['email'],
            username=generate_unique_username(),
            sobriety_date=self.cleaned_data.get('sobriety_date'),
        )
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user


class CustomUserCreationFormWithInvite(UserCreationForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'autocomplete': 'email'}),
        help_text='Required. Enter a valid email address.'
    )
    invite_code = forms.CharField(
        max_length=32,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'XXXX-XXXX-XXXX',
            'style': 'text-transform: uppercase; letter-spacing: 2px;'
        }),
        help_text='Enter your invite code'
    )
    sobriety_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        help_text='Optional. You can add this later.'
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'invite_code',
                  'password1', 'password2', 'sobriety_date')

    def clean_invite_code(self):
        code = self.cleaned_data['invite_code'].upper().strip()
        email = self.cleaned_data.get('email', '').lower()

        try:
            invite = InviteCode.objects.get(code=code)
            is_valid, message = invite.is_valid(email)

            if not is_valid:
                raise forms.ValidationError(message)

            # Store invite object for later use in save()
            self.invite_object = invite
            return code
        except InviteCode.DoesNotExist:
            raise forms.ValidationError(
                'Invalid invite code. Please check and try again.')

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']

        if commit:
            user.save()
            # Mark invite code as used
            if hasattr(self, 'invite_object'):
                self.invite_object.mark_as_used(user)

        return user
class UserProfileForm(forms.ModelForm):
    # The member's username, shown to them as their name. Not a model field
    # on this form, so it is validated and saved by hand below.
    handle = forms.CharField(
        required=False, max_length=150, label='Name',
        help_text='The name other members see, unless you add a first or last name below. '
                  'Letters, numbers and underscores, 3 to 20 characters.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['handle'].initial = self.instance.username
        self.fields['first_name'].help_text = (
            'Optional. If you add a first or last name, members see it in place of your name above.')

    def clean_handle(self):
        from apps.accounts.username_generator import clean_handle
        raw = self.cleaned_data.get('handle', '').strip()
        # Left blank or left alone: keep the current name. Names chosen before
        # these rules existed (dots, dashes, longer ones) must keep saving.
        if not raw or raw == self.instance.username:
            return self.instance.username
        return clean_handle(raw, self.instance)

    def save(self, commit=True):
        self.instance.username = self.cleaned_data['handle']
        return super().save(commit=commit)

    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'email', 'bio', 'location',
            'sobriety_date', 'recovery_goals', 'avatar',
            'pledge_reason', 'pledge_photo',
            'is_profile_public', 'show_sobriety_date', 'allow_messages',
            'email_notifications', 'anchor_followup_emails', 'newsletter_subscriber',
            'marketing_emails_enabled', 'is_sponsor'
        ]
        widgets = {
            'sobriety_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'bio': forms.Textarea(attrs={'rows': 4, 'class': 'form-control'}),
            'recovery_goals': forms.Textarea(attrs={'rows': 4, 'class': 'form-control'}),
        }
        labels = {
            'is_profile_public': 'Make my full profile public',
            'anchor_followup_emails': 'Notes from Anchor',
        }
        help_texts = {
            'bio': 'Tell the community about yourself (max 500 characters)',
            'location': 'City, State or Country',
            'sobriety_date': 'The date you began your recovery journey',
            'recovery_goals': 'What are you working towards in your recovery?',
            'pledge_reason': "Shown on your daily pledge, e.g. 'my daughter'.",
            'is_sponsor': 'Check this if you\'re available to sponsor others',
            'is_profile_public': (
                'Shows your bio, milestones, posts and activity to other members, '
                'and lets people who are not logged in see your profile. When this '
                'is off, members can still find you in the community directory by '
                'name, photo and location.'),
            'show_sobriety_date': 'Display your sobriety date and day count to other members',
            'allow_messages': 'Allow other members to send you private messages',
            'email_notifications': 'Receive email notifications for messages and milestones',
            'anchor_followup_emails': 'Email me when Anchor leaves a note',
            'newsletter_subscriber': 'Receive our weekly recovery newsletter',
            'marketing_emails_enabled': 'Receive the Friday "New in the Shop" digest and celebration emails when you hit a sobriety milestone',
        }


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ['title', 'description', 'date_achieved', 'milestone_type']
        widgets = {
            'date_achieved': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }


class SupportMessageForm(forms.ModelForm):
    # Capped so the scam check (apps/accounts/message_safety.py) always scores the
    # whole message that would be delivered.
    message = forms.CharField(
        max_length=message_safety_config.MAX_MESSAGE_CHARS,
        widget=forms.Textarea(attrs={'rows': 5}))

    class Meta:
        model = SupportMessage
        fields = ['subject', 'message']
        widgets = {
            'message': forms.Textarea(attrs={'rows': 5}),
        }


class SponsorRequestForm(forms.ModelForm):
    """Form for requesting a sponsor relationship"""

    class Meta:
        model = SponsorRelationship
        fields = ['notes', 'meeting_frequency', 'communication_method']
        widgets = {
            'notes': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Tell them why you would like them as your sponsor...'
            }),
            'meeting_frequency': forms.TextInput(attrs={
                'placeholder': 'e.g., Weekly, Bi-weekly, Monthly'
            }),
            'communication_method': forms.TextInput(attrs={
                'placeholder': 'e.g., Phone calls, Video chat, In-person'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Fieldset(
                'Sponsor Request Details',
                'notes',
                'meeting_frequency',
                'communication_method',
            ),
            Submit('submit', 'Send Sponsor Request',
                   css_class='btn btn-primary')
        )


class RecoveryPalForm(forms.ModelForm):
    """Form for requesting a recovery pal partnership"""

    class Meta:
        model = RecoveryPal
        fields = ['check_in_frequency', 'shared_goals']
        widgets = {
            'check_in_frequency': forms.TextInput(attrs={
                'placeholder': 'e.g., Daily, Weekly, As needed'
            }),
            'shared_goals': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'What goals would you like to work on together?'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            Fieldset(
                'Recovery Pal Partnership',
                HTML('<p class="text-muted">Recovery pals support each other through regular check-ins and shared accountability.</p>'),
                'check_in_frequency',
                'shared_goals',
            ),
            Submit('submit', 'Send Pal Request', css_class='btn btn-success')
        )


class RecoveryGroupForm(forms.ModelForm):
    """Form for creating recovery groups"""

    class Meta:
        model = RecoveryGroup
        fields = [
            'name', 'description', 'group_type', 'privacy_level',
            'max_members', 'location', 'meeting_schedule',
            'group_image', 'group_color'
        ]
        widgets = {
            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Describe the purpose and focus of this group...'
            }),
            'group_type': forms.Select(),
            'privacy_level': forms.Select(),
            'max_members': forms.NumberInput(attrs={
                'min': 2,
                'max': 500,
                'placeholder': 'Leave empty for unlimited'
            }),
            'location': forms.TextInput(attrs={
                'placeholder': 'City, State or Online'
            }),
            'meeting_schedule': forms.TextInput(attrs={
                'placeholder': 'e.g., Tuesdays 7pm EST, First Saturday of month'
            }),
            'group_color': forms.TextInput(attrs={
                'type': 'color',
                'class': 'form-control form-control-color'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            TabHolder(
                Tab(
                    'Basic Info',
                    'name',
                    'description',
                    'group_type',
                    'privacy_level',
                ),
                Tab(
                    'Settings',
                    'max_members',
                    'location',
                    'meeting_schedule',
                ),
                Tab(
                    'Appearance',
                    'group_image',
                    'group_color',
                ),
            ),
            Submit('submit', 'Create Group', css_class='btn btn-primary')
        )

    def clean_name(self):
        name = self.cleaned_data['name']
        if RecoveryGroup.objects.filter(name=name, is_active=True).exists():
            raise ValidationError('A group with this name already exists.')
        return name


class GroupPostForm(forms.ModelForm):
    """Form for creating posts within recovery groups"""

    class Meta:
        model = GroupPost
        fields = ['post_type', 'title', 'content', 'is_anonymous']
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 6,
                'placeholder': 'Share your thoughts with the group...'
            }),
            'title': forms.TextInput(attrs={
                'placeholder': 'Give your post a title...'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.layout = Layout(
            'post_type',
            'title',
            'content',
            Field('is_anonymous', wrapper_class='form-check'),
            Submit('submit', 'Share with Group', css_class='btn btn-primary')
        )


class GroupMembershipForm(forms.ModelForm):
    """Form for managing group memberships"""

    class Meta:
        model = GroupMembership
        fields = ['role_notes']
        widgets = {
            'role_notes': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Why would you like to join this group?'
            }),
        }


# Challenge System Forms
class GroupChallengeForm(forms.ModelForm):
    """Form for creating group challenges"""

    class Meta:
        model = GroupChallenge
        fields = [
            'title', 'description', 'challenge_type', 'duration_days',
            'start_date', 'daily_goal_description', 'rules_and_guidelines',
            'is_public', 'max_participants', 'allow_pal_system',
            'enable_leaderboard', 'enable_daily_check_in',
            'completion_badge_name', 'completion_message'
        ]
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 4}),
            'daily_goal_description': forms.Textarea(attrs={'rows': 3}),
            'rules_and_guidelines': forms.Textarea(attrs={'rows': 3}),
            'completion_message': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            # Limit group choices to groups user is a member of
            self.fields['group'] = forms.ModelChoiceField(
                queryset=user.get_joined_groups(),
                empty_label="Select a group..."
            )


class JoinChallengeForm(forms.ModelForm):
    """Form for joining a challenge"""

    class Meta:
        model = ChallengeParticipant
        fields = ['personal_goal', 'motivation_note']
        widgets = {
            'personal_goal': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'What do you hope to achieve in this challenge?'
            }),
            'motivation_note': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'What motivates you to take on this challenge?'
            }),
        }


class ChallengeCheckInForm(forms.ModelForm):
    """Form for daily challenge check-ins"""

    class Meta:
        model = ChallengeCheckIn
        fields = [
            'completed_daily_goal', 'mood', 'progress_note',
            'custom_metric_1', 'custom_metric_2', 'is_shared_with_group'
        ]
        widgets = {
            'progress_note': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'How did today go? Any challenges or wins?'
            }),
        }

    def __init__(self, challenge=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.challenge = challenge

        # Customize metric labels based on challenge type
        if challenge:
            if challenge.challenge_type == 'exercise':
                self.fields['custom_metric_1'].label = 'Minutes Exercised'
                self.fields['custom_metric_2'].label = 'Intensity (1-10)'
            elif challenge.challenge_type == 'mindfulness':
                self.fields['custom_metric_1'].label = 'Minutes Meditated'
                self.fields['custom_metric_2'].label = 'Mindfulness Rating (1-10)'


class ChallengeCommentForm(forms.ModelForm):
    """Form for commenting on challenge check-ins"""

    class Meta:
        model = ChallengeComment
        fields = ['content']
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Leave an encouraging comment...'
            }),
        }


class PalRequestForm(forms.Form):
    """Form for requesting accountability partner in challenges"""

    message = forms.CharField(
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'Why would you like to be accountability partners?'
        }),
        required=False
    )


class ChallengeFilterForm(forms.Form):
    """Form for filtering challenges"""

    status = forms.ChoiceField(
        choices=[('', 'All Statuses')] + list(GroupChallenge.STATUS_CHOICES),
        required=False
    )

    challenge_type = forms.ChoiceField(
        choices=[('', 'All Types')] + list(GroupChallenge.CHALLENGE_TYPES),
        required=False
    )

    duration = forms.ChoiceField(
        choices=[('', 'Any Duration')] + list(GroupChallenge.DURATION_CHOICES),
        required=False
    )

    search = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Search challenges...'
        })
    )

    my_challenges_only = forms.BooleanField(
        required=False,
        label='My challenges only'
    )


class UserSearchForm(forms.Form):
    """Advanced user search form"""

    search = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Search users...',
            'class': 'form-control'
        })
    )

    location = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Location...'
        })
    )

    is_sponsor = forms.BooleanField(
        required=False,
        label='Sponsors only'
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_method = 'get'
        self.helper.layout = Layout(
            Div(
                Div('search', css_class='col-md-6'),
                Div('location', css_class='col-md-6'),
                css_class='row'
            ),
            Div(
                Div('is_sponsor', css_class='col-md-6'),
                css_class='row'
            ),
            Submit('submit', 'Search', css_class='btn btn-outline-primary')
        )


class LoginForm(AuthenticationForm):
    """Either works (see backends.EmailBackend), so the label says so."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Email or username'


class ResendPasswordResetForm(PasswordResetForm):
    """Password reset that uses the project's own email transport.

    Django's PasswordResetForm.send_mail() builds an EmailMultiAlternatives
    and calls .send(), which goes straight to the SMTP backend. That made
    password reset the only email in the project not using
    email_service.send_email() (Resend HTTP, with SMTP only as a fallback),
    and it broke the moment the SMTP credentials stopped authenticating —
    Sentry PYTHON-DJANGO-50, SMTPServerDisconnected.

    The subject is built here rather than rendered from
    registration/password_reset_subject.txt: django.contrib.admin ships its
    own copy of that template and precedes this app in INSTALLED_APPS, so
    with APP_DIRS=True it wins. Same shadowing trap as PYTHON-DJANGO-1G.
    """

    subject = 'Reset your MyRecoveryPal password'

    def send_mail(self, subject_template_name, email_template_name, context,
                  from_email, to_email, html_email_template_name=None):
        plain_message = loader.render_to_string(email_template_name, context)
        html_message = (
            loader.render_to_string(html_email_template_name, context)
            if html_email_template_name else ''
        )
        try:
            sent, error = send_email(
                subject=self.subject,
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=to_email,
                from_email=from_email,
            )
        except Exception:
            # A dead mail provider must not 500 a password reset POST, and
            # must not reveal whether the address has an account. The user
            # still lands on the "check your inbox" page.
            logger.exception(
                'Password reset email raised for %s', to_email)
            return

        if not sent:
            logger.error(
                'Password reset email to %s failed: %s', to_email, error)
