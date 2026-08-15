# File: app/models/schemas.py
from sqlalchemy import Column, String, Integer, Float, Date, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid
from app.core.database import Base

# ১. Tenant Table (কোম্পানি প্রোফাইল)
class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_name = Column(String(255), nullable=False) # e.g., 'Kadena Sportswear', 'Xin-Xehn Shoes'
    industry = Column(String(100)) # e.g., 'Apparel', 'Footwear'
    created_at = Column(DateTime(timezone=True), server_default=func.now())

# ২. Production Data (Multi-tenant)
class ProductionLog(Base):
    __tablename__ = "production_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    
    date = Column(Date, nullable=False)
    line_number = Column(String(50))
    product_type = Column(String(100)) # e.g., 'Gore-Tex Jacket' OR 'Leather Boots'
    
    target_qty = Column(Integer, default=0)
    actual_qty = Column(Integer, default=0)
    defect_qty = Column(Integer, default=0)
    
    estimated_loss_bdt = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())