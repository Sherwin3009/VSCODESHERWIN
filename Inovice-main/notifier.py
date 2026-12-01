import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv

load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
NOTIFY_FROM = os.getenv("NOTIFY_FROM", "po-bot@local.dev")
NOTIFY_TO = os.getenv("NOTIFY_TO", "ops@local.dev")


def send_batch_summary_email(email_rec, po_records):
    rows_html = ""
    for p in po_records:
        color = "#16a34a" if p.status == "SUCCESS" else "#dc2626"
        rows_html += f"""
        <tr>
            <td style="padding:8px;border:1px solid #ddd;">{p.id}</td>
            <td style="padding:8px;border:1px solid #ddd;">{p.po_number or 'N/A'}</td>
            <td style="padding:8px;border:1px solid #ddd;">{p.tender_category or 'N/A'}</td>
            <td style="padding:8px;border:1px solid #ddd;">₹{p.grand_total or 0:,.2f}</td>
            <td style="padding:8px;border:1px solid #ddd;color:{color};font-weight:bold;">{p.status}</td>
            <td style="padding:8px;border:1px solid #ddd;">{p.error_reason or '-'}</td>
        </tr>
        """

    html = f"""
    <html>
      <body style="font-family:Arial,sans-serif;color:#111;">
        <h2>PO Automation Summary — Batch: {email_rec.email_id}</h2>
        <p>
          <strong>Total:</strong> {email_rec.total_pos} |
          <strong>Completed:</strong> {email_rec.completed_count} |
          <strong>Failed / Duplicates:</strong> {email_rec.failed_count}
        </p>
        <table style="border-collapse:collapse;width:100%;font-size:14px;">
          <thead>
            <tr style="background:#f3f4f6;">
              <th style="padding:8px;border:1px solid #ddd;">ID</th>
              <th style="padding:8px;border:1px solid #ddd;">PO Number</th>
              <th style="padding:8px;border:1px solid #ddd;">Category</th>
              <th style="padding:8px;border:1px solid #ddd;">Grand Total</th>
              <th style="padding:8px;border:1px solid #ddd;">Status</th>
              <th style="padding:8px;border:1px solid #ddd;">Notes</th>
            </tr>
          </thead>
          <tbody>{rows_html}</tbody>
        </table>
      </body>
    </html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[PO Auto-Heal] Batch {email_rec.email_id} — {email_rec.completed_count}/{email_rec.total_pos} Succeeded"
    msg["From"] = NOTIFY_FROM
    msg["To"] = NOTIFY_TO
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.sendmail(NOTIFY_FROM, [NOTIFY_TO], msg.as_string())