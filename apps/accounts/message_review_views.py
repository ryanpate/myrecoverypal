"""Staff review queue for held and reported direct messages (/admin/dashboard/messages/)."""
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts import message_safety
from apps.accounts.models import (
    MessageModerationLog, MessageReport, MessagingSuspension, SupportMessage,
)


@staff_member_required
def message_review(request):
    held = (SupportMessage.objects.filter(status=SupportMessage.STATUS_HELD)
            .select_related('sender', 'recipient').order_by('-scam_score', '-created_at'))
    reports = (MessageReport.objects.filter(status=MessageReport.STATUS_OPEN)
               .select_related('message', 'reporter', 'sender'))
    suspensions = MessagingSuspension.objects.active().select_related('user')
    log = (MessageModerationLog.objects
           .select_related('moderator', 'target_user')[:50])
    return render(request, 'admin/message_review.html', {
        'held': held,
        'reports': reports,
        'suspensions': suspensions,
        'log': log,
        'now': timezone.now(),
    })


@staff_member_required
@require_POST
def message_review_action(request, message_id, action):
    message = get_object_or_404(SupportMessage, pk=message_id, status=SupportMessage.STATUS_HELD)
    if action == 'approve':
        message_safety.approve(message, request.user)
        messages.success(request, f'Delivered message from {message.sender.username}.')
    elif action == 'reject':
        message_safety.reject(message, request.user)
        messages.success(request, f'Rejected message from {message.sender.username}.')
    elif action == 'reject_ban':
        if not message_safety.can_ban(request.user, message.sender):
            messages.error(request, "You don't have permission to deactivate this account.")
            return redirect('admin_message_review')
        message_safety.reject_and_ban(message, request.user)
        messages.success(request, f'Rejected and deactivated {message.sender.username}.')
    else:
        messages.error(request, 'Unknown action.')
    return redirect('admin_message_review')


@staff_member_required
@require_POST
def report_action(request, report_id, action):
    report = get_object_or_404(MessageReport, pk=report_id, status=MessageReport.STATUS_OPEN)
    message = report.message
    if action == 'dismiss':
        report.status = MessageReport.STATUS_DISMISSED
        MessageModerationLog.objects.create(
            action='dismiss_report', moderator=request.user, message=message,
            target_user=report.sender)
    elif action == 'reject' and message is not None:
        message_safety.reject(message, request.user)
        report.status = MessageReport.STATUS_ACTIONED
    elif action == 'reject_ban' and report.sender is not None:
        if not message_safety.can_ban(request.user, report.sender):
            messages.error(request, "You don't have permission to deactivate this account.")
            return redirect('admin_message_review')
        message_safety.reject_and_ban(message, request.user, sender=report.sender)
        report.status = MessageReport.STATUS_ACTIONED
    else:
        messages.error(request, 'That action is not available for this report.')
        return redirect('admin_message_review')
    report.resolved_at = timezone.now()
    report.save(update_fields=['status', 'resolved_at'])
    messages.success(request, 'Report updated.')
    return redirect('admin_message_review')


@staff_member_required
@require_POST
def lift_suspension(request, suspension_id):
    suspension = get_object_or_404(MessagingSuspension.objects.active(), pk=suspension_id)
    message_safety.lift_suspensions(suspension.user, request.user)
    messages.success(request, f'{suspension.user.username} can send messages again.')
    return redirect('admin_message_review')
