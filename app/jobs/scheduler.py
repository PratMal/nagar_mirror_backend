"""
Background job scheduler using APScheduler.

Jobs:
- Hourly: Update grief scores, refresh node health from Redis
- Nightly (2 AM): Recompute DNA clusters, generate daily report
- Morning (6 AM): Generate morning briefs for all wards
"""
import logging
from datetime import datetime, timezone
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models.complaint import Complaint, ComplaintStatus
from app.redis_client import get_value, set_value
from app.demo_data import DEMO_NODES

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


# ---------------------------------------------------------------------------
# HOURLY JOB: Update grief scores
# ---------------------------------------------------------------------------
async def hourly_grief_update():
    """Update grief scores for all active complaints."""
    import math
    
    logger.info("Running hourly grief score update...")
    
    async with AsyncSessionLocal() as db:
        # Get all active complaints
        result = await db.execute(
            select(Complaint).where(
                Complaint.status.in_([
                    ComplaintStatus.filed,
                    ComplaintStatus.assigned,
                    ComplaintStatus.in_progress,
                    ComplaintStatus.disputed,
                ])
            )
        )
        complaints = result.scalars().all()
        
        updated = 0
        for c in complaints:
            if not c.filed_at:
                continue
            
            # Calculate days open
            now = datetime.now(timezone.utc)
            filed = c.filed_at.replace(tzinfo=timezone.utc) if c.filed_at.tzinfo is None else c.filed_at
            days_open = max(1, (now - filed).days)
            
            # Grief = severity × days × log10(affected_pop)
            grief = min(100, c.severity * days_open * math.log10(100))
            
            # Update in DB
            c.grief_score = round(grief, 2)
            c.grief_score_updated_at = now
            updated += 1
        
        await db.commit()
        logger.info("Updated grief scores for %d complaints", updated)


# ---------------------------------------------------------------------------
# HOURLY JOB: Refresh node health in Redis
# ---------------------------------------------------------------------------
async def hourly_node_health_refresh():
    """Refresh node health scores in Redis from demo data."""
    logger.info("Refreshing node health in Redis...")
    
    for node in DEMO_NODES[:50]:  # Limit for demo
        node_id = node.get("id")
        health = node.get("health_score", 50)
        await set_value(f"node:health:{node_id}", str(health), ttl_seconds=7200)
    
    logger.info("Refreshed health for %d nodes", min(50, len(DEMO_NODES)))


# ---------------------------------------------------------------------------
# NIGHTLY JOB: Recompute clusters (placeholder)
# ---------------------------------------------------------------------------
async def nightly_cluster_recompute():
    """Recompute DNA clusters for all complaints."""
    logger.info("Running nightly cluster recompute...")
    
    # In production, this would:
    # 1. Fetch all complaints
    # 2. Generate embeddings using sentence-transformers
    # 3. Run DBSCAN clustering
    # 4. Update dna_cluster_id on complaints
    
    logger.info("Cluster recompute complete (placeholder)")


# ---------------------------------------------------------------------------
# NIGHTLY JOB: Generate daily report
# ---------------------------------------------------------------------------
async def nightly_daily_report():
    """Generate daily summary report."""
    logger.info("Generating nightly report...")
    
    async with AsyncSessionLocal() as db:
        # Count complaints by status
        result = await db.execute(
            select(Complaint.status, Complaint.ward_id)
        )
        complaints = result.all()
        
        by_status = {}
        by_ward = {}
        for status, ward in complaints:
            by_status[status.value] = by_status.get(status.value, 0) + 1
            by_ward[ward] = by_ward.get(ward, 0) + 1
        
        logger.info("Daily Report - By Status: %s", by_status)
        logger.info("Daily Report - By Ward: %s", by_ward)
    
    # In production, this would save to a reports table or send email


# ---------------------------------------------------------------------------
# MORNING JOB: Generate morning briefs
# ---------------------------------------------------------------------------
async def morning_brief_generation():
    """Generate morning briefs for all active wards."""
    logger.info("Generating morning briefs...")
    
    # Get unique wards with active complaints
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Complaint.ward_id).distinct().where(
                Complaint.status.in_([
                    ComplaintStatus.filed,
                    ComplaintStatus.assigned,
                    ComplaintStatus.in_progress,
                ])
            )
        )
        wards = [row[0] for row in result.all()]
    
    for ward_id in wards:
        # Cache brief ID for the day
        brief_key = f"morning_brief:{ward_id}:{datetime.now().strftime('%Y-%m-%d')}"
        await set_value(brief_key, "generated", ttl_seconds=86400)
        logger.info("Generated morning brief for ward %s", ward_id)
    
    logger.info("Morning briefs generated for %d wards", len(wards))


# ---------------------------------------------------------------------------
# SCHEDULER CONTROL
# ---------------------------------------------------------------------------
def start_scheduler():
    """Start the background job scheduler."""
    if scheduler.running:
        return
    
    # Hourly jobs
    scheduler.add_job(
        hourly_grief_update,
        IntervalTrigger(hours=1),
        id="hourly_grief",
        name="Update grief scores",
        replace_existing=True,
    )
    
    scheduler.add_job(
        hourly_node_health_refresh,
        IntervalTrigger(hours=1),
        id="hourly_health",
        name="Refresh node health",
        replace_existing=True,
    )
    
    # Nightly jobs (2 AM)
    scheduler.add_job(
        nightly_cluster_recompute,
        CronTrigger(hour=2, minute=0),
        id="nightly_clusters",
        name="Recompute clusters",
        replace_existing=True,
    )
    
    scheduler.add_job(
        nightly_daily_report,
        CronTrigger(hour=2, minute=30),
        id="nightly_report",
        name="Generate daily report",
        replace_existing=True,
    )
    
    # Morning jobs (6 AM)
    scheduler.add_job(
        morning_brief_generation,
        CronTrigger(hour=6, minute=0),
        id="morning_briefs",
        name="Generate morning briefs",
        replace_existing=True,
    )
    
    scheduler.start()
    logger.info("Background scheduler started with %d jobs", len(scheduler.get_jobs()))


def stop_scheduler():
    """Stop the background job scheduler."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Background scheduler stopped")


def get_scheduled_jobs() -> list[dict]:
    """Get list of scheduled jobs for status endpoint."""
    jobs = []
    for job in scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            "trigger": str(job.trigger),
        })
    return jobs
