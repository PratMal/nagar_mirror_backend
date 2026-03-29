from sqlalchemy import Column, String, Integer, Float, Enum, DateTime, JSON, ForeignKey, Text
from sqlalchemy.sql import func
import enum
from app.database import Base
 
 
class ComplaintStatus(str, enum.Enum):
    filed = "filed"
    assigned = "assigned"
    in_progress = "in_progress"
    resolved = "resolved"
    disputed = "disputed"
    closed = "closed"           # only set after citizen confirms fix
 
 
class ComplaintType(str, enum.Enum):
    roads = "Roads & Infrastructure"
    water = "Water & Drainage"
    waste = "Solid Waste & Sanitation"
    electricity = "Electricity & Utilities"
    health = "Public Health & Environment"
    encroachment = "Encroachment & Planning"
    safety = "Public Safety & Emergency"
    civic = "Civic Services & Administration"
    other = "Other"
 
 
class Complaint(Base):
    __tablename__ = "complaints"
 
    complaint_id = Column(String(15), primary_key=True)
 
    # --- Core fields ---
    description = Column(Text, nullable=False)
    complaint_type = Column(String(100), nullable=False)
    severity = Column(Integer, nullable=False)           # 1-5
 
    # --- Location ---
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    ward_id = Column(String(15), nullable=False)
    neo4j_node_id = Column(String(50), nullable=True)   # nearest infrastructure node
 
    # --- Status ---
    status = Column(Enum(ComplaintStatus), nullable=False, default=ComplaintStatus.filed)
 
    # --- People ---
    citizen_id = Column(String(15), ForeignKey("users.user_id"), nullable=False)
    assigned_officer_id = Column(String(15), ForeignKey("users.user_id"), nullable=True)
 
    # --- Media ---
    photo_url = Column(String(500), nullable=True)
    voice_recording_url = Column(String(500), nullable=True)
 
    # --- AI outputs (stored so we don't recompute on every GET) ---
    ai_classification = Column(JSON, nullable=True)
    # {
    #   "complaint_type": "Water & Drainage",
    #   "severity": 4,
    #   "department": "Jal Board",
    #   "entities": ["naali", "paani", "sadak"],
    #   "confidence": 0.91
    # }
 
    # --- DNA / Clustering ---
    dna_cluster_id = Column(String(15), nullable=True)
    complaint_embedding = Column(JSON, nullable=True)   # vector stored as JSON array
    # In production this would be pgvector's VECTOR type
    # We use JSON for simplicity — pgvector queries happen via raw SQL in the service
 
    # --- Historical match (cached after DNA matching runs) ---
    historical_match = Column(JSON, nullable=True)
    # {
    #   "case_id": "HIST_001",
    #   "similarity": 0.82,
    #   "summary": "Matches Aug 2022 Ajmal Khan waterlogging",
    #   "resolved_in_days": 6,
    #   "root_cause": "Drain SD-14 blockage"
    # }
 
    # --- Cascade chain (cached after Neo4j traversal) ---
    cascade_chain = Column(JSON, nullable=True)
    # [ { "node_id": "...", "failure_probability": 0.78, "timeline_days": 12 }, ... ]
 
    # --- Grief Score (live value stored here, also in Redis) ---
    grief_score = Column(Float, default=0.0)
    grief_score_updated_at = Column(DateTime(timezone=True), nullable=True)
 
    # --- SLA tracking ---
    sla_deadline = Column(DateTime(timezone=True), nullable=True)  # from Right to Service Act
    sla_breached = Column(Integer, default=0)        # 0 = no breach, 1 = breached
 
    # --- Resolution ---
    resolution_notes = Column(Text, nullable=True)
    dispute_reason = Column(Text, nullable=True)
 
    # --- Timestamps ---
    filed_at = Column(DateTime(timezone=True), server_default=func.now())
    assigned_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
 
    def __repr__(self):
        return f"<Complaint {self.complaint_id} | {self.complaint_type} | {self.status}>"