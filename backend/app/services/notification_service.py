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


def _manager_approval_html(
    manager_name: str,
    submitter_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    approval_url: str,
) -> str:
    title_val = _esc(idea_title) if idea_title else "&#8212;"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Idea Submitted for Your Approval</title>
</head>
<body style="margin:0;padding:0;background:#fbf3ec;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">

<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       style="background:#fbf3ec;padding:20px 0;">
  <tr>
    <td align="center" style="padding:0 16px;">

      <!-- Brand -->
      <p style="margin:0 0 10px;font-size:13px;font-weight:700;color:#b5480d;
                text-align:center;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
        IdeaHub
      </p>

      <!-- Card -->
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="max-width:480px;border-radius:14px;">

        <!-- a. HERO — top rounded corners on the TD -->
        <tr>
          <td align="center" bgcolor="#b5480d"
              style="background:#b5480d;padding:20px 24px 18px;text-align:center;
                     border-radius:14px 14px 0 0;">

            <!-- Badge -->
            <table role="presentation" cellpadding="0" cellspacing="0" align="center"
                   style="margin:0 auto 12px;">
              <tr>
                <td style="background:#ffffff;color:#7a3a0a;font-size:11px;font-weight:700;
                           padding:3px 10px;border-radius:999px;white-space:nowrap;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  You&#8217;re the Manager
                </td>
              </tr>
            </table>

            <!-- Caption -->
            <p style="margin:0 0 4px;font-size:12px;color:#ffd9bd;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Your approval is needed
            </p>

            <!-- Submission number -->
            <p style="margin:0;font-size:32px;font-weight:800;color:#ffffff;
                      letter-spacing:-0.5px;line-height:1.1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submission_number)}
            </p>

          </td>
        </tr>

        <!-- b. PERFORATION -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;height:0;border-top:2px dashed #f0d8c6;
                     font-size:0;line-height:0;">&nbsp;</td>
        </tr>

        <!-- c. MESSAGE -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:18px 22px 4px;">
            <p style="margin:0 0 6px;font-size:14px;font-weight:600;color:#26170d;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Hello {_esc(manager_name)},
            </p>
            <p style="margin:0;font-size:13px;line-height:1.55;color:#5c4a3d;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submitter_name)} from your team submitted an idea. Please review it and approve or decline.
            </p>
          </td>
        </tr>

        <!-- d. DETAILS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 22px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <!-- Title -->
                <td width="50%" style="vertical-align:top;padding:0 10px 12px 0;">
                  <p style="margin:0 0 3px;font-size:11px;color:#9a8777;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Title</p>
                  <p style="margin:0;font-size:13px;font-weight:600;color:#26170d;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {title_val}
                  </p>
                </td>
                <!-- Category -->
                <td width="50%" style="vertical-align:top;padding:0 0 12px 10px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#9a8777;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Category</p>
                  <table role="presentation" cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="background:#ffeadb;color:#8a3c08;font-size:11px;
                                 font-weight:600;padding:2px 9px;border-radius:999px;
                                 font-family:'Segoe UI',Helvetica,Arial,sans-serif;
                                 white-space:nowrap;">
                        {_esc(category)}
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
              <!-- Submitted by -->
              <tr>
                <td colspan="2" style="padding:0 0 2px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#9a8777;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Submitted by</p>
                  <p style="margin:0;font-size:13px;color:#26170d;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(submitter_name)}
                  </p>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- e. CONTENT BLOCKS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:10px 22px 0;">

            <!-- Problem block -->
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                   style="margin-bottom:8px;">
              <tr>
                <td width="3" bgcolor="#b5480d"
                    style="background:#b5480d;font-size:0;line-height:0;">&nbsp;</td>
                <td style="background:#fff7f1;padding:9px 13px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#9a8777;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">The problem</p>
                  <p style="margin:0;font-size:13px;line-height:1.5;color:#26170d;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(problem)}
                  </p>
                </td>
              </tr>
            </table>

            <!-- Idea block -->
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td width="3" bgcolor="#2f8f6b"
                    style="background:#2f8f6b;font-size:0;line-height:0;">&nbsp;</td>
                <td style="background:#f2faf6;padding:9px 13px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#9a8777;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">The idea</p>
                  <p style="margin:0;font-size:13px;line-height:1.5;color:#26170d;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(idea_description)}
                  </p>
                </td>
              </tr>
            </table>

          </td>
        </tr>

        <!-- f. CTA -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:18px 22px 6px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td bgcolor="#26170d"
                    style="background:#26170d;border-radius:8px;text-align:center;">
                  <a href="{approval_url}"
                     style="display:block;padding:12px 16px;color:#ffffff;
                            font-size:14px;font-weight:700;text-decoration:none;
                            font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    Review and decide
                  </a>
                </td>
              </tr>
            </table>
            <p style="margin:8px 0 0;text-align:center;font-size:12px;color:#9a8777;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              You can approve or decline from the Approvals tab.
            </p>
          </td>
        </tr>

        <!-- g. FOOTER — bottom rounded corners on the TD -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;padding:14px 22px 20px;text-align:center;
                     border-radius:0 0 14px 14px;">
            <p style="margin:0;font-size:11px;color:#a89a8c;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              This is an automated message from IdeaHub. Please don&#8217;t reply to this email.
            </p>
          </td>
        </tr>

      </table>
    </td>
  </tr>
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


def _committee_lead_html(
    recipient_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    problem: str,
    idea_description: str,
    review_url: str,
) -> str:
    title_val = _esc(idea_title) if idea_title else "&#8212;"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Idea Assigned for Review</title>
</head>
<body style="margin:0;padding:0;background:#eef5f4;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">

<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       style="background:#eef5f4;padding:20px 0;">
  <tr>
    <td align="center" style="padding:0 16px;">

      <!-- Brand -->
      <p style="margin:0 0 10px;font-size:13px;font-weight:700;color:#0e6b6b;
                text-align:center;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
        IdeaHub
      </p>

      <!-- Card -->
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="max-width:480px;border-radius:14px;">

        <!-- a. HERO — top rounded corners on the TD -->
        <tr>
          <td align="center" bgcolor="#0e6b6b"
              style="background:#0e6b6b;padding:20px 24px 18px;text-align:center;
                     border-radius:14px 14px 0 0;">

            <!-- Badge -->
            <table role="presentation" cellpadding="0" cellspacing="0" align="center"
                   style="margin:0 auto 12px;">
              <tr>
                <td style="background:#ffffff;color:#0b4a4a;font-size:11px;font-weight:700;
                           padding:3px 10px;border-radius:999px;white-space:nowrap;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  You&#8217;re the committee lead
                </td>
              </tr>
            </table>

            <!-- Caption -->
            <p style="margin:0 0 4px;font-size:12px;color:#bfe6e3;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Idea assigned to you
            </p>

            <!-- Submission number -->
            <p style="margin:0;font-size:32px;font-weight:800;color:#ffffff;
                      letter-spacing:-0.5px;line-height:1.1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submission_number)}
            </p>

          </td>
        </tr>

        <!-- b. PERFORATION -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;height:0;border-top:2px dashed #cfe3e1;
                     font-size:0;line-height:0;">&nbsp;</td>
        </tr>

        <!-- c. MESSAGE -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:18px 22px 4px;">
            <p style="margin:0 0 6px;font-size:14px;font-weight:600;color:#10201f;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Hello {_esc(recipient_name)},
            </p>
            <p style="margin:0;font-size:13px;line-height:1.55;color:#44585a;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              You&#8217;ve been assigned as the committee lead to review the idea below.
            </p>
          </td>
        </tr>

        <!-- d. DETAILS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 22px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <!-- Title -->
                <td width="50%" style="vertical-align:top;padding:0 10px 12px 0;">
                  <p style="margin:0 0 3px;font-size:11px;color:#7b8f90;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Title</p>
                  <p style="margin:0;font-size:13px;font-weight:600;color:#10201f;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {title_val}
                  </p>
                </td>
                <!-- Category -->
                <td width="50%" style="vertical-align:top;padding:0 0 12px 10px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#7b8f90;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Category</p>
                  <table role="presentation" cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="background:#dff3f1;color:#0b5555;font-size:11px;
                                 font-weight:600;padding:2px 9px;border-radius:999px;
                                 font-family:'Segoe UI',Helvetica,Arial,sans-serif;
                                 white-space:nowrap;">
                        {_esc(category)}
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- e. CONTENT BLOCKS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:10px 22px 0;">

            <!-- Problem block -->
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                   style="margin-bottom:8px;">
              <tr>
                <td width="3" bgcolor="#0e6b6b"
                    style="background:#0e6b6b;font-size:0;line-height:0;">&nbsp;</td>
                <td style="background:#f3faf9;padding:9px 13px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#7b8f90;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">The problem</p>
                  <p style="margin:0;font-size:13px;line-height:1.5;color:#10201f;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(problem)}
                  </p>
                </td>
              </tr>
            </table>

            <!-- Idea block -->
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td width="3" bgcolor="#f2a33a"
                    style="background:#f2a33a;font-size:0;line-height:0;">&nbsp;</td>
                <td style="background:#fff9ef;padding:9px 13px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#7b8f90;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">The idea</p>
                  <p style="margin:0;font-size:13px;line-height:1.5;color:#10201f;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(idea_description)}
                  </p>
                </td>
              </tr>
            </table>

          </td>
        </tr>

        <!-- f. CTA -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:18px 22px 6px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td bgcolor="#10201f"
                    style="background:#10201f;border-radius:8px;text-align:center;">
                  <a href="{review_url}"
                     style="display:block;padding:12px 16px;color:#ffffff;
                            font-size:14px;font-weight:700;text-decoration:none;
                            font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    Review idea
                  </a>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- g. FOOTER — bottom rounded corners on the TD -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;padding:14px 22px 20px;text-align:center;
                     border-radius:0 0 14px 14px;">
            <p style="margin:0;font-size:11px;color:#8fa0a1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              This is an automated message from IdeaHub. Please don&#8217;t reply to this email.
            </p>
          </td>
        </tr>

      </table>
    </td>
  </tr>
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

        html = _committee_lead_html(
            recipient_name=lead.name,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            problem=problem,
            idea_description=idea_description,
            review_url=review_url,
        )

        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=lead.email,
            to_name=lead.name,
            subject=f"You’ve been assigned as committee lead — {submission_number}",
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

        html = _manager_approval_html(
            manager_name=manager_name,
            submitter_name=submitter_name,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            problem=problem,
            idea_description=idea_description,
            approval_url=review_url,
        )

        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=manager_email,
            to_name=manager_name,
            subject=f"Action Required: Review an idea from your team — {submission_number}",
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
    title_val = _esc(idea_title) if idea_title else "&#8212;"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Idea Pending Assignment</title>
</head>
<body style="margin:0;padding:0;background:#f1effa;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">

<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       style="background:#f1effa;padding:20px 0;">
  <tr>
    <td align="center" style="padding:0 16px;">

      <!-- Brand -->
      <p style="margin:0 0 10px;font-size:13px;font-weight:700;color:#4b2fd6;
                text-align:center;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
        IdeaHub
      </p>

      <!-- Card — border-radius on first/last TD for email client compatibility -->
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="max-width:480px;border-radius:14px;">

        <!-- a. HERO — top rounded corners on the TD itself -->
        <tr>
          <td align="center" bgcolor="#4b2fd6"
              style="background:#4b2fd6;padding:20px 24px 18px;text-align:center;
                     border-radius:14px 14px 0 0;">

            <!-- Badge -->
            <table role="presentation" cellpadding="0" cellspacing="0" align="center"
                   style="margin:0 auto 12px;">
              <tr>
                <td style="background:#ffc53d;color:#3b2a00;font-size:11px;font-weight:700;
                           padding:3px 10px;border-radius:999px;white-space:nowrap;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Needs a reviewer
                </td>
              </tr>
            </table>

            <!-- Caption -->
            <p style="margin:0 0 4px;font-size:12px;color:#cfc6ff;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              New submission
            </p>

            <!-- Submission number -->
            <p style="margin:0;font-size:32px;font-weight:800;color:#ffffff;
                      letter-spacing:-0.5px;line-height:1.1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submission_number)}
            </p>

          </td>
        </tr>

        <!-- b. PERFORATION -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;height:0;border-top:2px dashed #d9d3f5;
                     font-size:0;line-height:0;">&nbsp;</td>
        </tr>

        <!-- c. MESSAGE -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:18px 22px 4px;">
            <p style="margin:0 0 6px;font-size:14px;font-weight:600;color:#14122b;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Hello {_esc(recipient_name)},
            </p>
            <p style="margin:0;font-size:13px;line-height:1.55;color:#46425f;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submitter_name)} has submitted an idea. Assign a committee lead
              and members so it can be reviewed.
            </p>
          </td>
        </tr>

        <!-- d. DETAILS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 22px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <!-- Title -->
                <td width="50%" style="vertical-align:top;padding:0 10px 12px 0;">
                  <p style="margin:0 0 3px;font-size:11px;color:#857fa3;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Title</p>
                  <p style="margin:0;font-size:13px;font-weight:600;color:#14122b;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {title_val}
                  </p>
                </td>
                <!-- Category -->
                <td width="50%" style="vertical-align:top;padding:0 0 12px 10px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#857fa3;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Category</p>
                  <table role="presentation" cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="background:#ece8ff;color:#3a24b5;font-size:11px;
                                 font-weight:600;padding:2px 9px;border-radius:999px;
                                 font-family:'Segoe UI',Helvetica,Arial,sans-serif;
                                 white-space:nowrap;">
                        {_esc(category)}
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
              <!-- Submitted by -->
              <tr>
                <td colspan="2" style="padding:0 0 2px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#857fa3;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Submitted by</p>
                  <p style="margin:0;font-size:13px;color:#14122b;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(submitter_name)}
                  </p>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- e. CONTENT BLOCKS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:10px 22px 0;">

            <!-- Problem block -->
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                   style="margin-bottom:8px;">
              <tr>
                <td width="3" bgcolor="#4b2fd6"
                    style="background:#4b2fd6;font-size:0;line-height:0;">&nbsp;</td>
                <td style="background:#f7f5ff;padding:9px 13px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#857fa3;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">The problem</p>
                  <p style="margin:0;font-size:13px;line-height:1.5;color:#14122b;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(problem)}
                  </p>
                </td>
              </tr>
            </table>

            <!-- Idea block -->
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td width="3" bgcolor="#ffc53d"
                    style="background:#ffc53d;font-size:0;line-height:0;">&nbsp;</td>
                <td style="background:#fffaf0;padding:9px 13px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#857fa3;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">The idea</p>
                  <p style="margin:0;font-size:13px;line-height:1.5;color:#14122b;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(idea_description)}
                  </p>
                </td>
              </tr>
            </table>

          </td>
        </tr>

        <!-- f. CTA -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:18px 22px 6px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td bgcolor="#14122b"
                    style="background:#14122b;border-radius:8px;text-align:center;">
                  <a href="{pending_url}"
                     style="display:block;padding:12px 16px;color:#ffffff;
                            font-size:14px;font-weight:700;text-decoration:none;
                            font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    Assign committee lead and members
                  </a>
                </td>
              </tr>
            </table>
            <p style="margin:8px 0 0;text-align:center;font-size:12px;color:#857fa3;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              You&rsquo;ll find it in the Pending tab.
            </p>
          </td>
        </tr>

        <!-- g. FOOTER — bottom rounded corners on the TD itself -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;padding:14px 22px 20px;text-align:center;
                     border-radius:0 0 14px 14px;">
            <p style="margin:0;font-size:11px;color:#9a95b3;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              This is an automated message from IdeaHub. Please don&rsquo;t reply to this email.
            </p>
          </td>
        </tr>

      </table>
    </td>
  </tr>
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
        html = _committee_lead_html(
            recipient_name=lead_name,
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
            subject=f"You've been assigned as committee lead — {submission_number}",
            html_body=html,
        )
        logger.info("notification.sent", event="assigned_lead", submission_number=submission_number, to=lead_email)
    except Exception as exc:
        logger.warning("notification.failed", event="assigned_lead", submission_number=submission_number, to=lead_email, error=str(exc))


def _idea_approved_html(
    submitter_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    idea_url: str,
    approvers: "list[dict]",
) -> str:
    title_val = _esc(idea_title) if idea_title else "&#8212;"
    title_bold = f'<strong style="font-weight:600;color:#10241a;">“{_esc(idea_title)}”</strong>' if idea_title else ""

    approver_rows = ""
    for i, apv in enumerate(approvers):
        border = "" if i == len(approvers) - 1 else "border-bottom:1px solid #dcebe2;"
        approver_rows += f"""<tr>
              <td style="padding:6px 0;{border}font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                <span style="font-size:12px;font-weight:600;color:#10241a;">{_esc(apv['name'])}</span>
                <span style="font-size:12px;font-weight:400;color:#7d9186;"> &middot; {_esc(apv['role'])}</span>
              </td>
              <td style="padding:6px 0;{border}text-align:right;font-size:12px;font-weight:700;color:#1b7a4c;
                         font-family:'Segoe UI',Helvetica,Arial,sans-serif;">&#10003;</td>
            </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Your Idea Was Approved</title>
</head>
<body style="margin:0;padding:0;background:#eef7f1;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">

<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       style="background:#eef7f1;padding:16px 0;">
  <tr>
    <td align="center" style="padding:0 16px;">

      <!-- Brand -->
      <p style="margin:0 0 8px;font-size:12px;font-weight:700;color:#1b7a4c;
                text-align:center;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
        IdeaHub
      </p>

      <!-- Card -->
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="max-width:480px;border-radius:14px;">

        <!-- a. HERO -->
        <tr>
          <td align="center" bgcolor="#1b7a4c"
              style="background:#1b7a4c;padding:16px 20px 14px;text-align:center;
                     border-radius:14px 14px 0 0;">

            <!-- Badge -->
            <table role="presentation" cellpadding="0" cellspacing="0" align="center"
                   style="margin:0 auto 8px;">
              <tr>
                <td style="background:#ffffff;color:#0f5132;font-size:11px;font-weight:700;
                           padding:2px 8px;border-radius:999px;white-space:nowrap;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Approved &#10003;
                </td>
              </tr>
            </table>

            <!-- Caption -->
            <p style="margin:0 0 3px;font-size:11px;color:#c5ecd6;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Your idea was approved
            </p>

            <!-- Submission number -->
            <p style="margin:0;font-size:26px;font-weight:800;color:#ffffff;
                      letter-spacing:-0.5px;line-height:1.1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submission_number)}
            </p>

          </td>
        </tr>

        <!-- b. PERFORATION -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;height:0;border-top:2px dashed #cfe6d9;
                     font-size:0;line-height:0;">&nbsp;</td>
        </tr>

        <!-- c. MESSAGE -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 18px 4px;">
            <p style="margin:0 0 4px;font-size:13px;font-weight:600;color:#10241a;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Congratulations, {_esc(submitter_name)}!
            </p>
            <p style="margin:0;font-size:12px;line-height:1.55;color:#4a5f54;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Everyone on the review team has approved your idea {title_bold}. Thank you for taking the time to share it.
            </p>
          </td>
        </tr>

        <!-- d. PROGRESS TRACKER -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:12px 18px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td style="padding:0 2px 0 0;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#1b7a4c"
                          style="background:#1b7a4c;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
                <td style="padding:0 2px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#1b7a4c"
                          style="background:#1b7a4c;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
                <td style="padding:0 2px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#1b7a4c"
                          style="background:#1b7a4c;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
                <td style="padding:0 0 0 2px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#1b7a4c"
                          style="background:#1b7a4c;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
              </tr>
              <tr>
                <td style="padding:4px 2px 0 0;text-align:center;font-size:10px;
                           font-weight:700;color:#1b7a4c;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Submitted
                </td>
                <td style="padding:4px 2px 0;text-align:center;font-size:10px;
                           font-weight:700;color:#1b7a4c;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Reviewer
                </td>
                <td style="padding:4px 2px 0;text-align:center;font-size:10px;
                           font-weight:700;color:#1b7a4c;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Approval
                </td>
                <td style="padding:4px 0 0 2px;text-align:center;font-size:10px;
                           font-weight:700;color:#1b7a4c;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Decision
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- e. APPROVED BY -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:12px 18px 0;">
            <p style="margin:0 0 6px;font-size:11px;color:#7d9186;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Approved by</p>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                   style="border-left:3px solid #1b7a4c;background:#f3faf6;">
              <tr>
                <td style="padding:0 12px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    {approver_rows}
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- f. DETAILS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:10px 18px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <!-- Title -->
                <td width="50%" style="vertical-align:top;padding:0 8px 8px 0;">
                  <p style="margin:0 0 3px;font-size:11px;color:#7d9186;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Title</p>
                  <p style="margin:0;font-size:12px;font-weight:600;color:#10241a;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {title_val}
                  </p>
                </td>
                <!-- Category -->
                <td width="50%" style="vertical-align:top;padding:0 0 8px 8px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#7d9186;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Category</p>
                  <table role="presentation" cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="background:#dff3e8;color:#12623c;font-size:11px;
                                 font-weight:600;padding:2px 9px;border-radius:999px;
                                 font-family:'Segoe UI',Helvetica,Arial,sans-serif;
                                 white-space:nowrap;">
                        {_esc(category)}
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- g. CTA -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 18px 6px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td bgcolor="#10241a"
                    style="background:#10241a;border-radius:8px;text-align:center;">
                  <a href="{idea_url}"
                     style="display:block;padding:10px 14px;color:#ffffff;
                            font-size:13px;font-weight:700;text-decoration:none;
                            font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    View my idea
                  </a>
                </td>
              </tr>
            </table>
            <p style="margin:6px 0 0;text-align:center;font-size:11px;color:#7d9186;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Full review details are under My Ideas.
            </p>
          </td>
        </tr>

        <!-- h. FOOTER -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;padding:12px 18px 16px;text-align:center;
                     border-radius:0 0 14px 14px;">
            <p style="margin:0;font-size:11px;color:#9bada2;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              This is an automated message from IdeaHub. Please don&#8217;t reply to this email.
            </p>
          </td>
        </tr>

      </table>
    </td>
  </tr>
</table>

</body>
</html>"""


async def notify_submitter_of_approval(
    *,
    submitter_email: str,
    submitter_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    approvers: "list[dict]",
) -> None:
    if not settings.GRAPH_CLIENT_ID or not settings.GRAPH_MAIL_SENDER:
        logger.debug("notification.skipped", reason="Graph credentials not configured")
        return
    idea_url = f"{settings.FRONTEND_URL}/my-ideas"
    try:
        html = _idea_approved_html(
            submitter_name=submitter_name,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            idea_url=idea_url,
            approvers=approvers,
        )
        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=submitter_email,
            to_name=submitter_name,
            subject=f"Your idea has been approved — {submission_number}",
            html_body=html,
        )
        logger.info("notification.sent", event="idea_approved", submission_number=submission_number, to=submitter_email)
    except Exception as exc:
        logger.warning("notification.failed", event="idea_approved", submission_number=submission_number, to=submitter_email, error=str(exc))


def _idea_declined_html(
    submitter_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    decider_name: str,
    decider_role: str,
    feedback: str,
    idea_url: str,
) -> str:
    title_val = _esc(idea_title) if idea_title else "Untitled"
    title_bold = f'<strong style="font-weight:700;color:#2a1217;">&#8220;{title_val}&#8221;</strong>'

    feedback_block = ""
    if feedback and feedback.strip():
        feedback_block = f"""
        <!-- f. FEEDBACK -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:8px 18px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                   style="border-left:3px solid #e8a21c;background:#fff9ec;">
              <tr>
                <td style="padding:8px 12px;">
                  <p style="margin:0 0 4px;font-size:11px;color:#a88289;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    Feedback from the reviewer
                  </p>
                  <p style="margin:0;font-size:12px;line-height:1.55;color:#2a1217;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {_esc(feedback)}
                  </p>
                </td>
              </tr>
            </table>
          </td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Update on Your Idea</title>
</head>
<body style="margin:0;padding:0;background:#fbeff1;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">

<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       style="background:#fbeff1;padding:16px 0;">
  <tr>
    <td align="center" style="padding:0 16px;">

      <!-- Brand -->
      <p style="margin:0 0 8px;font-size:12px;font-weight:700;color:#b3263e;
                text-align:center;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
        IdeaHub
      </p>

      <!-- Card -->
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="max-width:480px;border-radius:14px;">

        <!-- a. HERO -->
        <tr>
          <td align="center" bgcolor="#b3263e"
              style="background:#b3263e;padding:16px 20px 14px;text-align:center;
                     border-radius:14px 14px 0 0;">

            <!-- Badge -->
            <table role="presentation" cellpadding="0" cellspacing="0" align="center"
                   style="margin:0 auto 8px;">
              <tr>
                <td style="background:#ffffff;color:#7a1a2c;font-size:11px;font-weight:700;
                           padding:2px 8px;border-radius:999px;white-space:nowrap;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Not approved
                </td>
              </tr>
            </table>

            <!-- Caption -->
            <p style="margin:0 0 3px;font-size:11px;color:#ffd0d8;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              An update on your idea
            </p>

            <!-- Submission number -->
            <p style="margin:0;font-size:26px;font-weight:800;color:#ffffff;
                      letter-spacing:-0.5px;line-height:1.1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              {_esc(submission_number)}
            </p>

          </td>
        </tr>

        <!-- b. PERFORATION -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;height:0;border-top:2px dashed #f0d3d8;
                     font-size:0;line-height:0;">&nbsp;</td>
        </tr>

        <!-- c. MESSAGE -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 18px 4px;">
            <p style="margin:0 0 4px;font-size:13px;font-weight:600;color:#2a1217;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Hello {_esc(submitter_name)},
            </p>
            <p style="margin:0;font-size:12px;line-height:1.6;color:#5f464b;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Thank you for sharing your idea {title_bold}. After review, the team has decided not to move it forward at this time. We appreciate the effort you put into it.
            </p>
          </td>
        </tr>

        <!-- d. PROGRESS TRACKER -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:12px 18px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <!-- Bar 1: muted -->
                <td style="padding:0 2px 0 0;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#e3a3ae"
                          style="background:#e3a3ae;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
                <!-- Bar 2: muted -->
                <td style="padding:0 2px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#e3a3ae"
                          style="background:#e3a3ae;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
                <!-- Bar 3: muted -->
                <td style="padding:0 2px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#e3a3ae"
                          style="background:#e3a3ae;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
                <!-- Bar 4: solid #b3263e -->
                <td style="padding:0 0 0 2px;">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td height="4" bgcolor="#b3263e"
                          style="background:#b3263e;height:4px;border-radius:3px;
                                 font-size:0;line-height:4px;">&nbsp;</td>
                    </tr>
                  </table>
                </td>
              </tr>
              <tr>
                <td style="padding:4px 2px 0 0;text-align:center;font-size:10px;
                           color:#a88289;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Submitted
                </td>
                <td style="padding:4px 2px 0;text-align:center;font-size:10px;
                           color:#a88289;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Reviewer
                </td>
                <td style="padding:4px 2px 0;text-align:center;font-size:10px;
                           color:#a88289;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Approval
                </td>
                <td style="padding:4px 0 0 2px;text-align:center;font-size:10px;
                           font-weight:700;color:#b3263e;
                           font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  Declined
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- e. DECISION BY -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:12px 18px 0;">
            <p style="margin:0 0 6px;font-size:11px;color:#a88289;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Decision by</p>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                   style="border-left:3px solid #b3263e;background:#fdf3f5;">
              <tr>
                <td style="padding:8px 12px;font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                  <span style="font-size:12px;font-weight:600;color:#2a1217;">{_esc(decider_name)}</span>
                  <span style="font-size:12px;font-weight:400;color:#a88289;"> &middot; {_esc(decider_role)}</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
{feedback_block}
        <!-- g. DETAILS -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:10px 18px 0;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td width="50%" style="vertical-align:top;padding:0 8px 0 0;">
                  <p style="margin:0 0 3px;font-size:11px;color:#a88289;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Title</p>
                  <p style="margin:0;font-size:13px;font-weight:600;color:#2a1217;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    {title_val}
                  </p>
                </td>
                <td width="50%" style="vertical-align:top;padding:0 0 0 8px;">
                  <p style="margin:0 0 3px;font-size:11px;color:#a88289;
                             font-family:'Segoe UI',Helvetica,Arial,sans-serif;">Category</p>
                  <table role="presentation" cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="background:#fde6ea;color:#8f1f33;font-size:11px;
                                 font-weight:600;padding:2px 9px;border-radius:999px;
                                 font-family:'Segoe UI',Helvetica,Arial,sans-serif;
                                 white-space:nowrap;">
                        {_esc(category)}
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- h. CTA -->
        <tr>
          <td bgcolor="#ffffff" style="background:#ffffff;padding:14px 18px 6px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td bgcolor="#2a1217"
                    style="background:#2a1217;border-radius:8px;text-align:center;">
                  <a href="{idea_url}"
                     style="display:block;padding:10px 14px;color:#ffffff;
                            font-size:13px;font-weight:700;text-decoration:none;
                            font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
                    View feedback
                  </a>
                </td>
              </tr>
            </table>
            <p style="margin:6px 0 0;text-align:center;font-size:11px;color:#a88289;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              Have another idea? You&#8217;re always welcome to submit it.
            </p>
          </td>
        </tr>

        <!-- i. FOOTER -->
        <tr>
          <td bgcolor="#ffffff"
              style="background:#ffffff;padding:12px 18px 16px;text-align:center;
                     border-radius:0 0 14px 14px;">
            <p style="margin:0;font-size:10px;color:#b59ca1;
                      font-family:'Segoe UI',Helvetica,Arial,sans-serif;">
              This is an automated message from IdeaHub. Please don&#8217;t reply to this email.
            </p>
          </td>
        </tr>

      </table>
    </td>
  </tr>
</table>

</body>
</html>"""


async def notify_submitter_of_decline(
    *,
    submitter_email: str,
    submitter_name: str,
    submission_number: str,
    category: str,
    idea_title: str | None,
    decider_name: str,
    decider_role: str,
    feedback: str,
) -> None:
    if not settings.GRAPH_CLIENT_ID or not settings.GRAPH_MAIL_SENDER:
        logger.debug("notification.skipped", reason="Graph credentials not configured")
        return
    idea_url = f"{settings.FRONTEND_URL}/my-ideas"
    try:
        html = _idea_declined_html(
            submitter_name=submitter_name,
            submission_number=submission_number,
            category=category,
            idea_title=idea_title,
            decider_name=decider_name,
            decider_role=decider_role,
            feedback=feedback,
            idea_url=idea_url,
        )
        await graph_client.send_mail(
            sender=settings.GRAPH_MAIL_SENDER,
            to_email=submitter_email,
            to_name=submitter_name,
            subject=f"An update on your idea — {submission_number}",
            html_body=html,
        )
        logger.info("notification.sent", event="idea_declined", submission_number=submission_number, to=submitter_email)
    except Exception as exc:
        logger.warning("notification.failed", event="idea_declined", submission_number=submission_number, to=submitter_email, error=str(exc))
