import hashlib
import json
import secrets
import string
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from app.models.trust_ledger import TrustLedgerEntry


def _generate_id(length: int = 15) -> str:
    """Generate a random alphanumeric ID."""
    alphabet = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def _compute_hash(content: dict) -> str:
    """
    SHA-256 hash of a dict, serialized to JSON with sorted keys.
    Sorted keys ensure the same dict always produces the same hash
    regardless of insertion order.
    """
    serialized = json.dumps(content, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


async def append_ledger_entry(
    db: AsyncSession,
    action_type: str,
    actor_id: str,
    actor_role: str,
    entity_id: str,
    entity_type: str,
    metadata: dict = None,
) -> TrustLedgerEntry:
    """
    Append a new entry to the Trust Ledger.

    This is the ONLY way to write to the ledger.
    Never insert directly into the trust_ledger table.

    The hash chain works like this:
        Entry 1: previous_hash = "GENESIS" (first entry ever)
        Entry 2: previous_hash = entry_hash of Entry 1
        Entry 3: previous_hash = entry_hash of Entry 2
        ...
    If anyone modifies Entry 1, Entry 2's previous_hash won't match
    Entry 1's new hash → chain is broken → tampering detected.

    Args:
        db:           AsyncSession from FastAPI dependency injection
        action_type:  What happened (e.g. "complaint_filed")
        actor_id:     Who did it (user_id)
        actor_role:   Their role (citizen/officer/supervisor)
        entity_id:    What it's about (complaint_id, alert_id etc)
        entity_type:  Type of entity ("complaint", "alert", "node", "brief")
        metadata:     Any extra context as a dict

    Returns:
        The created TrustLedgerEntry

    Raises:
        Exception if the write fails — NEVER fails silently
    """
    try:
        # Step 1: Get the hash of the most recent entry (our "previous hash")
        result = await db.execute(
            select(TrustLedgerEntry)
            .order_by(desc(TrustLedgerEntry.created_at))
            .limit(1)
        )
        last_entry = result.scalar_one_or_none()

        if last_entry is None:
            # This is the very first entry ever — genesis block
            previous_hash = "GENESIS_NAGARMIRROR_TRUST_LEDGER"
        else:
            previous_hash = last_entry.entry_hash

        # Step 2: Build the content we're going to hash
        entry_id = _generate_id()
        timestamp = datetime.now(timezone.utc).isoformat()

        content_to_hash = {
            "entry_id": entry_id,
            "action_type": action_type,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "entity_id": entity_id,
            "entity_type": entity_type,
            "metadata": metadata or {},
            "previous_hash": previous_hash,
            "timestamp": timestamp,
        }

        # Step 3: Compute the hash of this entry's full content
        entry_hash = _compute_hash(content_to_hash)

        # Step 4: Write the entry to the database
        entry = TrustLedgerEntry(
            entry_id=entry_id,
            action_type=action_type,
            actor_id=actor_id,
            actor_role=actor_role,
            entity_id=entity_id,
            entity_type=entity_type,
            action_metadata=metadata or {},
            entry_hash=entry_hash,
            previous_hash=previous_hash,
        )

        db.add(entry)
        await db.flush()  # flush writes to DB within the transaction but doesn't commit yet
                          # the router's get_db() dependency commits after the request succeeds

        return entry

    except Exception as e:
        # NEVER fail silently — the Trust Ledger is the accountability backbone
        print(f"🚨 TRUST LEDGER WRITE FAILED: {e}")
        raise Exception(f"Trust Ledger write failed for action '{action_type}': {e}")