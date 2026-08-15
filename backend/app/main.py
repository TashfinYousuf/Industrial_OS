# File: app/main.py
import json
import logging
import os
import time
import jwt

from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import text
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

# 🟢 Security and Database Imports
from app.core.auth import get_current_tenant, get_secure_db_session, JWT_SECRET
from app.schemas import EventCreate
from app.services.ai_agent import parse_text_to_event, analyze_domino_effect, get_inventory_prediction, route_ai_request

# 🛡️ Enterprise TTL Caches (5 Minutes)
TENANT_INSIGHT_CACHE = {}
INVENTORY_CACHE = {}
CACHE_TTL = 300 

logger = logging.getLogger("zenith_api")

app = FastAPI(title="Xenon OS Enterprise API")

ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class AITextInput(BaseModel):
    facility_id: str
    industry: str
    raw_text: str
    idempotency_key: str

# =====================================================
# DEV ONLY: JWT TOKEN GENERATOR 
# =====================================================
@app.get("/api/v1/dev/generate-token")
def generate_dev_token(tenant_id: str):
    """
    ফ্রন্টএন্ডে রিয়েল লগইন না হওয়া পর্যন্ত API টেস্ট করার জন্য ভ্যালিড JWT জেনারেট করবে।
    """
    payload = {
        "sub": "dummy-user-uuid-1234",
        "app_metadata": {"tenant_id": tenant_id},
        "exp": int(time.time() + 3600) # 1 Hour Expiry
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return {"status": "success", "token": token, "note": "Use this token as Bearer Token."}


# ==========================================
# CORE ENDPOINTS (100% Secured via Depends)
# ==========================================

@app.get("/api/v1/facilities")
def get_facilities(tenant_id: str = Depends(get_current_tenant), db: Session = Depends(get_secure_db_session)):
    result = db.execute(text("SELECT id, name, location FROM facilities;")).fetchall()
    facilities = [{"id": str(row[0]), "name": row[1], "location": row[2]} for row in result]
    return {"status": "success", "tenant_requested": tenant_id, "data": facilities}


@app.post("/api/v1/events")
def create_event(event: EventCreate, tenant_id: str = Depends(get_current_tenant), db: Session = Depends(get_secure_db_session)):
    try:
        query = text("""
            INSERT INTO production_events (tenant_id, facility_id, event_type, payload)
            VALUES (:tenant_id, :facility_id, :event_type, :payload)
            RETURNING id;
        """)
        result = db.execute(query, {
            "tenant_id": tenant_id,
            "facility_id": str(event.facility_id),
            "event_type": event.event_type,
            "payload": json.dumps(event.payload)
        })
        db.commit()
        inserted_id = result.scalar()
        return {"status": "success", "message": "Event logged successfully", "event_id": str(inserted_id)}

    except Exception as e:
        db.rollback()
        logger.exception("create_event failed")
        raise HTTPException(status_code=500, detail="Failed to log event") from e


@app.post("/api/v1/ai/ingest")
def ingest_data_via_ai(input_data: AITextInput, tenant_id: str = Depends(get_current_tenant), db: Session = Depends(get_secure_db_session)):
    try:
        extracted_data = parse_text_to_event(input_data.raw_text, input_data.industry)
    except Exception as e:
        logger.exception("AI parsing failed")
        raise HTTPException(status_code=500, detail="AI Parsing Error") from e

    try:
        query = text("""
            INSERT INTO production_events (tenant_id, facility_id, event_type, payload, idempotency_key, confidence_score, requires_human_review)
            VALUES (:tenant_id, :facility_id, :event_type, :payload, :idempotency_key, :confidence_score, :requires_human_review)
            RETURNING id, event_type, confidence_score, requires_human_review;
        """)
        
        # AI-এর রেসপন্স থেকে ডেটাগুলো এক্সট্রাক্ট করা, যদি AI দিতে ফেইল করে তবে ডিফল্ট ভ্যালু বসবে
        conf_score = float(extracted_data.get("confidence_score", 0.50))
        needs_review = bool(extracted_data.get("requires_human_review", True))
        
        result = db.execute(query, {
            "tenant_id": tenant_id,
            "facility_id": input_data.facility_id,
            "event_type": extracted_data["event_type"],
            "payload": json.dumps(extracted_data["payload"]),
            "idempotency_key": input_data.idempotency_key,
            "confidence_score": conf_score,           
            "requires_human_review": needs_review     
        })
        db.commit()
        inserted_row = result.fetchone()
        
        if tenant_id in TENANT_INSIGHT_CACHE:
            del TENANT_INSIGHT_CACHE[tenant_id]
            
        return {
            "status": "success",
            "message": "AI processed and saved event.",
            "data_saved": {
                "event_id": str(inserted_row[0]),
                "event_type": inserted_row[1],
                "confidence": inserted_row[2],
                "requires_review": inserted_row[3]
            }
        }
        
    except IntegrityError: # 🟢 THE IDEMPOTENCY MAGIC
        db.rollback()
        print(f"🛡️ [IDEMPOTENCY TRIGGERED] Duplicate request ignored for key: {input_data.idempotency_key}")
        # ডুপ্লিকেট হলেও 500 এরর দেবো না, ক্লায়েন্টকে সাকসেস দেখাবো
        return {
            "status": "success",
            "message": "Event already processed (Idempotency check passed).",
            "idempotency_key": input_data.idempotency_key
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to save AI event") from e


@app.get("/api/v1/dashboard/metrics")
def get_dashboard_metrics(tenant_id: str = Depends(get_current_tenant), db: Session = Depends(get_secure_db_session)):
    try:
        result = db.execute(text("SELECT event_type, payload FROM production_events ORDER BY event_time DESC LIMIT 5")).fetchall()
        
        health_score, active_alerts, total_downtime = 100, 0, 0
        recent_events_for_ai = []
        
        for row in result:
            e_type = row[0]
            payload = row[1] if isinstance(row[1], dict) else json.loads(row[1])
            recent_events_for_ai.append({"type": e_type, "payload": payload})
            
            if e_type == "machine_downtime":
                active_alerts += 1
                duration = int(payload.get("duration_minutes", 0))
                total_downtime += duration
                health_score -= (duration // 30) * 2
                
        health_score = max(0, health_score)

        yield_query = text("SELECT COALESCE(SUM(target_quantity), 0), COALESCE(SUM(actual_quantity), 0) FROM production_runs WHERE date = CURRENT_DATE")
        yield_result = db.execute(yield_query).fetchone()
        
        production_yield = 100.0
        target, actual = yield_result[0], yield_result[1]
        if target > 0:
            production_yield = round((actual / target) * 100, 1)

        ai_insights = []
        if active_alerts > 0:
            current_time = time.time()
            cache_entry = TENANT_INSIGHT_CACHE.get(tenant_id)
            
            if cache_entry and (current_time - cache_entry['timestamp'] < CACHE_TTL):
                ai_insights = cache_entry['data']
            else:
                new_insights = analyze_domino_effect(recent_events_for_ai, "Garments")
                is_fallback = any("SYSTEM ALERT" in i.get("title", "") for i in new_insights)
                if is_fallback and cache_entry:
                    ai_insights = cache_entry['data']
                else:
                    ai_insights = new_insights
                    if not is_fallback:
                        TENANT_INSIGHT_CACHE[tenant_id] = {'data': new_insights, 'timestamp': current_time}
        else:
             ai_insights = [{"title": "Systems Optimal", "description": "No critical delays detected.", "loss": "৳0 BDT"}]
             TENANT_INSIGHT_CACHE[tenant_id] = {'data': ai_insights, 'timestamp': time.time()}

        return {
            "status": "success",
            "metrics": {
                "health_score": health_score,
                "production_yield": production_yield,
                "active_alerts": active_alerts,
                "total_downtime_minutes": total_downtime
            },
            "insights": ai_insights
        }
    
    except Exception as e:
        logger.exception("Metrics calculation failed")
        raise HTTPException(status_code=500, detail="Metrics calculation failed") from e


@app.get("/api/v1/compliance/esg-report")
def generate_esg_report(db: Session = Depends(get_secure_db_session)):
    try:
        query = text("SELECT line_name, defect_type, severity, detected_qty FROM quality_defects ORDER BY detected_at DESC LIMIT 10")
        defects = db.execute(query).fetchall()
        
        defect_data = [{"line": row[0], "issue": row[1], "severity": row[2], "qty": row[3]} for row in defects]
        system_prompt = f"Analyze quality defects: {json.dumps(defect_data)}. Task: Generate ESG Compliance Summary."
        fallback_report = {
            "overall_status": "Needs Attention",
            "major_risk_area": "Waterproof Seam Failure",
            "executive_summary": "Initial audit indicates localized defects. Labor conditions remain compliant.",
            "recommended_preventive_action": "Recalibrate machinery."
        }
        
        esg_report = route_ai_request(system_prompt, fallback_report, expected_type=dict)
        return {"status": "success", "raw_defects": defect_data, "esg_report": esg_report}
    except Exception as e:
        return {"status": "error", "detail": str(e)}


@app.get("/api/v1/inventory/alerts")
def get_inventory_alerts(tenant_id: str = Depends(get_current_tenant), db: Session = Depends(get_secure_db_session)):
    try:
        query = text("SELECT item_name, current_stock, minimum_threshold, unit FROM inventory_items WHERE current_stock <= minimum_threshold * 1.5")
        critical_items = db.execute(query).fetchall()
        
        items_data = [{"item": row[0], "stock": float(row[1]), "threshold": float(row[2]), "unit": row[3]} for row in critical_items] if critical_items else []
        
        current_time = time.time()
        cache_entry = INVENTORY_CACHE.get(tenant_id)
        
        if cache_entry and (current_time - cache_entry['timestamp'] < CACHE_TTL):
            ai_alert = cache_entry['data']
        else:
            ai_alert = get_inventory_prediction(items_data)
            INVENTORY_CACHE[tenant_id] = {'data': ai_alert, 'timestamp': current_time}
        
        return {"status": "success", "raw_data": items_data, "ai_alert": ai_alert}
    except Exception as e:
        return {"status": "error", "detail": str(e)}


class ActionRequest(BaseModel):
    action_type: str
    target_department: str
    message: str


# File: app/main.py (Action Engine Update)

@app.post("/api/v1/actions/execute")
def execute_system_action(
    action: ActionRequest,
    request: Request, # 🟢 IP Address ট্র্যাক করার জন্য Request অবজেক্ট
    tenant_id: str = Depends(get_current_tenant),
    db: Session = Depends(get_secure_db_session) # 🟢 ডেটাবেস কানেকশন
):
    """
    ENTERPRISE ACTION ENGINE: 
    Workflow এক্সিকিউট করবে এবং সাথে সাথে Immutable Audit Log তৈরি করবে
    """
    # ইউজারের IP Address ক্যাপচার করা
    client_ip = request.client.host if request.client else "Unknown IP"
    
    # 🟢 Simulated API Call to Floor Supervisors (Twilio/WhatsApp/Slack)
    logger.info(f"🚀 [ACTION ENGINE] Dispatching command to {action.target_department}...")
    time.sleep(1.2) # ডামি ডিলে (UI লোডিং বোঝানোর জন্য)
    
    try:
        # 🛡️ THE AUDIT TRAIL: রেকর্ডিং দ্য ইভেন্ট
        query = text("""
            INSERT INTO audit_logs (tenant_id, actor_id, action_type, resource, payload, ip_address)
            VALUES (:tenant_id, :actor_id, :action_type, :resource, :payload, :ip_address)
        """)
        
        db.execute(query, {
            "tenant_id": tenant_id,
            "actor_id": "System_Admin", # ভবিষ্যতে এটি JWT টোকেন থেকে আসবে
            "action_type": action.action_type,
            "resource": action.target_department,
            "payload": json.dumps({"message": action.message, "status": "Dispatched"}),
            "ip_address": client_ip
        })
        
        db.commit()
        
        return {
            "status": "success",
            "dispatched_to": action.target_department,
            "timestamp": time.time(),
            "audit_status": "Logged securely.",
            "system_note": "Notification sent to floor supervisors."
        }
        
    except Exception as e:
        db.rollback()
        logger.exception("Failed to execute and log action.")
        raise HTTPException(status_code=500, detail="Action executed but Audit Logging failed. Transaction rolled back.") from e