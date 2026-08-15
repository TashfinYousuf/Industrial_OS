# File: app/core/database.py
import os
import json
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv

load_dotenv()

# Supabase PostgreSQL Connection URL (Transaction Mode / Session Mode)
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(SQLALCHEMY_DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# ==========================================
# ENTERPRISE RLS DEPENDENCY INJECTION
# ==========================================
def get_tenant_db(tenant_id: str):
    """
    এই ফাংশনটি প্রতিটি API রিকোয়েস্টের জন্য একটি সিকিউর ডেটাবেস সেশন তৈরি করে।
    এটি রিয়েল-টাইমে PostgreSQL-এ tenant_id পুশ করে যাতে RLS পলিসি কাজ করে।
    """
    db = SessionLocal()
    try:
        # JWT Claims হিসেবে tenant_id সেট করা হচ্ছে (Supabase RLS-এর জন্য)
        claims = json.dumps({"tenant_id": tenant_id})
        db.execute(text(f"SET LOCAL request.jwt.claims = '{claims}';"))
        
        yield db
    finally:
        db.close()