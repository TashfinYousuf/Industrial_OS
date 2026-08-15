from fastapi import APIRouter, Depends
from core.database import get_db_session

router = APIRouter()

@router.post("/events/machine_downtime")
def log_machine_downtime(
    payload: dict, 
    db: dict = Depends(get_db_session)
):
    tenant_id = db["tenant_id"]
    supabase = db["client"]

    # The payload is wrapped with the cryptographically verified tenant_id
    # Event-Sourcing pattern: Write-only immutable log
    event_record = {
        "tenant_id": tenant_id,
        "facility_id": payload.get("facility_id"),
        "event_type": "machine_downtime",
        "payload": payload.get("event_data")
    }

    # Supabase RLS will doubly ensure this write is legal
    response = supabase.table("production_events").insert(event_record).execute()

    return {"status": "success", "event_id": response.data[0]["id"]}