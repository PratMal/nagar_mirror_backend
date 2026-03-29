#!/usr/bin/env python3
"""
Seed complaints from teammate's complaints.json into our PostgreSQL database.
Run from nagar_mirror_backend directory:
    python3 seed/seed_complaints.py
"""

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text

# Map complaint types from JSON to our types
TYPE_MAP = {
    "roads": "Roads & Infrastructure",
    "water": "Water & Drainage",
    "waste": "Solid Waste & Sanitation", 
    "electricity": "Electricity & Utilities",
    "health": "Public Health & Environment",
    "safety": "Public Safety & Emergency",
    "encroachment": "Encroachment & Planning",
    "civic": "Civic Services & Administration",
}

# Map status from JSON to our enum
STATUS_MAP = {
    "open": "filed",
    "assigned": "assigned",
    "in_progress": "in_progress",
    "resolved": "resolved",
    "closed": "closed",
}


async def seed_complaints(count: int = 20):
    """Seed complaints into PostgreSQL."""
    
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        print("❌ DATABASE_URL not set in environment")
        return
    
    # Load complaints JSON
    json_path = Path(__file__).parent.parent.parent / "teammates_work/nagar_mirror/backend/ml/data/complaints.json"
    if not json_path.exists():
        print(f"❌ complaints.json not found at {json_path}")
        return
    
    with open(json_path) as f:
        all_complaints = json.load(f)
    
    print(f"📁 Loaded {len(all_complaints)} complaints from JSON")
    
    # Select diverse complaints (mix of types, severities, statuses)
    selected = []
    
    # Get high grief score complaints first (for alerts)
    high_grief = [c for c in all_complaints if c.get("grief_score", 0) >= 50]
    selected.extend(high_grief[:8])
    
    # Get some assigned/in_progress (for strike list)
    assigned = [c for c in all_complaints if c.get("status") in ["assigned", "in_progress"] and c not in selected]
    selected.extend(assigned[:6])
    
    # Get some open ones
    open_ones = [c for c in all_complaints if c.get("status") == "open" and c not in selected]
    selected.extend(open_ones[:6])
    
    # Trim to requested count
    selected = selected[:count]
    
    print(f"✅ Selected {len(selected)} diverse complaints")
    
    # Connect to database
    engine = create_async_engine(db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # First, ensure we have a demo citizen user to link complaints to
        citizen_check = await session.execute(
            text("SELECT user_id FROM users WHERE role = 'citizen' LIMIT 1")
        )
        citizen = citizen_check.fetchone()
        
        if not citizen:
            # Create a demo citizen
            await session.execute(text("""
                INSERT INTO users (user_id, name, email, phone, password_hash, role, ward_id)
                VALUES ('CITIZEN_DEMO01', 'Demo Citizen', 'citizen@demo.com', '+919999999999', 
                        '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4p5L2d5z5p5p5p5p', 'citizen', 'CP-01')
                ON CONFLICT (user_id) DO NOTHING
            """))
            citizen_id = "CITIZEN_DEMO01"
        else:
            citizen_id = citizen[0]
        
        # Check for demo officer
        officer_check = await session.execute(
            text("SELECT user_id FROM users WHERE role = 'officer' LIMIT 1")
        )
        officer = officer_check.fetchone()
        officer_id = officer[0] if officer else None
        
        inserted = 0
        for c in selected:
            complaint_id = c["id"].replace("CMP-", "CMP")[:15]  # Fit our 15 char limit
            
            # Map fields
            complaint_type = TYPE_MAP.get(c.get("type", "other"), "Other")
            status = STATUS_MAP.get(c.get("status", "open"), "filed")
            severity = min(max(c.get("severity", 3), 1), 5)
            grief_score = c.get("grief_score", 0)
            
            # Parse filed_at
            filed_at = c.get("filed_at")
            if filed_at:
                try:
                    filed_at = datetime.fromisoformat(filed_at.replace("Z", "+00:00"))
                except:
                    filed_at = datetime.now(timezone.utc)
            else:
                filed_at = datetime.now(timezone.utc)
            
            # Ward ID normalization
            ward_id = c.get("ward_id", "CP-01").replace("WARD-", "")[:15]
            
            try:
                await session.execute(text("""
                    INSERT INTO complaints (
                        complaint_id, description, complaint_type, severity,
                        lat, lng, ward_id, neo4j_node_id,
                        status, citizen_id, assigned_officer_id,
                        grief_score, filed_at
                    ) VALUES (
                        :complaint_id, :description, :complaint_type, :severity,
                        :lat, :lng, :ward_id, :neo4j_node_id,
                        :status, :citizen_id, :assigned_officer_id,
                        :grief_score, :filed_at
                    )
                    ON CONFLICT (complaint_id) DO UPDATE SET
                        grief_score = :grief_score,
                        status = :status
                """), {
                    "complaint_id": complaint_id,
                    "description": c.get("text_english") or c.get("subtype") or "Complaint",
                    "complaint_type": complaint_type,
                    "severity": severity,
                    "lat": c.get("lat", 28.6315),
                    "lng": c.get("lng", 77.2167),
                    "ward_id": ward_id,
                    "neo4j_node_id": c.get("infrastructure_node_hint"),
                    "status": status,
                    "citizen_id": citizen_id,
                    "assigned_officer_id": officer_id if status in ["assigned", "in_progress"] else None,
                    "grief_score": grief_score,
                    "filed_at": filed_at,
                })
                inserted += 1
                print(f"  ✓ {complaint_id}: {complaint_type[:20]} | Grief: {grief_score} | Status: {status}")
            except Exception as e:
                print(f"  ✗ {complaint_id}: {e}")
        
        await session.commit()
    
    print(f"\n✅ Seeded {inserted} complaints into PostgreSQL")
    print("   High grief (≥50): Good for Alerts")
    print("   Assigned/In Progress: Good for Strike List")


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    asyncio.run(seed_complaints(count))
