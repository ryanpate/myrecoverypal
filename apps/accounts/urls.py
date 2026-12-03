# Replace your entire apps/accounts/urls.py file with this:

from django.urls import path
from django.contrib.auth import views as auth_views
from django.views.generic import RedirectView
from . import views
from .forms import LoginForm, ResendPasswordResetForm
from . import payment_views
from . import counter_emails, dry_january
from apps.accounts.court_views import (
    court_dashboard, court_profile,
    court_attendance_list, court_attendance_create, court_attendance_edit, court_attendance_delete,
    court_report_list, court_report_generate, court_report_download,
    court_report_email, court_report_success, court_attendance_chair, court_chair_confirm,
)
from apps.accounts import supporter_views
from apps.accounts import plan_views
from apps.accounts import medallion_pack_views
from apps.accounts import keepsake_views
from .facility_views import (
    facility_join, facility_leave, facility_dashboard, facility_roster,
    facility_member_detail, facility_generate_invite, facility_revoke_member,
)
from .facility_signup_views import facility_signup, facility_verify_email

app_name = 'accounts'

urlpatterns = [
    # Authentication
    path('register/', views.register_view, name='register'),
    path('onboarding/', views.onboarding_view, name='onboarding'),
    path('onboarding/skip/', views.skip_onboarding, name='skip_onboarding'),
    path('welcome/', views.welcome_view, name='welcome'),
    path('setup/dismiss/', views.setup_dismiss, name='setup_dismiss'),
    path('setup/<str:key>/', views.setup_item_view, name='setup_item'),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html', authentication_form=LoginForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='core:index'), name='logout'),

    # Password reset
    path('password-reset/',
         auth_views.PasswordResetView.as_view(
             template_name='registration/password_reset.html',
             # NOTE: these must NOT live under templates/registration/.
             # django.contrib.admin ships its own registration/password_reset_email.html
             # and precedes apps.accounts in INSTALLED_APPS, so with APP_DIRS=True it
             # shadows ours. Its copy reverses the un-namespaced 'password_reset_confirm',
             # which this project only registers as 'accounts:password_reset_confirm'
             # -> NoReverseMatch on every reset request (Sentry PYTHON-DJANGO-1G).
             email_template_name='emails/password_reset_email.txt',
             html_email_template_name='emails/password_reset_email.html',
             # Routes the email through email_service.send_email() (Resend
             # HTTP) instead of Django's SMTP backend, which is what every
             # other email in the project uses. See Sentry PYTHON-DJANGO-50.
             form_class=ResendPasswordResetForm,
             success_url='/accounts/password-reset/done/'),
         name='password_reset'),
    path('password-reset/done/',
         auth_views.PasswordResetDoneView.as_view(
             template_name='registration/password_reset_done.html'),
         name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/',
         auth_views.PasswordResetConfirmView.as_view(
             template_name='registration/password_reset_confirm.html',
             success_url='/accounts/password-reset-complete/'),
         name='password_reset_confirm'),
    path('password-reset-complete/',
         auth_views.PasswordResetCompleteView.as_view(
             template_name='registration/password_reset_complete.html'),
         name='password_reset_complete'),

    # User dashboard and profile
    path('', RedirectView.as_view(pattern_name='accounts:progress'), name='hybrid_landing'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('profile/<str:username>/', views.ProfileView.as_view(), name='profile'),
    path('edit-profile/', views.edit_profile_view, name='edit_profile'),
    path('delete-account/', views.delete_account, name='delete_account'),
    path('invite-friends/', views.invite_friends_view, name='invite_friends'),
    path('invite-friends/send-email/', views.send_invite_email_view, name='send_invite_email'),

    # Milestones
    path('milestones/', views.MilestoneListView.as_view(), name='milestones'),
    path('milestones/add/', views.MilestoneCreateView.as_view(), name='add_milestone'),

    # Community
    #path('community/', views.CommunityView.as_view(), name='community'),
    path('community/', views.EnhancedCommunityView.as_view(), name='community'),
    path('community/suggested/', views.suggested_users, name='community_suggested'),


    # Messages
    path('messages/', views.MessageListView.as_view(), name='messages'),
    path('messages/<int:message_id>/delete/', views.delete_message_view, name='delete_message'),
    path('messages/<int:message_id>/report/', views.report_message_view, name='report_message'),
    path('send-message/<str:username>/', views.send_message_view, name='send_message'),
    
    # Activity Feed URLs
    path('daily-checkin/', views.daily_checkin_view, name='daily_checkin'),
    path('quick-checkin/', views.quick_checkin, name='quick_checkin'),
    path('pledge-today/', views.pledge_today, name='pledge_today'),
    path('dry-january/join/', dry_january.join, name='dry_january_join'),
    path('counter-email/', counter_emails.signup, name='counter_email_signup'),
    path('counter-email/<str:token>/confirm/', counter_emails.confirm, name='counter_email_confirm'),
    path('counter-email/<str:token>/stop/', counter_emails.stop, name='counter_email_stop'),
    path('pledge/update/', views.update_pledge, name='update_pledge'),
    path('pledge/share-feed/', views.share_pledge_to_feed, name='share_pledge_to_feed'),
    path('set-timezone/', views.set_timezone, name='set_timezone'),
    path('set-sobriety-date/', views.set_sobriety_date, name='set_sobriety_date'),
    path('checkin-status/', views.get_checkin_status, name='checkin_status'),
    path('checkin/done/', views.checkin_confirmation, name='checkin_confirmation'),
    path('progress/', views.progress_view, name='progress'),
    path('like-activity/<int:activity_id>/', views.like_activity, name='like_activity'),
    path('comment-on-activity/<int:activity_id>/', views.comment_on_activity, name='comment_on_activity'),

    # Social Feed URLs (MyRecoveryCircle)
    path('social-feed/', views.social_feed_view, name='social_feed'),
    path('social-feed/posts/', views.social_feed_posts_api, name='social_feed_posts_api'),
    path('api/link-preview/', views.link_preview_api, name='link_preview_api'),
    path('social-feed/create/', views.create_social_post, name='create_social_post'),
    path('social-feed/post/<int:post_id>/like/', views.like_social_post, name='like_social_post'),
    path('social-feed/post/<int:post_id>/react/', views.react_to_post, name='react_to_post'),
    path('social-feed/post/<int:post_id>/comment/', views.comment_social_post, name='comment_social_post'),
    path('social-feed/post/<int:post_id>/delete/', views.delete_social_post, name='delete_social_post'),
    path('social-feed/post/<int:post_id>/edit/', views.edit_social_post, name='edit_social_post'),
    path('social-feed/post/<int:post_id>/reschedule/', views.reschedule_social_post, name='reschedule_social_post'),
    path('social-feed/comment/<int:comment_id>/like/', views.like_comment, name='like_comment'),
    path('social-feed/comment/<int:comment_id>/reply/', views.reply_to_comment, name='reply_to_comment'),
    path('social-feed/comment/<int:comment_id>/edit/', views.edit_comment, name='edit_comment'),
    path('social-feed/comment/<int:comment_id>/delete/', views.delete_comment, name='delete_comment'),

    # Follow/Following System
    path('follow/<str:username>/', views.follow_user, name='follow_user'),
    path('users/<str:username>/followers/', views.followers_list, name='followers_list'),
    path('users/<str:username>/following/', views.following_list, name='following_list'),
    path('suggested-users/', views.suggested_users, name='suggested_users'),

    # Sponsor Relationships
    path('sponsors/', views.sponsor_dashboard, name='sponsor_dashboard'),
    path('sponsors/request/<str:username>/', views.request_sponsor, name='request_sponsor'),
    path('sponsors/respond/<int:relationship_id>/', views.respond_sponsor_request, name='respond_sponsor_request'),

    # Recovery Pal System
    path('pals/', views.pal_dashboard, name='pal_dashboard'),
    path('pals/request/<str:username>/',
         views.request_pal, name='request_pal'),
    path('pals/respond/<int:pal_id>/',
         views.respond_pal_request, name='respond_pal_request'),

    # Recovery Groups
    path('groups/', views.RecoveryGroupListView.as_view(), name='groups_list'),
    path('groups/create/', views.create_group, name='create_group'),
    path('groups/<int:pk>/', views.RecoveryGroupDetailView.as_view(), name='group_detail'),
    path('groups/my-groups/', views.my_groups, name='my_groups'),
    path('groups/<int:group_id>/join/', views.join_group, name='join_group'),
    path('groups/<int:group_id>/leave/', views.leave_group, name='leave_group'),
    path('groups/<int:group_id>/post/', views.create_group_post, name='create_group_post'),
    path('groups/<int:group_id>/edit/', views.edit_group, name='edit_group'),
    path('groups/<int:group_id>/approve/<int:user_id>/', views.approve_member, name='approve_member'),
    path('groups/<int:group_id>/reject/<int:user_id>/', views.reject_member, name='reject_member'),
    path('groups/<int:group_id>/post/<int:post_id>/comment/', views.comment_group_post, name='comment_group_post'),
    path('groups/<int:group_id>/post/<int:post_id>/like/', views.like_group_post, name='like_group_post'),
    path('groups/<int:group_id>/post/<int:post_id>/pin/', views.pin_group_post, name='pin_group_post'),
    path('groups/<int:group_id>/post/<int:post_id>/delete/', views.delete_group_post, name='delete_group_post'),
    path('groups/<int:group_id>/post/<int:post_id>/edit/', views.edit_group_post, name='edit_group_post'),
    path('groups/<int:group_id>/transfer/', views.transfer_group_ownership, name='transfer_group_ownership'),
    path('groups/<int:group_id>/members-for-transfer/', views.get_group_members_for_transfer, name='get_group_members_for_transfer'),
    path('groups/<int:group_id>/archive/', views.archive_group, name='archive_group'),
    path('groups/<int:group_id>/invite/', views.generate_group_invite, name='generate_group_invite'),
    path('groups/<int:group_id>/join-invite/<str:invite_code>/', views.join_group_via_invite, name='join_group_via_invite'),

    # Challenge System URLs
    path('challenges/', views.challenges_home, name='challenges_home'),
    path('challenges/create/', views.create_challenge, name='create_challenge'),
    path('challenges/create/<int:group_id>/',
         views.create_challenge, name='create_group_challenge'),
    path('challenges/<int:challenge_id>/',
         views.challenge_detail, name='challenge_detail'),
    path('challenges/<int:challenge_id>/join/',
         views.join_challenge, name='join_challenge'),
    path('challenges/<int:challenge_id>/leave/',
         views.leave_challenge, name='leave_challenge'),
    path('challenges/<int:challenge_id>/check-in/',
         views.challenge_check_in, name='challenge_check_in'),
    path('challenges/<int:challenge_id>/feed/',
         views.challenge_feed, name='challenge_feed'),
    path('challenges/<int:challenge_id>/pal/<int:user_id>/',
         views.request_challenge_pal, name='request_challenge_pal'),
    path('my-challenges/', views.my_challenges, name='my_challenges'),
    
    # AJAX endpoints for challenge interactions
    path('ajax/challenge-comment/<int:check_in_id>/',
         views.add_challenge_comment, name='add_challenge_comment'),
    path('ajax/encourage/<int:check_in_id>/',
         views.give_encouragement, name='give_encouragement'),
    path('challenges/<int:challenge_id>/checkin/<int:checkin_id>/delete/',
         views.delete_challenge_checkin, name='delete_challenge_checkin'),
    path('challenges/<int:challenge_id>/checkin/<int:checkin_id>/edit/',
         views.edit_challenge_checkin, name='edit_challenge_checkin'),

    # Add these notification URLs
    path('notifications/', views.notifications_page, name='notifications'),
    path('api/notifications/', views.notifications_api, name='notifications_api'),
    path('api/notifications/unread-count/',
         views.unread_count_api, name='unread_count_api'),
    path('api/notifications/<int:notification_id>/read/',
         views.mark_notification_read, name='mark_notification_read'),
    path('api/notifications/mark-all-read/',
         views.mark_all_notifications_read, name='mark_all_notifications_read'),
    path('api/update-last-seen/', views.update_last_seen, name='update_last_seen'),

    # Push notification device token endpoints
    path('api/device-token/register/',
         views.register_device_token, name='register_device_token'),
    path('api/device-token/unregister/',
         views.unregister_device_token, name='unregister_device_token'),

    path('request-access/', views.request_access_view, name='request_access'),
    path('admin/approve-waitlist/<int:request_id>/',
         views.admin_approve_waitlist, name='admin_approve_waitlist'),

    # Payment and Subscription URLs
    path('pricing/', payment_views.pricing, name='pricing'),
    path('checkout/create-session/', payment_views.create_checkout_session, name='create_checkout_session'),
    path('keep-premium/', payment_views.keep_premium, name='keep_premium'),
    path('winback/', payment_views.winback, name='winback'),
    path('founding/', payment_views.founding_offer, name='founding_offer'),
    path('payment/success/', payment_views.payment_success, name='payment_success'),
    path('payment/canceled/', payment_views.payment_canceled, name='payment_canceled'),
    path('subscription/', payment_views.subscription_management, name='subscription_management'),
    path('subscription/cancel/', payment_views.cancel_subscription, name='cancel_subscription'),
    path('subscription/reactivate/', payment_views.reactivate_subscription, name='reactivate_subscription'),
    path('subscription/change-plan/', payment_views.change_plan, name='change_plan'),
    path('subscription/portal/', payment_views.create_customer_portal_session, name='customer_portal'),
    path('webhook/stripe/', payment_views.stripe_webhook, name='stripe_webhook'),
    path('api/ios-subscription/sync/', payment_views.ios_subscription_sync, name='ios_subscription_sync'),

    # Admin utilities
    path('admin/fix-avatar-urls/', views.fix_avatar_urls_view, name='fix_avatar_urls'),
    path('admin/setup-review-account/', views.setup_review_account_view, name='setup_review_account'),

    # AI Recovery Coach
    path('recovery-coach/', views.recovery_coach, name='recovery_coach'),
    path('recovery-coach/send/', views.coach_send_message, name='coach_send_message'),
    path('recovery-coach/new/', views.coach_new_session, name='coach_new_session'),
    path('recovery-coach/session/<int:session_id>/', views.coach_load_session, name='coach_load_session'),
    path('recovery-coach/from-checkin/<int:checkin_id>/',
         views.coach_start_from_checkin, name='coach_start_from_checkin'),
    path('recovery-coach/checkin/<int:checkin_id>/open/',
         views.coach_open_from_checkin, name='coach_open_from_checkin'),
    path('recovery-coach/sos/', views.coach_start_sos, name='coach_start_sos'),

    # Sponsor invite
    path('invite/sponsor/', views.create_sponsor_invite, name='create_sponsor_invite'),

    # Milestone badges
    path('milestone-image/<int:days>/', views.milestone_image_view, name='milestone_image'),
    path('milestone/<int:days>/', views.milestone_share_view, name='milestone_share'),
    path('milestone-badge/', views.milestone_badge_creator, name='milestone_badge_creator'),
    path('milestone-badge/share-to-feed/', views.share_milestone_to_feed, name='share_milestone_to_feed'),
    path('milestone-badge/save/', views.save_badge, name='save_badge'),
    path('my-medallions/', views.my_medallions, name='my_medallions'),
    path('my-medallions/<int:badge_id>/delete/', views.delete_saved_badge, name='delete_saved_badge'),
    # HD Medallion Pack (one-time $4.99; included with Premium)
    path('medallion-pack/checkout/', medallion_pack_views.medallion_pack_checkout, name='medallion_pack_checkout'),
    path('medallion-pack/success/', medallion_pack_views.medallion_pack_success, name='medallion_pack_success'),
    path('medallion-pack/<str:token>/', medallion_pack_views.medallion_pack, name='medallion_pack'),
    path('medallion-pack/<str:token>/<str:fmt>/', medallion_pack_views.medallion_pack_file, name='medallion_pack_file'),
    # Printify keepsakes (mug, sticker) — auto-fulfilled
    path('keepsake/checkout/', keepsake_views.keepsake_checkout, name='keepsake_checkout'),
    path('keepsake/success/', keepsake_views.keepsake_success, name='keepsake_success'),
    path('keepsake/webhook/printify/', keepsake_views.printify_webhook, name='printify_webhook'),
    path('keepsake/<str:token>/', keepsake_views.keepsake_order, name='keepsake_order'),
    path('keepsake/<str:token>/print.png', keepsake_views.keepsake_print_file, name='keepsake_print_file'),

    # Relapse / slip tracking
    path('log-slip/', views.log_slip_view, name='log_slip'),

    # Court Compliance
    path('court/', court_dashboard, name='court_dashboard'),
    path('court/profile/', court_profile, name='court_profile'),
    path('court/attendance/', court_attendance_list, name='court_attendance_list'),
    path('court/attendance/new/', court_attendance_create, name='court_attendance_create'),
    path('court/attendance/<int:attendance_id>/edit/', court_attendance_edit, name='court_attendance_edit'),
    path('court/attendance/<int:attendance_id>/delete/', court_attendance_delete, name='court_attendance_delete'),
    path('court/reports/', court_report_list, name='court_report_list'),
    path('court/reports/generate/', court_report_generate, name='court_report_generate'),
    path('court/reports/<int:report_id>/download/', court_report_download, name='court_report_download'),
    path('court/reports/<int:report_id>/email/', court_report_email, name='court_report_email'),
    path('court/reports/success/', court_report_success, name='court_report_success'),
    path('court/attendance/<int:attendance_id>/chair/', court_attendance_chair, name='court_attendance_chair'),
    path('court/confirm/<str:token>/', court_chair_confirm, name='court_chair_confirm'),

    # Relapse prevention plan
    path('plan/', plan_views.relapse_plan_view, name='relapse_plan'),
    path('plan/pdf/', plan_views.relapse_plan_pdf_view, name='relapse_plan_pdf'),

    # Supporter
    path('supporter/renew/', supporter_views.supporter_renew, name='supporter_renew'),
    path('supporter/manage/', supporter_views.manage_links, name='supporter_manage'),
    path('supporter/invite/', supporter_views.supporter_invite, name='supporter_invite'),
    path('supporter/invite-loved-one/', supporter_views.supporter_invite_member, name='supporter_invite_member'),
    path('supporter/join/<str:token>/', supporter_views.supporter_member_accept, name='supporter_member_accept'),
    path('supporter/<int:link_id>/preset/', supporter_views.supporter_set_preset, name='supporter_set_preset'),
    path('supporter/<int:link_id>/revoke/', supporter_views.supporter_revoke, name='supporter_revoke'),
    path('supporter/<int:link_id>/encourage/', supporter_views.supporter_encourage, name='supporter_encourage'),
    path('supporter/accept/<str:token>/', supporter_views.supporter_accept, name='supporter_accept'),
    path('supporter/<int:link_id>/consent/', supporter_views.supporter_consent, name='supporter_consent'),
    path('supporter/<int:link_id>/', supporter_views.supporter_dashboard, name='supporter_dashboard'),
    path('supporter/request-support/', supporter_views.request_support, name='supporter_request_support'),

    # Facility self-serve signup
    path('facility/signup/', facility_signup, name='facility_signup'),
    path('facility/verify/<str:token>/', facility_verify_email, name='facility_verify_email'),

    # Facility enrollment (client-facing)
    path('facility/join/<str:code>/', facility_join, name='facility_join'),
    path('facility/leave/<int:membership_id>/', facility_leave, name='facility_leave'),

    # Facility staff dashboard
    path('facility/', facility_dashboard, name='facility_dashboard'),
    path('facility/roster/', facility_roster, name='facility_roster'),
    path('facility/invite/new/', facility_generate_invite, name='facility_generate_invite'),
    path('facility/member/<int:membership_id>/', facility_member_detail, name='facility_member'),
    path('facility/member/<int:membership_id>/revoke/', facility_revoke_member, name='facility_revoke_member'),
]
