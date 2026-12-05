"""
Django settings for recovery_hub project.
"""
import ssl
from celery.schedules import crontab
import os
import sys
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
import dj_database_url
import cloudinary
import cloudinary.uploader
import cloudinary.api

# Build paths inside the project
BASE_DIR = Path(__file__).resolve().parent.parent

# ========================================
# Sentry Error Monitoring
# ========================================
# Initialize Sentry for error tracking in production
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.redis import RedisIntegration
    from sentry_sdk.integrations.celery import CeleryIntegration

    def _drop_recovered_db_drops(event, hint):
        """
        Drop transient Railway Postgres connection-drop errors that
        DatabaseConnectionMiddleware already recovers from via retry.

        Django fires got_request_exception (which Sentry hooks) on the FIRST
        failed attempt, before the exception returns to the retry middleware —
        so a request that recovers on retry still emits a Sentry event. These
        are noise: 0 users impacted, almost always crawler traffic.

        Scoped to the connection-drop signatures only, so genuine query/integrity
        errors still report. A sustained DB outage (retries exhausted) still
        surfaces via the middleware's logger.error() in Railway logs and via the
        flood of other errors it would cause.
        """
        exc_info = hint.get('exc_info')
        if exc_info:
            from django.db.utils import OperationalError, InterfaceError
            # sentry-sdk's own SQL instrumentation reads
            # connection.get_dsn_parameters() outside Django's
            # wrap_database_errors, so a drop can arrive as the raw psycopg2
            # error rather than the django.db one. Match both, in step with
            # middleware.DB_CONNECTION_ERRORS — anything the retry recovers
            # from must also be filtered here.
            db_errors = (OperationalError, InterfaceError)
            try:
                import psycopg2
            except ImportError:
                pass
            else:
                db_errors += (psycopg2.OperationalError, psycopg2.InterfaceError)
            exc_value = exc_info[1]
            if isinstance(exc_value, db_errors):
                msg = str(exc_value).lower()
                transient_signatures = (
                    'cursor already closed',
                    'connection already closed',
                    'server closed the connection',
                    'terminating connection',
                    'connection not open',
                    'ssl connection has been closed',
                    'consuming input failed',
                )
                if any(sig in msg for sig in transient_signatures):
                    return None  # drop the event
        return event

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        before_send=_drop_recovered_db_drops,
        integrations=[
            DjangoIntegration(),
            RedisIntegration(),
            CeleryIntegration(),
        ],
        # Set traces_sample_rate to 1.0 to capture 100% of transactions for performance monitoring.
        # Adjust this value in production to reduce costs
        traces_sample_rate=0.1 if not os.environ.get('DEBUG', 'False').lower() == 'true' else 1.0,

        # Capture 10% of errors for issue tracking
        # Set to 1.0 to capture all errors (may increase costs)
        sample_rate=1.0,

        # Send default PII (Personally Identifiable Information)
        send_default_pii=False,  # Set to False to avoid sending user data

        # Environment name (production, staging, development)
        environment=os.environ.get('SENTRY_ENVIRONMENT', 'production'),

        # Release tracking (useful for tracking which code version has issues)
        # Format: 'myrecoverypal@1.0.0' or use git commit SHA
        release=os.environ.get('RAILWAY_GIT_COMMIT_SHA', 'unknown'),
    )

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    # A deployed service must never sign sessions with a key that is printed
    # in a public repo. The image build runs collectstatic before Railway
    # injects variables, so that one command is allowed through.
    if os.environ.get('RAILWAY_ENVIRONMENT') and 'collectstatic' not in sys.argv:
        raise ImproperlyConfigured('SECRET_KEY must be set on Railway.')
    SECRET_KEY = 'django-insecure-change-this-in-production'

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'

# Parse ALLOWED_HOSTS from environment variable
ALLOWED_HOSTS = [
    'localhost',
    '127.0.0.1',
    '.up.railway.app',  # Railway subdomain
    'myrecoverypal.com',
    'www.myrecoverypal.com',
    '.myrecoverypal.com',
]

CSRF_TRUSTED_ORIGINS = [
    'https://*.up.railway.app',
    'https://myrecoverypal.com',
    'https://www.myrecoverypal.com',
    'capacitor://localhost',
    'ionic://localhost',
]

# Add any additional hosts from environment
extra_hosts = os.environ.get('ALLOWED_HOSTS', '')
if extra_hosts:
    ALLOWED_HOSTS.extend([h.strip()
                         for h in extra_hosts.split(',') if h.strip()])

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # cloudinary_storage listed AFTER staticfiles so Django's built-in
    # collectstatic command wins (cloudinary_storage's override blocks
    # unhashed file copies, which breaks WhiteNoise static serving).
    # MediaCloudinaryStorage still works for user media uploads.
    'cloudinary_storage',
    'cloudinary',
    'django.contrib.sites',
    'django.contrib.humanize',

    # Third party apps
    'crispy_forms',
    'crispy_bootstrap5',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'rest_framework',
    'corsheaders',
    'storages',

    # Local apps
    'apps.core',
    'apps.accounts',
    'apps.blog',
    'resources',  # FIXED: Changed from 'apps.resources' to 'resources'
    'apps.journal',
    'apps.store',
    'apps.newsletter',
    'apps.support_services',
    'django.contrib.sitemaps',
    'django_summernote',

    # PWA Support (optional - install with: pip install django-pwa)
    # 'pwa',
]

# Add debug toolbar in development
if DEBUG:
    try:
        import debug_toolbar
        import django_extensions
        INSTALLED_APPS += ['debug_toolbar', 'django_extensions']
    except ImportError:
        pass  # These packages might not be installed

SITE_ID = 1
# Get site domain from environment or use default
# Force www — non-www duplicates cause de-indexing (23 canonical conflicts in GSC)
PREPEND_WWW = True
SITE_DOMAIN = os.environ.get('SITE_DOMAIN', 'www.myrecoverypal.com')
SITE_URL = os.environ.get('SITE_URL', f'https://{SITE_DOMAIN}')

# SEO Defaults
SEO_DEFAULT_TITLE = "MyRecoveryPal - Your Recovery Support Community"
SEO_DEFAULT_DESCRIPTION = "Join MyRecoveryPal, a supportive community for individuals in recovery. Track milestones, connect with peers, journal your journey, and access recovery resources."
SEO_DEFAULT_KEYWORDS = "recovery support, addiction recovery, sobriety tracker, recovery community, peer support"

# Social Media
TWITTER_HANDLE = "@myrecoverypal"
FACEBOOK_PAGE = "https://www.facebook.com/getmyrecoverypal"
INSTAGRAM_HANDLE = "@myrecoverypal"

MIDDLEWARE = [
    'apps.accounts.middleware.HealthCheckMiddleware',  # Railway deploy health check (must be first)
    'django.middleware.security.SecurityMiddleware',
    'apps.accounts.middleware.ContentSecurityPolicyMiddleware',  # Content-Security-Policy header
    'apps.accounts.middleware.DatabaseConnectionMiddleware',  # Fix stale DB connections
    'whitenoise.middleware.WhiteNoiseMiddleware',  # WhiteNoise for static files
    'django.middleware.gzip.GZipMiddleware',  # Compress HTML/JSON responses (reduces egress ~70%)
    'apps.accounts.middleware.NoCacheHTMLMiddleware',  # Prevent WKWebView from caching HTML
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'apps.accounts.middleware.UserTimezoneMiddleware',  # Activate user's IANA tz for localdate()
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'apps.accounts.rate_limiting.RateLimitMiddleware',  # Rate limiting protection
    'apps.accounts.middleware.SEONoIndexMiddleware',  # X-Robots-Tag: noindex on auth-only pages
]

# Add debug toolbar middleware in development
if DEBUG:
    try:
        import debug_toolbar
        MIDDLEWARE.insert(0, 'debug_toolbar.middleware.DebugToolbarMiddleware')
        INTERNAL_IPS = ['127.0.0.1']
    except ImportError:
        pass

ROOT_URLCONF = 'recovery_hub.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                # Subscription context for premium feature gating
                'apps.accounts.context_processors.subscription_context',
                'apps.accounts.context_processors.csp_nonce',
                # SEO defaults for better search engine visibility
                'apps.core.context_processors.seo_defaults',
                'apps.core.context_processors.ga_events',
                'apps.core.context_processors.whats_new',
                # Add PWA context processor if using django-pwa
                # 'pwa.context_processors.pwa',
            ],
        },
    },
]

WSGI_APPLICATION = 'recovery_hub.wsgi.application'

# Database
DATABASE_URL = os.environ.get('DATABASE_URL')

# Only configure database if DATABASE_URL exists
if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.config(
            default=DATABASE_URL,
            # conn_max_age=0: open a fresh connection per request, close it at the end.
            # Persistent connections (conn_max_age=600) + CONN_HEALTH_CHECKS still threw
            # "connection already closed" on Railway's Postgres proxy — the per-request
            # health check doesn't reliably guard ATOMIC_REQUESTS' BEGIN, so requests kept
            # inheriting dead connections (Sentry PYTHON-DJANGO-26/3R/44, mostly crawler
            # hits → 500s on blog posts). Connection churn is negligible at this traffic.
            conn_max_age=0,
        )
    }
    # Merge PostgreSQL options (don't overwrite existing options from dj-database-url)
    db_options = DATABASES['default'].get('OPTIONS', {})
    db_options.update({
        'connect_timeout': 30,
        # TCP keepalive settings to detect dropped connections
        'keepalives': 1,
        'keepalives_idle': 30,
        'keepalives_interval': 10,
        'keepalives_count': 5,
    })
    DATABASES['default']['OPTIONS'] = db_options
    # Enable atomic requests for better transaction handling
    DATABASES['default']['ATOMIC_REQUESTS'] = True
    # Verify connection is alive before use (Django 4.1+) - prevents "connection already closed" errors
    DATABASES['default']['CONN_HEALTH_CHECKS'] = True
else:
    # Use SQLite as fallback (for build phase and local dev)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Custom User Model
AUTH_USER_MODEL = 'accounts.User'

# Login URLs
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'accounts:progress'
LOGOUT_REDIRECT_URL = 'core:index'

# Django-allauth settings
# The login form takes the generated username or the email the member signed up with
AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'apps.accounts.backends.EmailBackend',
]
ACCOUNT_LOGIN_METHODS = {'email'}
ACCOUNT_SIGNUP_FIELDS = ['email*', 'password1*', 'password2*']
# SECURITY: Email verification mandatory for production
ACCOUNT_EMAIL_VERIFICATION = 'mandatory' if not DEBUG else 'optional'

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# FIXED: Ensure STATICFILES_DIRS points to the correct location
if os.path.exists(BASE_DIR / 'static'):
    STATICFILES_DIRS = [
        BASE_DIR / 'static',
    ]
else:
    STATICFILES_DIRS = []

# File upload settings
FILE_UPLOAD_MAX_MEMORY_SIZE = 5242880  # 5MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 5242880  # 5MB

# WhiteNoise for serving static files
# CompressedManifestStaticFilesStorage generates content-hashed filenames
# (e.g. base-inline.abc123.css) for automatic cache busting on deploy.
# MANIFEST_STRICT=False treats missing references as warnings (DRF CSS
# references font variants that may not exist) rather than build failures.
# (STORAGES replaces STATICFILES_STORAGE / DEFAULT_FILE_STORAGE, which
# Django 5.1 removed — left in place they are silently ignored.)
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

# WhiteNoise settings
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = DEBUG
# Don't fail if a referenced static file is missing (warn instead)
WHITENOISE_MANIFEST_STRICT = False
# Cache lifetime for files WITHOUT a content hash in their name (robots.txt
# and the other root_files, unhashed /static/ paths). Hashed files are always
# served "immutable" by WhiteNoise regardless of this setting. Keep it short:
# at one year, an edited robots.txt stayed cached at Cloudflare for days.
WHITENOISE_MAX_AGE = 3600

# Only set WHITENOISE_ROOT if the directory exists
if os.path.exists(BASE_DIR / 'root_files'):
    WHITENOISE_ROOT = BASE_DIR / 'root_files'

# Keep both hashed and unhashed files for compatibility
WHITENOISE_KEEP_ONLY_HASHED_FILES = False
# Skip compressing already-compressed binary formats
WHITENOISE_SKIP_COMPRESS_EXTENSIONS = ['jpg', 'jpeg', 'png', 'gif', 'webp',
                                       'zip', 'gz', 'tgz', 'bz2', 'tbz', 'xz', 'br', 'swf', 'flv', 'woff', 'woff2']

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Crispy forms
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# Cloudinary configuration - Simplified to avoid signature issues
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME', ''),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY', ''),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET', ''),
    'SECURE': True,  # Use HTTPS
}

# CKEditor Configuration
CKEDITOR_UPLOAD_PATH = "uploads/"
CKEDITOR_CONFIGS = {
    'default': {
        'toolbar': 'full',
        'height': 400,
        'width': '100%',
        'toolbar_Custom': [
            {'name': 'document', 'items': [
                'Source', '-', 'Save', 'Preview', 'Print']},
            {'name': 'clipboard', 'items': [
                'Cut', 'Copy', 'Paste', 'PasteText', 'PasteFromWord', '-', 'Undo', 'Redo']},
            {'name': 'editing', 'items': [
                'Find', 'Replace', '-', 'SelectAll']},
            {'name': 'basicstyles', 'items': [
                'Bold', 'Italic', 'Underline', 'Strike', 'Subscript', 'Superscript', '-', 'RemoveFormat']},
            {'name': 'paragraph', 'items': ['NumberedList', 'BulletedList', '-', 'Outdent', 'Indent', '-',
                                            'Blockquote', 'CreateDiv', '-', 'JustifyLeft', 'JustifyCenter', 'JustifyRight', 'JustifyBlock']},
            {'name': 'links', 'items': ['Link', 'Unlink', 'Anchor']},
            {'name': 'insert', 'items': [
                'Image', 'Table', 'HorizontalRule', 'SpecialChar', 'PageBreak']},
            {'name': 'styles', 'items': [
                'Styles', 'Format', 'Font', 'FontSize']},
            {'name': 'colors', 'items': ['TextColor', 'BGColor']},
            {'name': 'tools', 'items': ['Maximize', 'ShowBlocks']},
        ],
        'extraPlugins': ','.join([
            'uploadimage',
            'div',
            'autolink',
            'autoembed',
            'embedsemantic',
            'autogrow',
            'widget',
            'lineutils',
            'clipboard',
            'dialog',
            'dialogui',
            'elementspath',
            'pastefromword',
        ]),
        'removePlugins': 'stylesheetparser',
        'allowedContent': True,
        'autoParagraph': False,
        'enterMode': 2,  # ENTER_BR
    }
}

# Allow iframe and other HTML elements for Medium embeds
CKEDITOR_ALLOW_NONIMAGE_FILES = True

SUMMERNOTE_CONFIG = {
    'summernote': {
        'width': '100%',
        'height': '400',
        'toolbar': [
            ['style', ['style']],
            ['font', ['bold', 'underline', 'italic', 'clear']],
            ['fontname', ['fontname']],
            ['fontsize', ['fontsize']],
            ['color', ['color']],
            ['para', ['ul', 'ol', 'paragraph']],
            ['height', ['height']],
            ['table', ['table']],
            ['insert', ['link', 'picture', 'video', 'hr']],
            ['view', ['fullscreen', 'codeview', 'help']],
            ['misc', ['undo', 'redo']],
        ],
        'styleTags': ['p', 'blockquote', 'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'],
        'fontNames': ['Arial', 'Georgia', 'Times New Roman', 'Verdana'],
        'codemirror': {
            'mode': 'htmlmixed',
            'lineNumbers': True,
            'theme': 'monokai',
        },
        'cleaner': {
            'notTimeOut': 2400,
            'action': 'paste',
            'keepHtml': True,
            'keepClasses': True,
            'badTags': ['script', 'applet'],
            'badAttributes': ['onclick', 'onerror'],
        },
    },
    # Image uploads from the editor go to Cloudinary — members only.
    'attachment_require_authentication': True,
}

# Only use Cloudinary if credentials are provided
if os.environ.get('CLOUDINARY_CLOUD_NAME'):
    STORAGES['default'] = {'BACKEND': 'cloudinary_storage.storage.MediaCloudinaryStorage'}

    # Simplified configuration to avoid signature errors
    CLOUDINARY_STORAGE.update({
        'FOLDER': 'myrecoverypal',  # Simple folder without subfolders
        'OVERWRITE': True,  # Overwrite files with same name
        'RESOURCE_TYPE': 'auto',  # Auto-detect resource type
    })

    # Initialize cloudinary
    cloudinary.config(
        cloud_name=os.environ.get('CLOUDINARY_CLOUD_NAME'),
        api_key=os.environ.get('CLOUDINARY_API_KEY'),
        api_secret=os.environ.get('CLOUDINARY_API_SECRET'),
        secure=True
    )

# Session configuration for better performance
SESSION_SAVE_EVERY_REQUEST = False if not DEBUG else True

# ========================================
# PWA (Progressive Web App) Settings
# ========================================

PWA_APP_NAME = 'MyRecoveryPal'
PWA_APP_DESCRIPTION = "Your Journey to Recovery Starts Here"
PWA_APP_THEME_COLOR = '#1e4d8b'
PWA_APP_BACKGROUND_COLOR = '#f8f9fa'
PWA_APP_DISPLAY = 'standalone'
PWA_APP_SCOPE = '/'
PWA_APP_ORIENTATION = 'any'
PWA_APP_START_URL = '/'
PWA_APP_STATUS_BAR_COLOR = 'default'
PWA_APP_ICONS = [
    {
        'src': '/static/images/icon-192.png',
        'sizes': '192x192',
        'type': 'image/png',
        'purpose': 'any maskable'
    },
    {
        'src': '/static/images/icon-512.png',
        'sizes': '512x512',
        'type': 'image/png',
        'purpose': 'any maskable'
    }
]
PWA_APP_ICONS_APPLE = [
    {
        'src': '/static/images/icon-180.png',
        'sizes': '180x180'
    }
]
PWA_APP_SPLASH_SCREEN = [
    {
        'src': '/static/images/splash-640x1136.png',
        'media': '(device-width: 320px) and (device-height: 568px) and (-webkit-device-pixel-ratio: 2)'
    }
]
PWA_APP_DIR = 'ltr'
PWA_APP_LANG = 'en-US'
PWA_APP_SHORTCUTS = [
    {
        "name": "Daily Journal",
        "url": "/journal/",
        "description": "Write in your recovery journal",
        "icon": "/static/images/journal-icon.png"
    },
    {
        "name": "Find Meetings",
        "url": "/support/meetings/",
        "description": "Find recovery meetings near you",
        "icon": "/static/images/meeting-icon.png"
    },
    {
        "name": "Crisis Help",
        "url": "/support/crisis/",
        "description": "Get immediate crisis support",
        "icon": "/static/images/crisis-icon.png"
    }
]
PWA_APP_SCREENSHOTS = [
    {
        'src': '/static/images/screenshot1.png',
        'type': 'image/png',
        'sizes': '540x720'
    },
    {
        'src': '/static/images/screenshot2.png',
        'type': 'image/png',
        'sizes': '540x720'
    }
]
PWA_SERVICE_WORKER_PATH = os.path.join(BASE_DIR, 'static', 'service-worker.js')
PWA_APP_DEBUG_MODE = DEBUG

# ========================================
# Mobile App Configuration
# ========================================

# Mobile-specific settings
MOBILE_APP_IOS_APP_ID = 'com.myrecoverypal.app'
MOBILE_APP_ANDROID_APP_ID = 'com.myrecoverypal.app'
MOBILE_APP_APPLE_MOBILE_WEB_APP_CAPABLE = True
MOBILE_APP_APPLE_MOBILE_WEB_APP_STATUS_BAR_STYLE = 'default'
MOBILE_APP_APPLE_MOBILE_WEB_APP_TITLE = 'RecoveryPal'

# Apple Smart App Banner (for promoting iOS app if you have one)
# MOBILE_APP_IOS_APP_STORE_ID = 'your-app-store-id'

# Android App Links
# MOBILE_APP_ANDROID_PACKAGE = 'com.myrecoverypal.app'
# MOBILE_APP_ANDROID_APP_NAME = 'MyRecoveryPal'

# ========================================
# Email Configuration - Using Resend
# ========================================

EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend'
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.resend.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '465'))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'False') == 'True'
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL', 'True') == 'True'
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', 'resend')
EMAIL_HOST_PASSWORD = os.environ.get(
    'RESEND_API_KEY', os.environ.get('EMAIL_HOST_PASSWORD', ''))
DEFAULT_FROM_EMAIL = os.environ.get(
    'DEFAULT_FROM_EMAIL',
    'MyRecoveryPal <noreply@myrecoverypal.com>'
)  # ✅ From env
SERVER_EMAIL = os.environ.get('SERVER_EMAIL', DEFAULT_FROM_EMAIL)  # ✅ From env

# The address users are told to write to, and where operational alerts land
# (payment disputes, facility signups, Django 500 mail). This must be a mailbox
# a human actually reads — never noreply@, which nobody monitors.
# Cloudflare Email Routing forwards support@ (and privacy@, ryan@, plus a
# catch-all) on to the real inbox; see the zone's email routing rules.
SUPPORT_EMAIL = os.environ.get('SUPPORT_EMAIL', 'support@myrecoverypal.com')

# Groups, challenges and sponsor matching had near-zero use at our size (2026-10:
# 0 challenge participants and 0 sponsor pairings ever, 1 group post), and empty
# rooms make the app feel deserted. Their entry points are hidden while this is
# False; the pages still work, so existing members and program cohorts are fine.
# Flip to True when the community is big enough to fill them.
SHOW_GROUPS_CHALLENGES_SPONSORS = False

# Staff can publish feed posts as this account ("Post as" in the feed
# composer). Off while blank. Set it to the username of an account you control.
OFFICIAL_POST_USERNAME = os.environ.get('OFFICIAL_POST_USERNAME', '')

# Django mails unhandled 500s here (belt and braces alongside Sentry).
ADMINS = [('MyRecoveryPal', SUPPORT_EMAIL)]
MANAGERS = ADMINS

# Where new self-serve facility-signup notifications are sent.
FACILITY_SIGNUP_NOTIFY_EMAIL = os.environ.get(
    'FACILITY_SIGNUP_NOTIFY_EMAIL', SUPPORT_EMAIL)

# Email timeout settings
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', '30'))

# Site URL is now configured at the top of settings.py (line ~132)
# Removed duplicate definition to avoid confusion

# Email debug settings (only in development)
if DEBUG:
    # Uncomment below to print emails to console instead of sending (for testing)
    # EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    pass

# Fail silently in development, raise errors in production
EMAIL_FAIL_SILENTLY = DEBUG

# SSL Configuration for Email

# Try to use certifi for certificate verification
try:
    import certifi
    os.environ['SSL_CERT_FILE'] = certifi.where()
except ImportError:
    pass  # certifi not installed, will use system certificates

# ========================================
# CORS and CSRF Settings
# ========================================

# CORS settings
CORS_ALLOWED_ORIGINS = [
    'https://myrecoverypal.com',
    'https://www.myrecoverypal.com',
    'capacitor://localhost',
    'ionic://localhost',
]

if DEBUG:
    CORS_ALLOWED_ORIGINS.extend([
        'http://localhost:8000',
        'http://localhost:3000',
        'http://127.0.0.1:8000',
        'http://127.0.0.1:3000',
    ])

# Allow CORS for PWA to work properly
CORS_ALLOW_CREDENTIALS = True
CORS_EXPOSE_HEADERS = ['Content-Type', 'X-CSRFToken']

# CSRF settings (already defined at top, but adding extras here)
# Parse additional CSRF origins from environment
extra_csrf = os.environ.get('CSRF_TRUSTED_ORIGINS', '')
if extra_csrf:
    CSRF_TRUSTED_ORIGINS.extend([o.strip()
                                for o in extra_csrf.split(',') if o.strip()])

# ========================================
# Security Settings
# ========================================

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

    # Additional security headers for mobile apps
    SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
    SECURE_REFERRER_POLICY = 'same-origin'

# Content Security Policy: the header is built by
# apps.accounts.middleware.ContentSecurityPolicyMiddleware. Set
# CSP_REPORT_ONLY=true to stop enforcing (report-only) without a deploy.
CSP_REPORT_ONLY = os.environ.get('CSP_REPORT_ONLY', 'False').lower() == 'true'
# CSP_STRICT=true replaces script-src 'unsafe-inline' with a per-request nonce.
# Leave it off until no template has an inline on*= handler left.
CSP_STRICT = os.environ.get('CSP_STRICT', 'False').lower() == 'true'

if not DEBUG:
    SECURE_CONTENT_TYPE_OPTIONS_HEADER = True  # X-Content-Type-Options: nosniff
    SECURE_BROWSER_XSS_FILTER = True  # X-XSS-Protection: 1; mode=block
    X_FRAME_OPTIONS = 'DENY'  # Prevent clickjacking

# ========================================
# Cache Configuration
# ========================================

# Redis/Celery Configuration (if using Railway Redis)
REDIS_URL = os.environ.get('REDIS_URL')
if REDIS_URL:
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL

    from redis.backoff import ExponentialBackoff
    from redis.exceptions import ConnectionError as RedisConnectionError
    from redis.exceptions import TimeoutError as RedisTimeoutError
    from redis.retry import Retry

    # Pooled connections can go stale while idle (Railway's private network
    # drops them), surfacing as "Error while reading from socket: (11,
    # 'Resource temporarily unavailable')". Ping connections idle for 30s
    # before reuse, and reconnect + retry a command that hits a dead socket
    # instead of failing it on the first try.
    REDIS_POOL_KWARGS = {
        'health_check_interval': 30,
        'socket_keepalive': True,
        'retry': Retry(ExponentialBackoff(cap=0.5, base=0.05), 3),
        'retry_on_error': [RedisConnectionError, RedisTimeoutError],
    }

    CACHES = {
        'default': {
            'BACKEND': 'django_redis.cache.RedisCache',
            'LOCATION': REDIS_URL,
            'OPTIONS': {
                'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                'CONNECTION_POOL_KWARGS': {'max_connections': 50, **REDIS_POOL_KWARGS},
                # Degrade to a cache miss (return None) on transient Redis
                # failures like "Connection reset by peer" instead of 500ing.
                'IGNORE_EXCEPTIONS': True,
            }
        }
    }

    # Add PWA cache configuration
    CACHES['pwa_cache'] = {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': REDIS_URL,
        'KEY_PREFIX': 'pwa',
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'CONNECTION_POOL_KWARGS': REDIS_POOL_KWARGS,
            'IGNORE_EXCEPTIONS': True,
        }
    }

    # Still log the swallowed connection errors so Sentry/logs stay informed.
    DJANGO_REDIS_LOG_IGNORED_EXCEPTIONS = True
else:
    # Fallback to local memory cache if Redis not available
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'unique-snowflake',
        },
        'pwa_cache': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'pwa-cache',
        }
    }

# Rate limiting cache. With Redis the counters are shared by all gunicorn
# workers; per-process memory would multiply every limit by the worker count
# and forget it whenever a worker is recycled. If Redis is down the limiter
# fails open (IGNORE_EXCEPTIONS) — logins are down then anyway, since
# sessions live in Redis too.
if REDIS_URL:
    CACHES['rate_limiting'] = {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': REDIS_URL,
        'KEY_PREFIX': 'ratelimit',
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'CONNECTION_POOL_KWARGS': REDIS_POOL_KWARGS,
            'IGNORE_EXCEPTIONS': True,
        }
    }
else:
    CACHES['rate_limiting'] = {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'rate-limiting-cache',
    }

# Use Redis for sessions to reduce DB traffic (Redis is already running for Celery)
if REDIS_URL:
    SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
    SESSION_CACHE_ALIAS = 'default'

# ========================================
# Celery Settings
# ========================================

CELERY_BEAT_SCHEDULE = {
    'send-scheduled-newsletters': {
        'task': 'apps.newsletter.tasks.send_scheduled_newsletters',
        'schedule': crontab(minute='*/15'),  # Check every 15 minutes
    },
    # Onboarding email sequence E2-E6 (E1 is signal-triggered on registration)
    'send-onboarding-sequence-emails': {
        'task': 'apps.accounts.tasks.send_onboarding_sequence_emails',
        'schedule': crontab(hour=10, minute=0),  # Daily at 10 AM
    },
    # Re-engagement sequence R1-R3 for members inactive 21+ days
    'send-reengagement-emails': {
        'task': 'apps.accounts.tasks.send_reengagement_emails',
        'schedule': crontab(hour=10, minute=45),  # Daily at 10:45 AM
    },
    # Daily check-in reminders: hourly, each member handled at 5 PM in their
    # own time zone (CHECKIN_REMINDER_LOCAL_HOUR in apps/accounts/tasks.py).
    'send-checkin-reminders': {
        'task': 'apps.accounts.tasks.send_checkin_reminders',
        'schedule': crontab(minute=0),
    },
    # Anchor reaches out the morning after a hard check-in (10 AM local)
    'send-coach-followups': {
        'task': 'apps.accounts.tasks.send_coach_followups',
        'schedule': crontab(minute=15),
    },
    # Dry January: "starts tomorrow" (Dec 31) and "halfway" (Jan 15), 9 AM local.
    # Does nothing the rest of the year.
    'send-dry-january-emails': {
        'task': 'apps.accounts.tasks.send_dry_january_emails',
        'schedule': crontab(minute=20),
    },
    # Milestone-day emails for calculator visitors with no account (hourly;
    # each address is emailed from 9 AM its own time).
    'send-counter-milestone-emails': {
        'task': 'apps.accounts.tasks.send_counter_milestone_emails',
        'schedule': crontab(minute=25),
    },
    # Weekly digest - Sundays at 10 AM
    'send-weekly-digests': {
        'task': 'apps.accounts.tasks.send_weekly_digests',
        'schedule': crontab(hour=10, minute=30, day_of_week=0),  # Sunday 10:30 AM
    },
    # Meeting reminders - every 15 minutes for 30-min advance notice
    'send-meeting-reminders': {
        'task': 'apps.accounts.tasks.send_meeting_reminders',
        'schedule': crontab(minute='*/15'),  # Every 15 minutes
    },
    # Recovery Pal accountability nudges - daily at 2 PM UTC
    'send-pal-accountability-nudges': {
        'task': 'apps.accounts.tasks.send_pal_accountability_nudges',
        'schedule': crontab(hour=14, minute=0),  # Daily at 2 PM UTC
    },
    # Premium trial nudge - daily at 11 AM for users who joined 5+ days ago
    'send-premium-trial-nudge': {
        'task': 'apps.accounts.tasks.send_premium_trial_nudge',
        'schedule': crontab(hour=11, minute=0),  # Daily at 11 AM
    },
    # Trial-ending notification - daily at 10 AM for trials expiring tomorrow
    'send-trial-ending-notifications': {
        'task': 'apps.accounts.tasks.send_trial_ending_notifications',
        'schedule': crontab(hour=10, minute=0),  # Daily at 10 AM
    },
    # Guided program lesson reminders. Hourly; each member is handled at
    # 9 AM in their own time zone (resources/tasks.py).
    'send-program-reminders': {
        'task': 'resources.tasks.send_program_reminders',
        'schedule': crontab(minute=5),
    },
    # Opt-in guided audio reminders (morning intention, evening check-out,
    # sleep wind-down), each at the member's chosen local hour.
    'send-audio-reminders': {
        'task': 'resources.tasks.send_audio_reminders',
        'schedule': crontab(minute=10),
    },
    # Daily recovery thought — ensures a quote exists for today's feed
    'publish-daily-thought': {
        'task': 'apps.accounts.tasks.publish_daily_thought',
        'schedule': crontab(hour=6, minute=0),  # Daily at 6 AM UTC
    },
    # Reconcile blog push fan-outs dropped by Redis outages
    'retry-stuck-blog-push-fanouts': {
        'task': 'apps.blog.tasks.retry_stuck_blog_push_fanouts',
        'schedule': crontab(minute='*/15'),  # Every 15 minutes
    },
    # Daily blog digest — 7 AM UTC roundup of the last 24h of published posts
    'send-daily-blog-digest': {
        'task': 'apps.blog.tasks.send_daily_blog_digest',
        'schedule': crontab(hour=7, minute=0),
    },
    # Shop emails (Audit Priority #3)
    'send-weekly-shop-digest': {
        'task': 'apps.store.tasks.weekly_shop_digest_task',
        'schedule': crontab(hour=10, minute=0, day_of_week=5),  # Friday 10am UTC
    },
    'send-milestone-celebrations': {
        'task': 'apps.store.tasks.daily_milestone_celebration_task',
        'schedule': crontab(hour=9, minute=0),  # Daily 9am UTC
    },
    'send-supporter-inactivity-alerts': {
        'task': 'apps.accounts.tasks.send_supporter_inactivity_alerts',
        'schedule': crontab(hour=18, minute=0),  # Daily at 6 PM UTC (after the 5 PM check-in reminder)
    },
    # Court compliance: evening nudge for users behind their weekly meeting
    # requirement — 23:00 UTC ≈ 6-7 PM US Central/Eastern
    'send-court-meeting-reminders': {
        'task': 'apps.accounts.tasks.send_court_meeting_reminders',
        'schedule': crontab(hour=23, minute=0),
    },
    # Court compliance: auto-email last month's report to the PO (opt-in) —
    # 1st of the month, 14:00 UTC ≈ 9 AM ET
    'send-court-monthly-po-reports': {
        'task': 'apps.accounts.tasks.send_court_monthly_po_reports',
        'schedule': crontab(hour=14, minute=0, day_of_month=1),
    },
    'expire-ended-trials': {
        'task': 'apps.accounts.tasks.expire_ended_trials',
        'schedule': crontab(hour=9, minute=0),  # Daily at 9 AM, before the 10 AM email tasks
    },
    'gifted-premium-daily': {
        'task': 'apps.accounts.tasks.gifted_premium_daily',
        'schedule': crontab(hour=9, minute=5),  # Daily: week-before reminder, then expiry
    },
    'resync-apple-subscriptions': {
        'task': 'apps.accounts.tasks.resync_apple_subscriptions',
        'schedule': crontab(hour=9, minute=10),  # Daily: ended Apple periods -> ask RevenueCat
    },
    'send-winback-offers': {
        'task': 'apps.accounts.tasks.send_winback_offers',
        'schedule': crontab(hour=9, minute=30),  # Daily at 9:30 AM, after trials expire at 9
    },
    'sweep-stranded-keepsakes': {
        'task': 'apps.accounts.keepsakes.sweep_stranded_keepsakes',
        'schedule': crontab(minute='*/10'),  # re-queue paid keepsakes whose task was lost
    },
    'send-meeting-email-reminders': {
        'task': 'apps.support_services.reminders.send_meeting_email_reminders_task',
        'schedule': crontab(minute='*/15'),  # emails ~1h before confirmed meetings
    },
    'refresh-online-meetings': {
        'task': 'apps.support_services.tasks.refresh_online_meetings_task',
        'schedule': crontab(hour=4, minute=0, day_of_week=1),  # Weekly, Mondays 4 AM UTC
    },
    'send_facility_risk_digest': {
        'task': 'apps.accounts.tasks.send_facility_risk_digest',
        'schedule': crontab(hour=9, minute=0, day_of_week=1),  # Mondays 9 AM
    },
}

# Celery worker memory optimization (Railway cost reduction)
# Keep settings.LOGGING (stdout/stderr split, email masking) in the worker
# instead of Celery's own root handler, which writes everything to stderr.
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True  # Celery 5.3 default; silences its warning
CELERY_WORKER_MAX_TASKS_PER_CHILD = 50  # Restart worker after 50 tasks to reclaim memory
CELERY_WORKER_MAX_MEMORY_PER_CHILD = 200_000  # Kill child if it exceeds 200MB (kB)
CELERY_WORKER_CONCURRENCY = 1  # Only 1 worker process needed for this workload
CELERY_WORKER_PREFETCH_MULTIPLIER = 1  # Don't prefetch extra tasks
CELERY_TASK_RESULT_EXPIRES = 3600  # Expire results after 1 hour instead of default 24h

# ========================================
# API Keys and External Services
# ========================================

# Payment Processing
STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY', '')
STRIPE_PUBLISHABLE_KEY = os.environ.get('STRIPE_PUBLISHABLE_KEY', '')

# Founding-member offer (apps/accounts/founding_offer.py): % off the first
# year of annual Premium, for members who join by the end date. Web only.
FOUNDING_OFFER_ENDS = os.environ.get('FOUNDING_OFFER_ENDS', '2026-10-31')
FOUNDING_OFFER_PERCENT = os.environ.get('FOUNDING_OFFER_PERCENT', '40')
STRIPE_WEBHOOK_SECRET = os.environ.get('STRIPE_WEBHOOK_SECRET', '')

# Printify (medallion keepsakes, auto-fulfilled)
PRINTIFY_API_KEY = os.environ.get('PRINTIFY_API_KEY', '')
PRINTIFY_SHOP_ID = int(os.environ.get('PRINTIFY_SHOP_ID', '27555231'))  # "MyRecoveryPal" shop
PRINTIFY_WEBHOOK_SECRET = os.environ.get('PRINTIFY_WEBHOOK_SECRET', '')

# AI Recovery Coach
ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')

# iOS In-App Purchases (RevenueCat)
REVENUECAT_IOS_API_KEY = os.environ.get('REVENUECAT_IOS_API_KEY', '')
# Secret (sk_...) key for server-side checks of a member's entitlement
# (ios_subscription_sync, resync_apple_subscriptions). Falls back to the
# public iOS key when unset. Server only: never render it into a page.
REVENUECAT_SECRET_API_KEY = os.environ.get('REVENUECAT_SECRET_API_KEY', '')

# Push Notification Services
# Firebase Cloud Messaging (Android/Web)
# Download service account JSON from Firebase Console → Project Settings → Service Accounts
FIREBASE_CREDENTIALS_PATH = os.environ.get(
    'FIREBASE_CREDENTIALS_PATH',
    os.path.join(BASE_DIR, 'firebase-credentials.json')
)

# Apple Push Notification service (iOS)
# Create key in Apple Developer Portal → Certificates, Identifiers & Profiles → Keys
APNS_KEY_PATH = os.environ.get(
    'APNS_KEY_PATH',
    os.path.join(BASE_DIR, 'apns-auth-key.p8')
)
APNS_KEY_ID = os.environ.get('APNS_KEY_ID', '')
APNS_TEAM_ID = os.environ.get('APNS_TEAM_ID', '')
APNS_TOPIC = os.environ.get('APNS_TOPIC', 'com.myrecoverypal.app')
APNS_USE_SANDBOX = os.environ.get('APNS_USE_SANDBOX', 'true').lower() == 'true' if DEBUG else False

# ========================================
# Django REST Framework Configuration
# ========================================

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.BasicAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticatedOrReadOnly',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
        'rest_framework.renderers.BrowsableAPIRenderer',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,

    # Mobile app optimizations
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle'
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '100/hour',
        'user': '1000/hour'
    }
}

# ========================================
# Logging Configuration
# ========================================

# Routine records go to stdout and ERROR+ to stderr: Railway labels every
# stderr line "error", which made the celery-worker log look all red.
# RedactingFormatter masks email addresses (r***@gmail.com) in every line.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'below_error': {'()': 'recovery_hub.logging_utils.BelowErrorFilter'},
    },
    'formatters': {
        'verbose': {
            '()': 'recovery_hub.logging_utils.RedactingFormatter',
            'format': '{levelname} {asctime} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'stdout': {
            'class': 'logging.StreamHandler',
            'stream': 'ext://sys.stdout',
            'formatter': 'verbose',
            'filters': ['below_error'],
        },
        'stderr': {
            'class': 'logging.StreamHandler',
            'stream': 'ext://sys.stderr',
            'formatter': 'verbose',
            'level': 'ERROR',
        },
        'file': {
            'class': 'logging.FileHandler',
            'filename': BASE_DIR / 'logs' / 'django.log',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['stdout', 'stderr'],
        'level': 'INFO' if not DEBUG else 'DEBUG',
    },
    'loggers': {
        'django': {
            'handlers': ['stdout', 'stderr', 'file'] if os.path.exists(BASE_DIR / 'logs') else ['stdout', 'stderr'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# Create logs directory if it doesn't exist
if not os.path.exists(BASE_DIR / 'logs'):
    os.makedirs(BASE_DIR / 'logs', exist_ok=True)
