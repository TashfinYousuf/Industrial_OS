# File: app/schemas.py
from pydantic import BaseModel
from typing import Dict, Any
from uuid import UUID

class EventCreate(BaseModel):
    facility_id: UUID
    event_type: str # e.g., 'machine_downtime', 'production_yield'
    payload: Dict[str, Any] # Flexible JSON (pieces, pairs, wastage etc.)