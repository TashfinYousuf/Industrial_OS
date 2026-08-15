# File: app/core/auth.py
import jwt
import os
import json
from fastapi import Security, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.orm import Session
from dotenv import load_dotenv

# Database import 
from app.core.database import SessionLocal 

load_dotenv()

security = HTTPBearer()
JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "xenon-os-ultra-secure-jwt-secret-key-2026")

def get_current_tenant(credentials: HTTPAuthorizationCredentials = Security(security)):
    """JWT থেকে tenant_id বের করার সিকিউর ফাংশন"""
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"], options={"verify_aud": False})
        tenant_id = payload.get("app_metadata", {}).get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(status_code=403, detail="RBAC Error: No tenant assigned.")
        return str(tenant_id)
        
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Security Exception: Invalid or expired token.")

def get_secure_db_session(tenant_id: str = Depends(get_current_tenant)):
    """
    ENTERPRISE FIX: Dependency Chain for DB Session.
    FastAPI নিজে থেকে finally ব্লক রান করে DB ক্লোজ করবে।
    """
    db = SessionLocal()
    try:
        claims = json.dumps({"tenant_id": tenant_id})
        db.execute(text(f"SET LOCAL request.jwt.claims = '{claims}';"))
        yield db
    finally:
        db.close()