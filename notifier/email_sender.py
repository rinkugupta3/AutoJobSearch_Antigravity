"""
notifier/email_sender.py
─────────────────────────
Sends the daily job report email via Gmail SMTP (TLS).
Attaches the CSV file and includes an HTML summary table in the body.
"""

import csv
import logging
import smtplib
from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from config.settings import (
    EMAIL_SENDER,
    EMAIL_PASSWORD,
    EMAIL_RECIPIENT,
    EMAIL_SUBJECT_TEMPLATE,
    SMTP_HOST,
    SMTP_PORT,
)

logger = logging.getLogger(__name__)

# ─── Colour palette for the HTML email ───────────────────────────────────────
BRAND_BG    = "#0a0a0a"
BRAND_CARD  = "#141414"
BRAND_ACCENT = "#2563eb"
BRAND_GREEN  = "#22c55e"
BRAND_TEXT   = "#e5e7eb"
BRAND_SUBTLE = "#6b7280"


def _load_csv_rows(csv_path: Path) -> list[dict]:
    """Read all rows from the CSV into a list of dicts."""
    if not csv_path.exists():
        return []
    with csv_path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _build_html_body(jobs: list[dict], today: str) -> str:
    """Generate a premium dark-mode HTML email body with a job summary table."""
    count = len(jobs)

    # Build job rows
    rows_html = ""
    for job in jobs:
        title   = job.get("title", "N/A")
        company = job.get("company", "N/A")
        location = job.get("location", "N/A")
        pay     = job.get("pay_rate", "Not listed")
        keyword = job.get("search_keyword", "")
        link    = job.get("apply_link", "#")
        search_loc = job.get("search_location", "")

        pay_colour = BRAND_GREEN if pay != "Not listed" else BRAND_SUBTLE

        rows_html += f"""
        <tr>
          <td style="padding:12px 16px;border-bottom:1px solid #1f1f1f;">
            <a href="{link}" style="color:{BRAND_ACCENT};font-weight:600;
               text-decoration:none;font-size:14px;">{title}</a>
          </td>
          <td style="padding:12px 16px;border-bottom:1px solid #1f1f1f;
              color:{BRAND_TEXT};font-size:14px;">{company}</td>
          <td style="padding:12px 16px;border-bottom:1px solid #1f1f1f;
              color:{BRAND_SUBTLE};font-size:13px;">{location}</td>
          <td style="padding:12px 16px;border-bottom:1px solid #1f1f1f;
              color:{pay_colour};font-size:13px;font-weight:600;">{pay}</td>
          <td style="padding:12px 16px;border-bottom:1px solid #1f1f1f;
              color:{BRAND_SUBTLE};font-size:12px;">{keyword}<br>{search_loc}</td>
        </tr>"""

    header_row = f"""
        <tr style="background:{BRAND_ACCENT}15;">
          <th style="padding:12px 16px;color:{BRAND_SUBTLE};font-size:12px;
              font-weight:600;text-align:left;letter-spacing:.05em;
              text-transform:uppercase;border-bottom:2px solid {BRAND_ACCENT};">
            Job Title</th>
          <th style="padding:12px 16px;color:{BRAND_SUBTLE};font-size:12px;
              font-weight:600;text-align:left;letter-spacing:.05em;
              text-transform:uppercase;border-bottom:2px solid {BRAND_ACCENT};">
            Company</th>
          <th style="padding:12px 16px;color:{BRAND_SUBTLE};font-size:12px;
              font-weight:600;text-align:left;letter-spacing:.05em;
              text-transform:uppercase;border-bottom:2px solid {BRAND_ACCENT};">
            Location</th>
          <th style="padding:12px 16px;color:{BRAND_SUBTLE};font-size:12px;
              font-weight:600;text-align:left;letter-spacing:.05em;
              text-transform:uppercase;border-bottom:2px solid {BRAND_ACCENT};">
            Pay Rate</th>
          <th style="padding:12px 16px;color:{BRAND_SUBTLE};font-size:12px;
              font-weight:600;text-align:left;letter-spacing:.05em;
              text-transform:uppercase;border-bottom:2px solid {BRAND_ACCENT};">
            Search</th>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1.0">
  <title>AutoApply Daily Report</title>
</head>
<body style="margin:0;padding:0;background:{BRAND_BG};
    font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">

  <!-- Wrapper -->
  <table width="100%" cellpadding="0" cellspacing="0"
      style="background:{BRAND_BG};padding:40px 20px;">
    <tr><td align="center">
      <table width="700" cellpadding="0" cellspacing="0"
          style="max-width:700px;width:100%;">

        <!-- Header -->
        <tr>
          <td style="background:linear-gradient(135deg,{BRAND_ACCENT},{BRAND_ACCENT}99);
              border-radius:16px 16px 0 0;padding:36px 40px;">
            <p style="margin:0 0 4px;color:rgba(255,255,255,.7);
                font-size:12px;letter-spacing:.1em;text-transform:uppercase;">
              AutoApply · Daily Job Report</p>
            <h1 style="margin:0;color:#fff;font-size:28px;font-weight:700;">
              {count} New QA Job{'' if count == 1 else 's'} Found</h1>
            <p style="margin:8px 0 0;color:rgba(255,255,255,.75);font-size:14px;">
              Scraped from LinkedIn · {today} · Last 24 hours</p>
          </td>
        </tr>

        <!-- Stats bar -->
        <tr>
          <td style="background:{BRAND_CARD};padding:20px 40px;
              border-left:1px solid #1f1f1f;border-right:1px solid #1f1f1f;">
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td style="text-align:center;padding:8px;">
                  <p style="margin:0;color:{BRAND_ACCENT};font-size:24px;
                      font-weight:700;">{count}</p>
                  <p style="margin:4px 0 0;color:{BRAND_SUBTLE};font-size:12px;">
                    Total Jobs</p>
                </td>
                <td style="text-align:center;padding:8px;
                    border-left:1px solid #1f1f1f;">
                  <p style="margin:0;color:{BRAND_GREEN};font-size:24px;
                      font-weight:700;">
                    {sum(1 for j in jobs if j.get('pay_rate','') not in ('Not listed','N/A',''))}
                  </p>
                  <p style="margin:4px 0 0;color:{BRAND_SUBTLE};font-size:12px;">
                    With Pay Rate</p>
                </td>
                <td style="text-align:center;padding:8px;
                    border-left:1px solid #1f1f1f;">
                  <p style="margin:0;color:#f59e0b;font-size:24px;font-weight:700;">
                    {sum(1 for j in jobs if 'Remote' in j.get('location','') or j.get('search_location','')=='Remote')}
                  </p>
                  <p style="margin:4px 0 0;color:{BRAND_SUBTLE};font-size:12px;">
                    Remote Roles</p>
                </td>
                <td style="text-align:center;padding:8px;
                    border-left:1px solid #1f1f1f;">
                  <p style="margin:0;color:#a78bfa;font-size:24px;font-weight:700;">
                    {sum(1 for j in jobs if j.get('search_location','')=='New Jersey')}
                  </p>
                  <p style="margin:4px 0 0;color:{BRAND_SUBTLE};font-size:12px;">
                    New Jersey</p>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- Table -->
        <tr>
          <td style="background:{BRAND_CARD};
              border-left:1px solid #1f1f1f;border-right:1px solid #1f1f1f;
              padding:0 0 24px;">
            <table width="100%" cellpadding="0" cellspacing="0"
                style="border-collapse:collapse;">
              <thead>{header_row}</thead>
              <tbody style="color:{BRAND_TEXT};">{rows_html}</tbody>
            </table>
          </td>
        </tr>

        <!-- Footer -->
        <tr>
          <td style="background:#0d0d0d;border:1px solid #1f1f1f;
              border-top:none;border-radius:0 0 16px 16px;
              padding:24px 40px;text-align:center;">
            <p style="margin:0;color:{BRAND_SUBTLE};font-size:12px;">
              Full job descriptions are in the attached CSV file.<br>
              AutoApply · Runs daily at 5:00 AM ET · Built with Playwright</p>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


def send_report(csv_path: Path, dry_run: bool = False) -> bool:
    """
    Send the daily job report email with the CSV attached.

    Args:
        csv_path:  Path to the generated CSV file.
        dry_run:   If True, print the email body instead of sending.

    Returns:
        True on success, False on failure.
    """
    jobs  = _load_csv_rows(csv_path)
    today = datetime.now().strftime("%B %d, %Y")
    count = len(jobs)

    subject = EMAIL_SUBJECT_TEMPLATE.format(date=today, count=count)
    html_body = _build_html_body(jobs, today)

    if dry_run:
        print("\n" + "=" * 60)
        print(f"  DRY RUN -- Email would be sent to: {EMAIL_RECIPIENT}")
        print(f"  Subject : {subject}")
        print(f"  Jobs    : {count}")
        print(f"  CSV     : {csv_path}")
        print("=" * 60 + "\n")
        return True

    if not EMAIL_SENDER or not EMAIL_PASSWORD:
        logger.error(
            "EMAIL_SENDER or EMAIL_PASSWORD not set in .env - cannot send email."
        )
        return False

    # ── Build MIME message ───────────────────────────────────────────────────
    msg = MIMEMultipart("mixed")
    msg["From"]    = f"AutoApply <{EMAIL_SENDER}>"
    msg["To"]      = EMAIL_RECIPIENT
    msg["Subject"] = subject

    # HTML body
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    # CSV attachment
    with csv_path.open("rb") as f:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(f.read())
    encoders.encode_base64(part)
    part.add_header(
        "Content-Disposition",
        f'attachment; filename="{csv_path.name}"',
    )
    msg.attach(part)

    # ── Send via Gmail SMTP TLS ──────────────────────────────────────────────
    try:
        logger.info("Connecting to %s:%d ...", SMTP_HOST, SMTP_PORT)
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENT, msg.as_string())

        logger.info("Email sent -> %s (%d jobs)", EMAIL_RECIPIENT, count)
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error(
            "Gmail authentication failed. Check EMAIL_SENDER and EMAIL_PASSWORD in .env.\n"
            "Ensure you are using a Gmail App Password, not your regular password."
        )
    except smtplib.SMTPException as e:
        logger.error("SMTP error: %s", e)
    except OSError as e:
        logger.error("Network error sending email: %s", e)

    return False
