"""
Email notification service for IdeaHub.

Sends transactional emails via the Microsoft Graph Mail.Send API.
All failures are logged and swallowed so they never block the main
request path — idea submission succeeds even if the email fails.

Required configuration:
  GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET, GRAPH_TENANT_ID  — Graph app credentials
  GRAPH_MAIL_SENDER                                       — From mailbox (licensed Exchange)
  FRONTEND_URL                                            — used to build the review link

Required Graph app permission: Mail.Send
"""

from typing import TYPE_CHECKING

import structlog

from app.core.config import settings
from app.integrations.graph_client import graph_client

if TYPE_CHECKING:
    from app.models.category import CommitteePerson

logger = structlog.get_logger(__name__)


def _idea_submitted_html(
    manager_name: str,
    submitter_name: str,
    submitter_email: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    review_url: str,
) -> str:
    title_row = (
        f"<tr><td style='{_LABEL}'> Idea Title</td>"
        f"<td style='{_VALUE}'>{_esc(idea_title)}</td></tr>"
        if idea_title else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"/></head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:8px;overflow:hidden;
                    box-shadow:0 1px 4px rgba(0,0,0,.12);">

        <!-- Header -->
        <tr>
          <td style="background:#FBF8F9;padding:24px 32px;border-top:4px solid #A97388;">
            <span style="color:#76505F;font-size:20px;font-weight:700;
                         letter-spacing:.5px;">&#128161; IdeaHub</span>
          </td>
        </tr>

        <!-- Body -->
        <tr><td style="padding:32px;">
          <p style="margin:0 0 8px;font-size:15px;color:#333;">
            Hi <strong>{_esc(manager_name)}</strong>,
          </p>
          <p style="margin:0 0 24px;font-size:15px;color:#555;line-height:1.6;">
            <strong>{_esc(submitter_name)}</strong>
            ({_esc(submitter_email)}) has submitted a new idea that is
            awaiting your review and approval.
          </p>

          <!-- Idea details table -->
          <table width="100%" cellpadding="0" cellspacing="0"
                 style="border:1px solid #e5e7eb;border-radius:6px;
                        border-collapse:collapse;font-size:14px;">
            <tr style="background:#f9fafb;">
              <td colspan="2" style="padding:10px 16px;font-weight:700;
                                     color:#111;border-bottom:1px solid #e5e7eb;">
                Idea Details &nbsp;
                <span style="font-weight:400;color:#6b7280;">
                  {_esc(submission_number)}
                </span>
              </td>
            </tr>
            <tr>
              <td style="{_LABEL}">Category</td>
              <td style="{_VALUE}">{_esc(category)}</td>
            </tr>
            {title_row}
            <tr>
              <td style="{_LABEL}">Problem Statement</td>
              <td style="{_VALUE}">{_esc(problem)}</td>
            </tr>
            <tr style="border-top:1px solid #e5e7eb;">
              <td style="{_LABEL}">Proposed Solution</td>
              <td style="{_VALUE}">{_esc(idea_description)}</td>
            </tr>
          </table>

          <!-- CTA button -->
          <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:32px;">
            <tr><td align="center">
              <a href="{review_url}"
                 style="display:inline-block;padding:12px 32px;
                        border:1px solid #7c5363;;color:#A97388;
                        font-size:15px;font-weight:600;
                        text-decoration:none;border-radius:6px;
                        letter-spacing:.3px;">
                Review &amp; Approve Idea &#8594;
              </a>
            </td></tr>
          </table>

          <p style="margin:24px 0 0;font-size:13px;color:#9ca3af;text-align:center;">
            Or copy this link into your browser:<br/>
            <a href="{review_url}" style="color:#6b7280;">{review_url}</a>
          </p>
        </td></tr>

        <!-- Footer -->
        <tr>
          <td style="background:#FBF8F9;padding:16px 32px;
                     border-top:1px solid #A97388;
                     font-size:12px;color:#9ca3af;text-align:center;">
            This is an automated message from IdeaHub. Please do not reply.
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


_LABEL = "padding:10px 16px;color:#6b7280;font-weight:600;width:170px;vertical-align:top;border-top:1px solid #e5e7eb;"
_VALUE = "padding:10px 16px;color:#111;vertical-align:top;border-top:1px solid #e5e7eb;"


def _esc(text: str | None) -> str:
    """Minimal HTML escaping for user-supplied strings."""
    if not text:
        return ""
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
    )


def _manager_approved_html(
    lead_name: str,
    submitter_name: str,
    submitter_email: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    manager_name: str,
    reviewer_comment: str,
    review_url: str,
) -> str:
    title_row = (
        f"<tr><td style='{_LABEL}'>Idea Title</td>"
        f"<td style='{_VALUE}'>{_esc(idea_title)}</td></tr>"
        if idea_title else ""
    )
    comment_row = (
        f"<tr><td style='{_LABEL}'>Manager's Comment</td>"
        f"<td style='{_VALUE}'>{_esc(reviewer_comment)}</td></tr>"
        if reviewer_comment else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"/></head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:32px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:8px;overflow:hidden;
                    box-shadow:0 1px 4px rgba(0,0,0,.12);">

        <!-- Header -->
        <tr>
          <td style="background:#FBF8F9;padding:24px 32px;border-top:4px solid #A97388;">
            <span style="color:#76505F;font-size:20px;font-weight:700;
                         letter-spacing:.5px;">&#128161; IdeaHub</span>
          </td>
        </tr>

        <!-- Body -->
        <tr><td style="padding:32px;">
          <p style="margin:0 0 8px;font-size:15px;color:#333;">
            Hi <strong>{_esc(lead_name)}</strong>,
          </p>
          <p style="margin:0 0 24px;font-size:15px;color:#555;line-height:1.6;">
            <strong>{_esc(manager_name)}</strong> has approved an idea submitted by
            <strong>{_esc(submitter_name)}</strong> ({_esc(submitter_email)}).
            It is now ready for committee review.
          </p>

          <!-- Idea details table -->
          <table width="100%" cellpadding="0" cellspacing="0"
                 style="border:1px solid #e5e7eb;border-radius:6px;
                        border-collapse:collapse;font-size:14px;">
            <tr style="background:#f9fafb;">
              <td colspan="2" style="padding:10px 16px;font-weight:700;
                                     color:#111;border-bottom:1px solid #e5e7eb;">
                Idea Details &nbsp;
                <span style="font-weight:400;color:#6b7280;">
                  {_esc(submission_number)}
                </span>
              </td>
            </tr>
            <tr>
              <td style="{_LABEL}">Category</td>
              <td style="{_VALUE}">{_esc(category)}</td>
            </tr>
            {title_row}
            <tr>
              <td style="{_LABEL}">Problem Statement</td>
              <td style="{_VALUE}">{_esc(problem)}</td>
            </tr>
            <tr style="border-top:1px solid #e5e7eb;">
              <td style="{_LABEL}">Proposed Solution</td>
              <td style="{_VALUE}">{_esc(idea_description)}</td>
            </tr>
            <tr style="border-top:1px solid #e5e7eb;">
              <td style="{_LABEL}">Approved By</td>
              <td style="{_VALUE}">{_esc(manager_name)}</td>
            </tr>
            {comment_row}
          </table>

          <!-- CTA button -->
          <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:32px;">
            <tr><td align="center">
              <a href="{review_url}"
                 style="display:inline-block;padding:12px 32px;
                        border:1px solid #7c5363;color:#A97388;
                        font-size:15px;font-weight:600;
                        text-decoration:none;border-radius:6px;
                        letter-spacing:.3px;">
                Review Idea as Committee &#8594;
              </a>
            </td></tr>
          </table>

          <p style="margin:24px 0 0;font-size:13px;color:#9ca3af;text-align:center;">
            Or copy this link into your browser:<br/>
            <a href="{review_url}" style="color:#6b7280;">{review_url}</a>
          </p>
        </td></tr>

        <!-- Footer -->
        <tr>
          <td style="background:#FBF8F9;padding:16px 32px;
                     border-top:1px solid #A97388;
                     font-size:12px;color:#9ca3af;text-align:center;">
            This is an automated message from IdeaHub. Please do not reply.
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


async def notify_committee_lead_of_approval(
    *,
    category: str,
    submitter_name: str,
    submitter_email: str,
    submission_number: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    manager_name: str,
    reviewer_comment: str,
) -> None:
    """
    Send the category committee lead an email when a manager approves an idea.

    Looks up the committee lead from the CategoryCommittee collection.
    Silently logs and returns on any failure so the approval is never blocked.
    """
    if not settings.GRAPH_CLIENT_ID or not settings.GRAPH_MAIL_SENDER:
        logger.debug(
            "notification.skipped",
            reason="Graph credentials or GRAPH_MAIL_SENDER not configured",
        )
        return

    from app.models.category_committee import CategoryCommittee

    try:
        committee = await CategoryCommittee.find_one(
            CategoryCommittee.category_name == category
        )
        if not committee or not committee.committee_lead:
            logger.debug(
                "notification.skipped",
                reason="no committee lead for category",
                category=category,
            )
            return

        lead = committee.committee_lead
        review_url = f"{settings.FRONTEND_URL}/review?mode=management"

        html = _manager_approved_html(
            lead_name=lead.name,
            submitter_name=submitter_name,
            submitter_email=submitter_email,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            problem=problem,
            idea_description=idea_description,
            manager_name=manager_name,
            reviewer_comment=reviewer_comment,
            review_url=review_url,
        )

        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=lead.email,
            to_name=lead.name,
            subject=f"Manager Approved an Idea for Committee Review — {submission_number}",
            html_body=html,
        )

        logger.info(
            "notification.sent",
            submission_number=submission_number,
            committee_lead_email=lead.email,
            category=category,
        )

    except Exception as exc:
        logger.warning(
            "notification.failed",
            submission_number=submission_number,
            category=category,
            error=str(exc),
        )


async def notify_manager_of_new_idea(
    *,
    submitter_id: str,
    submitter_name: str,
    submitter_email: str,
    manager_email: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
) -> None:
    """
    Send the manager a notification email when a new idea is submitted.

    Resolves the manager's display name from Graph (falls back to email).
    Silently logs and returns on any failure so submission is never blocked.
    """
    if not settings.GRAPH_CLIENT_ID or not settings.GRAPH_MAIL_SENDER:
        logger.debug(
            "notification.skipped",
            reason="Graph credentials or GRAPH_MAIL_SENDER not configured",
        )
        return

    if not manager_email:
        logger.debug("notification.skipped", reason="manager email unknown", submitter=submitter_email)
        return

    try:
        # Try to get the manager's display name from Graph
        manager_info = await graph_client.get_user_manager(submitter_id)
        manager_name = manager_info["name"] if manager_info else manager_email

        review_url = f"{settings.FRONTEND_URL}/review?mode=manager"

        html = _idea_submitted_html(
            manager_name=manager_name,
            submitter_name=submitter_name,
            submitter_email=submitter_email,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            problem=problem,
            idea_description=idea_description,
            review_url=review_url,
        )

        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=manager_email,
            to_name=manager_name,
            subject=f"New Idea Submitted for Your Review — {submission_number}",
            html_body=html,
        )

        logger.info(
            "notification.sent",
            submission_number=submission_number,
            manager_email=manager_email,
        )

    except Exception as exc:
        logger.warning(
            "notification.failed",
            submission_number=submission_number,
            manager_email=manager_email,
            error=str(exc),
        )


def _pending_assignment_html(
    recipient_name: str,
    submitter_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    pending_url: str,
) -> str:
    title_row = (
        f"<tr><td style='{_LABEL}'>Idea Title</td>"
        f"<td style='{_VALUE}'>{_esc(idea_title)}</td></tr>"
        if idea_title else ""
    )
    return f"""
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Idea Pending Assignment</title></head>
<body style="margin:0;padding:0;background:#f3f7ff;font-family:Arial,Helvetica,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f7ff;padding:32px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(15,42,107,0.10);">
        <tr><td style="background:linear-gradient(90deg,#0c226b,#1c4b98);padding:28px 36px;">
          <span style="font-size:22px;font-weight:800;color:#ffffff;letter-spacing:-0.03em;">IdeaHub</span>
          <span style="display:block;font-size:13px;color:rgba(255,255,255,0.72);margin-top:4px;">Action Required</span>
        </td></tr>
        <tr><td style="padding:32px 36px 24px;">
          <p style="font-size:16px;font-weight:700;color:#0f2a6b;margin:0 0 8px;">Hello {_esc(recipient_name)},</p>
          <p style="font-size:14px;color:#334155;margin:0 0 24px;">
            An idea has been submitted by <strong>{_esc(submitter_name)}</strong>. Please assign a member to review the idea.
          </p>
          <table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid rgba(15,42,107,0.1);border-radius:8px;overflow:hidden;margin-bottom:24px;">
            <tr style="background:#e6efff;">
              <td colspan="2" style="padding:12px 16px;font-size:13px;font-weight:700;color:#0f2a6b;">Idea Details</td>
            </tr>
            <tr><td style="{_LABEL}">Submission #</td><td style="{_VALUE}">{_esc(submission_number)}</td></tr>
            {title_row}
            <tr><td style="{_LABEL}">Category</td><td style="{_VALUE}">{_esc(category)}</td></tr>
            <tr><td style="{_LABEL}">Submitted by</td><td style="{_VALUE}">{_esc(submitter_name)}</td></tr>
            <tr><td style="{_LABEL}">Problem</td><td style="{_VALUE}">{_esc(problem)}</td></tr>
            <tr><td style="{_LABEL}">Idea</td><td style="{_VALUE}">{_esc(idea_description)}</td></tr>
          </table>
          <p style="font-size:14px;color:#334155;margin:0 0 20px;">
            Please visit the <strong>Pending</strong> tab in IdeaHub to assign a committee lead and members for this idea.
          </p>
          <a href="{pending_url}" style="display:inline-block;padding:12px 28px;background:#0f2a6b;color:#ffffff;font-size:14px;font-weight:600;border-radius:8px;text-decoration:none;">
            Go to Pending Dashboard
          </a>
        </td></tr>
        <tr><td style="padding:16px 36px 24px;border-top:1px solid rgba(15,42,107,0.08);">
          <p style="font-size:12px;color:#94a3b8;margin:0;">This is an automated message from IdeaHub. Do not reply to this email.</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


async def notify_reassign_authority_of_pending_idea(
    *,
    category: str,
    submitter_name: str,
    submission_number: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    reassign_authority: "list[CommitteePerson]",
) -> None:
    pending_url = f"{settings.FRONTEND_URL}/pending"
    for member in reassign_authority:
        try:
            html = _pending_assignment_html(
                recipient_name=member.name,
                submitter_name=submitter_name,
                submission_number=submission_number,
                category=category,
                idea_title=idea_title,
                problem=problem,
                idea_description=idea_description,
                pending_url=pending_url,
            )
            await graph_client.send_mail(
                sender=settings.GRAPH_MAIL_SENDER,
                to_email=member.email,
                to_name=member.name,
                subject=f"Action Required: Assign a reviewer for an idea submitted by {submitter_name} — {submission_number}",
                html_body=html,
            )
            logger.info("notification.sent", event="pending_assignment", submission_number=submission_number, to=member.email)
        except Exception as exc:
            logger.warning("notification.failed", event="pending_assignment", submission_number=submission_number, to=member.email, error=str(exc))


def _assigned_lead_html(
    lead_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    review_url: str,
) -> str:
    title_row = (
        f"<tr><td style='{_LABEL}'>Idea Title</td>"
        f"<td style='{_VALUE}'>{_esc(idea_title)}</td></tr>"
        if idea_title else ""
    )
    return f"""
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Idea Assigned for Review</title></head>
<body style="margin:0;padding:0;background:#f3f7ff;font-family:Arial,Helvetica,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f7ff;padding:32px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(15,42,107,0.10);">
        <tr><td style="background:linear-gradient(90deg,#0c226b,#1c4b98);padding:28px 36px;">
          <span style="font-size:22px;font-weight:800;color:#ffffff;letter-spacing:-0.03em;">IdeaHub</span>
          <span style="display:block;font-size:13px;color:rgba(255,255,255,0.72);margin-top:4px;">Idea Assigned to You</span>
        </td></tr>
        <tr><td style="padding:32px 36px 24px;">
          <p style="font-size:16px;font-weight:700;color:#0f2a6b;margin:0 0 8px;">Hello {_esc(lead_name)},</p>
          <p style="font-size:14px;color:#334155;margin:0 0 24px;">
            You have been assigned as the committee lead to review the following idea.
          </p>
          <table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid rgba(15,42,107,0.1);border-radius:8px;overflow:hidden;margin-bottom:24px;">
            <tr style="background:#e6efff;">
              <td colspan="2" style="padding:12px 16px;font-size:13px;font-weight:700;color:#0f2a6b;">Idea Details</td>
            </tr>
            <tr><td style="{_LABEL}">Submission #</td><td style="{_VALUE}">{_esc(submission_number)}</td></tr>
            {title_row}
            <tr><td style="{_LABEL}">Category</td><td style="{_VALUE}">{_esc(category)}</td></tr>
            <tr><td style="{_LABEL}">Problem</td><td style="{_VALUE}">{_esc(problem)}</td></tr>
            <tr><td style="{_LABEL}">Idea</td><td style="{_VALUE}">{_esc(idea_description)}</td></tr>
          </table>
          <a href="{review_url}" style="display:inline-block;padding:12px 28px;background:#0f2a6b;color:#ffffff;font-size:14px;font-weight:600;border-radius:8px;text-decoration:none;">
            Review Idea
          </a>
        </td></tr>
        <tr><td style="padding:16px 36px 24px;border-top:1px solid rgba(15,42,107,0.08);">
          <p style="font-size:12px;color:#94a3b8;margin:0;">This is an automated message from IdeaHub. Do not reply to this email.</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


async def notify_assigned_lead(
    *,
    lead_email: str,
    lead_name: str,
    category: str,
    submission_number: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
) -> None:
    review_url = f"{settings.FRONTEND_URL}/review?mode=management"
    try:
        html = _assigned_lead_html(
            lead_name=lead_name,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            problem=problem,
            idea_description=idea_description,
            review_url=review_url,
        )
        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=lead_email,
            to_name=lead_name,
            subject=f"You have been assigned to review Idea — {submission_number}",
            html_body=html,
        )
        logger.info("notification.sent", event="assigned_lead", submission_number=submission_number, to=lead_email)
    except Exception as exc:
        logger.warning("notification.failed", event="assigned_lead", submission_number=submission_number, to=lead_email, error=str(exc))
