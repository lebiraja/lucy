"""WebSocket endpoint for real-time log streaming."""

import asyncio
import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.services.logger import log_broadcaster

router = APIRouter(tags=["websocket"])


@router.websocket("/api/ws/logs")
async def websocket_global_logs(websocket: WebSocket):
    """Stream all logs globally via WebSocket."""
    await websocket.accept()
    queue = log_broadcaster.subscribe()

    # Send initial connection acknowledgment
    await websocket.send_text(json.dumps({
        "type": "connected",
        "message": "WebSocket connection established",
        "timestamp": asyncio.get_event_loop().time()
    }))

    try:
        while True:
            # Use wait_for with timeout to allow periodic connection checks
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=30.0)
                await websocket.send_text(payload)
            except asyncio.TimeoutError:
                # Send ping to keep connection alive
                await websocket.send_text(json.dumps({
                    "type": "heartbeat",
                    "message": "Connection alive",
                    "timestamp": asyncio.get_event_loop().time()
                }))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        log_broadcaster.unsubscribe(queue)


@router.websocket("/api/ws/logs/{task_id}")
async def websocket_task_logs(websocket: WebSocket, task_id: int):
    """Stream logs for a specific task via WebSocket."""
    await websocket.accept()
    queue = log_broadcaster.subscribe(task_id=task_id)

    # Send initial connection acknowledgment
    await websocket.send_text(json.dumps({
        "type": "connected",
        "task_id": task_id,
        "message": "WebSocket connection established",
        "timestamp": asyncio.get_event_loop().time()
    }))

    try:
        while True:
            # Use wait_for with timeout to allow periodic connection checks
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=30.0)
                await websocket.send_text(payload)
            except asyncio.TimeoutError:
                # Send ping to keep connection alive
                await websocket.send_text(json.dumps({
                    "type": "heartbeat",
                    "task_id": task_id,
                    "message": "Connection alive",
                    "timestamp": asyncio.get_event_loop().time()
                }))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        log_broadcaster.unsubscribe(queue, task_id=task_id)
