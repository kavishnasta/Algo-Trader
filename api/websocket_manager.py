"""
ProfitMax v5 — WebSocket Connection Manager
Broadcasts engine events to all connected dashboard clients.
"""
import json
from datetime import datetime
from typing import List
from fastapi import WebSocket
from loguru import logger


class ConnectionManager:
    """Manages WebSocket connections and broadcasts events."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WS client connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WS client disconnected. Total: {len(self.active_connections)}")

    async def broadcast(self, message: str):
        """Send message to all connected clients."""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                disconnected.append(connection)

        for conn in disconnected:
            self.disconnect(conn)

    async def emit_signal(self, signal_data: dict):
        """Emit a new signal event."""
        await self.broadcast(json.dumps({
            "type": "signal_generated",
            "data": signal_data,
            "timestamp": datetime.now().isoformat(),
        }))

    async def emit_fill(self, fill_data: dict):
        """Emit a trade fill event."""
        await self.broadcast(json.dumps({
            "type": "trade_filled",
            "data": fill_data,
            "timestamp": datetime.now().isoformat(),
        }))

    async def emit_pnl_update(self, pnl_data: dict):
        """Emit P&L update."""
        await self.broadcast(json.dumps({
            "type": "pnl_update",
            "data": pnl_data,
            "timestamp": datetime.now().isoformat(),
        }))

    async def emit_regime_change(self, regime: str):
        """Emit regime change event."""
        await self.broadcast(json.dumps({
            "type": "regime_change",
            "data": {"regime": regime},
            "timestamp": datetime.now().isoformat(),
        }))

    async def emit_circuit_breaker(self, reason: str):
        """Emit circuit breaker trip."""
        await self.broadcast(json.dumps({
            "type": "circuit_breaker_tripped",
            "data": {"reason": reason},
            "timestamp": datetime.now().isoformat(),
        }))
