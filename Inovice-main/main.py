import hashlib
import os
import uuid
from typing import List, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException  # <-- NEW
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from database import SessionLocal, EmailTracking, POTracking, VendorMemory  # <-- NEW
from schemas import ExtractedPO  # <-- NEW
from tasks import process_po_task

app = FastAPI(title="Auto-AI Healing PO Automation")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
STORAGE_DIR = "./storage"
os.makedirs(STORAGE_DIR, exist_ok=True)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/pos/{po_id}")
def get_po_detail(po_id: int):
    db = SessionLocal()
    try:
        p = db.query(POTracking).filter_by(id=po_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="PO not found")
        return {
            "id": p.id,
            "email_id": p.email_id,
            "po_number": p.po_number,
            "tender_number": p.tender_number,
            "tender_category": p.tender_category,
            "buyer": p.buyer_json,
            "consignee": p.consignee_json,
            "items": p.items_json,
            "basic_price": p.basic_price,
            "gst": p.gst,
            "grand_total": p.grand_total,
            "confidence_score": p.confidence_score,
            "status": p.status,
            "error_reason": p.error_reason,
        }
    finally:
        db.close()


@app.get("/pos/{po_id}/pdf")
def get_po_pdf(po_id: int):
    db = SessionLocal()
    try:
        po = db.query(POTracking).filter_by(id=po_id).first()
        if not po or not po.file_path or not os.path.exists(po.file_path):
            raise HTTPException(status_code=404, detail="PDF not found")
        return FileResponse(
            po.file_path,
            media_type="application/pdf",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    finally:
        db.close()
  
@app.post("/ingest")
async def ingest_pos(
    files: List[UploadFile] = File(...),
    email_id: Optional[str] = Form(default=None),
):
    batch_id = email_id or f"email-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    queued = []
    duplicates = []

    try:
        email_rec = EmailTracking(
            email_id=batch_id,
            total_pos=len(files),
            completed_count=0,
            failed_count=0,
            duplicate_pos=[],
            status="PROCESSING",
        )
        db.add(email_rec)
        db.flush()

        for file in files:
            content = await file.read()
            file_hash = hashlib.sha256(content).hexdigest()

            # Early Stage-1 Duplicate Check (skips AI/OCR completely)
            if db.query(POTracking).filter_by(file_sha256=file_hash).first():
                duplicates.append(file.filename)
                dups = list(email_rec.duplicate_pos or [])
                dups.append(file.filename)
                email_rec.duplicate_pos = dups
                email_rec.failed_count += 1
                continue

            file_path = os.path.join(STORAGE_DIR, f"{file_hash[:12]}_{file.filename}")
            with open(file_path, "wb") as f:
                f.write(content)

            po = POTracking(
                email_id=batch_id,
                file_sha256=file_hash,
                file_path=file_path,
                status="PENDING",
            )
            db.add(po)
            db.flush()

            process_po_task.delay(po.id)
            queued.append({"po_id": po.id, "filename": file.filename})

        if email_rec.completed_count + email_rec.failed_count >= email_rec.total_pos:
            email_rec.status = "COMPLETED"

        db.commit()
        return {
            "email_id": batch_id,
            "queued_for_ai": queued,
            "blocked_duplicates": duplicates,
        }
    finally:
        db.close()


@app.get("/pos")
def list_pos():
    db = SessionLocal()
    try:
        pos = db.query(POTracking).order_by(POTracking.id.desc()).all()
        return [
            {
                "id": p.id,
                "email_id": p.email_id,
                "po_number": p.po_number,
                "tender_category": p.tender_category,
                "grand_total": p.grand_total,
                "confidence_score": p.confidence_score,
                "status": p.status,
                "error_reason": p.error_reason,
            }
            for p in pos
        ]
    finally:
        db.close()


# <-- NEW: HITL Review + VendorMemory Self-Learning Endpoint
@app.post("/pos/{po_id}/review")
def review_and_learn_po(po_id: int, corrected: ExtractedPO):
    db = SessionLocal()
    try:
        po = db.query(POTracking).filter_by(id=po_id).first()
        if not po:
            raise HTTPException(status_code=404, detail="PO not found")

        data = corrected.model_dump()
        po.po_number = data["po_number"]
        po.tender_category = data["tender_category"]
        po.tender_number = data["tender_number"]
        po.buyer_json = data["buyer"]
        po.consignee_json = data["consignee"]
        po.items_json = data["items"]
        po.basic_price = data["basic_price"]
        po.gst = data["gst"]
        po.grand_total = data["grand_total"]
        po.confidence_score = 1.0
        po.status = "SUCCESS"
        po.error_reason = None

        # Save corrected JSON to VendorMemory so future POs auto-heal on Tier 1
        mem = db.query(VendorMemory).filter_by(vendor_name=data["vendor_name"]).first()
        if mem:
            mem.few_shot_example = data
        else:
            db.add(VendorMemory(vendor_name=data["vendor_name"], few_shot_example=data))

        db.commit()
        return {"message": f"PO {po_id} approved and saved to VendorMemory for {data['vendor_name']}."}
    finally:
        db.close()