from sqlalchemy import Column, String, DateTime, JSON
from sqlalchemy.sql import func
from app.database import Base
 
 
class TrustLedgerEntry(Base):
    __tablename__ = "trust_ledger"

    # Auto-incrementing integer ID for ordering — we need strict ordering for hash chain
    entry_id = Column(String(20), primary_key=True)

    # What happened
    action_type = Column(String(50), nullable=False)
    # Possible values:
    #   complaint_filed       — new complaint submitted by citizen
    #   complaint_assigned    — officer assigned to complaint
    #   complaint_resolved    — officer marked complaint resolved
    #   citizen_confirmed     — citizen confirmed the fix worked
    #   citizen_disputed      — citizen said it's still broken
    #   moral_alert_sent      — Moral Alert fired to supervisor
    #   moral_alert_responded — supervisor responded to alert
    #   brief_acknowledged    — officer acknowledged morning brief
    #   strike_dispatched     — officer dispatched Strike List inspection
    #   prevention_credit     — officer earned prevention credit

    # Who did it
    actor_id = Column(String(20), nullable=False)   # user_id of citizen/officer/supervisor
    actor_role = Column(String(20), nullable=False)

    # What it's about
    entity_id = Column(String(30), nullable=False)  # complaint_id, alert_id, node_id etc
    entity_type = Column(String(30), nullable=False) # "complaint", "alert", "node", "brief"

    # Any extra data relevant to this action
    action_metadata = Column(JSON, nullable=True)
    # Examples:
    #   complaint_filed:    { "ward_id": "W7", "complaint_type": "Drainage" }
    #   complaint_resolved: { "resolution_notes": "Drain cleared" }
    #   citizen_disputed:   { "dispute_reason": "Water still dirty" }

    # The hash chain — makes the ledger tamper-evident
    entry_hash = Column(String(64), nullable=False)       # SHA-256 of THIS entry's content
    previous_hash = Column(String(64), nullable=False)    # SHA-256 of the PREVIOUS entry
    # If anyone modifies an old entry, the previous_hash of the next entry won't match
    # That breaks the chain — tampering is immediately detectable

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<LedgerEntry {self.entry_id} | {self.action_type} | {self.actor_id}>"
 