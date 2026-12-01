import json
import os
import smtplib
from email.mime.text import MIMEText
from dotenv import load_dotenv
from celery import Celery

from database import SessionLocal, POTracking, EmailTracking, VendorMemory
from extractor import extract_po_with_gemini

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))

celery_app = Celery("po_tasks", broker=REDIS_URL, backend=REDIS_URL)


def send_batch_summary_email(email_id: str, db):
    records = db.query(POTracking).filter(POTracking.email_id == email_id).all()
    approved = sum(1 for r in records if r.status in ("AUTO_APPROVED", "SUCCESS"))
    review = sum(1 for r in records if r.status == "NEEDS_REVIEW")
    failed = sum(1 for r in records if r.status == "FAILED")

    body = (
        f"Batch / Email ID: {email_id}\n"
        f"Total Files: {len(records)}\n"
        f"Auto-Approved: {approved}\n"
        f"Needs Human Review: {review}\n"
        f"Failed: {failed}\n\n"
        f"Open the HITL Portal to review exceptions: http://localhost:5173\n"
    )

    msg = MIMEText(body)
    msg["Subject"] = f"[PO Auto-Heal] Batch {email_id} Complete ({review} need review)"
    msg["From"] = "noreply@po-auto-heal.local"
    msg["To"] = "accounts@company.local"

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.send_message(msg)
    except Exception as exc:
        print(f"Mailpit send failed (is mailpit running?): {exc}")


@celery_app.task(name="process_po_task")
def process_po_task(po_id: int):
    db = SessionLocal()
    try:
        record = db.query(POTracking).filter(POTracking.id == po_id).first()
        if not record:
            return

        record.status = "PROCESSING"
        db.commit()

        # Load past human-approved JSON examples from VendorMemory
        memories = db.query(VendorMemory).all()
        vendor_hint = "\n".join(
            f"- {m.vendor_name}: {json.dumps(m.few_shot_example)}"
            for m in memories
            if m.few_shot_example
        ) or None

        extracted, error = extract_po_with_gemini(record.file_path, vendor_hint)

        if extracted:
            extracted["popdf"] = f"http://localhost:8000/pos/{record.id}/pdf"
            entries = extracted.get("jrctally") or []
            first = entries[0] if entries else {}

            record.po_number = first.get("pono")
            record.tender_category = first.get("subcategory")
            record.buyer_json = {
                "buyername": first.get("buyername"),
                "buyeraddress1": first.get("buyeraddress1"),
                "bgst": first.get("bgst"),
            }
            record.consignee_json = entries
            record.items_json = extracted  # Full {"jrctally": [...], "popdf": "..."}

        if error:
            record.status = "NEEDS_REVIEW" if extracted else "FAILED"
            record.confidence_score = 0.5 if extracted else 0.0
            record.error_reason = error
        else:
            record.status = "AUTO_APPROVED"
            record.confidence_score = 0.99
            record.error_reason = None

        db.commit()

        batch = (
            db.query(EmailTracking)
            .filter(EmailTracking.email_id == record.email_id)
            .first()
        )
        if batch:
            if record.status == "FAILED":
                batch.failed_count += 1
            else:
                batch.completed_count += 1

            if (
                batch.completed_count + batch.failed_count >= batch.total_pos
                and batch.status != "COMPLETED"
            ):
                send_batch_summary_email(batch.email_id, db)
                batch.status = "COMPLETED"
            db.commit()
    finally:
        db.close()