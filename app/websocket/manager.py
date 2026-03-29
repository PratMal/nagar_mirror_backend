from fastapi import WebSocket
import json


class ConnectionManager:
    """
    Manages all active WebSocket connections.

    Officers connect with their ward_id.
    Events are broadcast to all officers watching the same ward.

    Structure of active_connections:
        {
            "ward_W7": [websocket1, websocket2],
            "ward_W3": [websocket3],
            "citizen_C8F3K9X2M1Q7T5W": [websocket4]  # for complaint status updates
        }
    """

    def __init__(self):
        # key = room identifier, value = list of connected WebSockets
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, room: str):
        """Accept a new WebSocket connection and add to room."""
        await websocket.accept()
        if room not in self.active_connections:
            self.active_connections[room] = []
        self.active_connections[room].append(websocket)
        print(f"🔌 WebSocket connected | room: {room} | total in room: {len(self.active_connections[room])}")

    def disconnect(self, websocket: WebSocket, room: str):
        """Remove a WebSocket when it disconnects."""
        if room in self.active_connections:
            self.active_connections[room].remove(websocket)
            if not self.active_connections[room]:
                del self.active_connections[room]
        print(f"🔌 WebSocket disconnected | room: {room}")

    async def broadcast_to_ward(self, ward_id: str, event: dict):
        """
        Push an event to ALL officers watching a specific ward.

        Called by:
        - complaint_service after filing → new_complaint event
        - hourly job after health score update → health_score_update event
        - grief_service after Moral Alert → moral_alert event
        - dna_service after cluster detected → cluster_detected event

        Usage:
            await manager.broadcast_to_ward("W7", {
                "event": "new_complaint",
                "complaint_id": "C8F3K9X2M1Q7T5W",
                "grief_score": 42.5,
                ...
            })
        """
        room = f"ward_{ward_id}"
        if room not in self.active_connections:
            return  # no officers online for this ward, that's fine

        message = json.dumps(event)
        dead_connections = []

        for websocket in self.active_connections[room]:
            try:
                await websocket.send_text(message)
            except Exception:
                # Connection died without proper disconnect — mark for cleanup
                dead_connections.append(websocket)

        # Clean up dead connections
        for ws in dead_connections:
            self.active_connections[room].remove(ws)

    async def send_to_citizen(self, citizen_id: str, event: dict):
        """
        Push an event to a specific citizen.
        Used for complaint status updates (resolved notification).

        Usage:
            await manager.send_to_citizen("USR_123", {
                "event": "complaint_resolved",
                "complaint_id": "C8F3K9X2M1Q7T5W",
                "message": "Your complaint has been marked resolved. Was it fixed?"
            })
        """
        room = f"citizen_{citizen_id}"
        if room not in self.active_connections:
            return  # citizen is offline, they'll see it as a notification later

        message = json.dumps(event)
        for websocket in self.active_connections[room]:
            try:
                await websocket.send_text(message)
            except Exception:
                pass


# Single global instance — imported everywhere that needs to push events
manager = ConnectionManager()