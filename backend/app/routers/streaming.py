"""Streaming and CEO Monitoring API routes."""

import json
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Agent, AgentRole, OperationalStatus, InfrastructureStatus
from app.schemas import AgentWorkloadResponse
from app.services.streaming_service import get_streaming_manager
from app.services.ceo_monitor import get_ceo_monitor
from app.services.llm_client import chat_completion

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/streaming", tags=["streaming"])


@router.post("/{task_id}/stream")
async def stream_task_execution(
    task_id: int,
    agent_id: int,
    prompt: str,
    multi_chunk: bool = True,
    max_chunks: int = 10,
    temperature: float = 0.7,
    db: AsyncSession = Depends(get_db),
):
    """
    Stream task execution with unlimited tokens via multi-chunk generation.
    
    Uses Server-Sent Events (SSE) to stream real-time progress.
    
    Query Parameters:
    - task_id: Task identifier
    - agent_id: Agent to execute the task
    - prompt: Task prompt/instructions
    - multi_chunk: Enable automatic continuation for unlimited tokens
    - max_chunks: Maximum chunks to generate (multi_chunk mode)
    - temperature: Sampling temperature
    
    SSE Events:
    - chunk: New content chunk
    - progress: Progress update (0-1)
    - complete: Task completed
    - error: Error occurred
    """
    # Get agent
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    # Check agent is online
    if agent.infrastructure_status != InfrastructureStatus.ONLINE:
        raise HTTPException(status_code=400, detail="Agent is offline")
    
    # Get streaming manager
    stream_mgr = get_streaming_manager(db)
    
    # Prepare messages
    messages = [{"role": "user", "content": prompt}]
    
    # Create SSE stream
    async def generate():
        try:
            if multi_chunk:
                # Multi-chunk mode for unlimited tokens
                async for chunk in stream_mgr.stream_multi_chunk(
                    task_id=task_id,
                    agent=agent,
                    initial_prompt=prompt,
                    max_chunks=max_chunks,
                    temperature=temperature,
                ):
                    event_data = json.dumps(chunk, ensure_ascii=False)
                    yield f"data: {event_data}\n\n"
            else:
                # Single stream with checkpoint
                async for chunk in stream_mgr.stream_with_checkpoint(
                    task_id=task_id,
                    agent=agent,
                    messages=messages,
                    temperature=temperature,
                ):
                    event_data = json.dumps(chunk, ensure_ascii=False)
                    yield f"data: {event_data}\n\n"
            
        except Exception as e:
            logger.exception(f"Streaming failed for task {task_id}")
            error_data = json.dumps({
                "done": True,
                "error": str(e),
            })
            yield f"data: {error_data}\n\n"
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@router.get("/{task_id}/status")
async def get_stream_status(
    task_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get current streaming status for a task."""
    stream_mgr = get_streaming_manager(db)
    status = stream_mgr.get_stream_status(task_id)
    
    if not status:
        return {"task_id": task_id, "status": "not_active"}
    
    return status


@router.post("/{task_id}/cancel")
async def cancel_stream(
    task_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Cancel an active streaming task."""
    stream_mgr = get_streaming_manager(db)
    success = await stream_mgr.cancel_stream(task_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="No active stream found for this task")
    
    return {"success": True, "task_id": task_id, "message": "Stream cancelled"}


# ---------- CEO Monitoring Endpoints ----------

@router.get("/ceo/fleet-status")
async def get_ceo_fleet_status(
    db: AsyncSession = Depends(get_db),
):
    """
    CEO dashboard: Real-time fleet status.
    
    Shows all agents with their current status, workload, and active tasks.
    """
    monitor = get_ceo_monitor(db)
    status = await monitor.get_fleet_real_time_status()
    return status


@router.get("/ceo/agent/{agent_id}/status")
async def get_ceo_agent_status(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    CEO dashboard: Real-time status for a specific agent.
    
    Shows detailed agent status including streaming progress.
    """
    monitor = get_ceo_monitor(db)
    try:
        status = await monitor.get_agent_real_time_status(agent_id)
        return status
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/ceo/project/{project_id}/status")
async def get_ceo_project_status(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    CEO dashboard: Real-time status for a specific project.
    
    Shows all assignments, progress, and streaming tasks.
    """
    monitor = get_ceo_monitor(db)
    try:
        status = await monitor.get_project_real_time_status(project_id)
        return status
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/ceo/token-usage")
async def get_ceo_token_usage(
    db: AsyncSession = Depends(get_db),
):
    """
    CEO dashboard: Token usage and cost monitoring.
    
    Shows token consumption per agent and total costs.
    """
    monitor = get_ceo_monitor(db)
    usage = await monitor.get_token_usage_dashboard()
    return usage


@router.get("/ceo/alerts")
async def get_ceo_alerts(
    db: AsyncSession = Depends(get_db),
):
    """
    CEO dashboard: Health alerts requiring attention.
    
    Returns critical and warning alerts about:
    - Offline agents
    - Overloaded agents
    - Failed tasks
    - Stalled streams
    """
    monitor = get_ceo_monitor(db)
    alerts = await monitor.get_health_alerts()
    return alerts


@router.get("/ceo/dashboard")
async def get_ceo_complete_dashboard(
    db: AsyncSession = Depends(get_db),
):
    """
    CEO complete dashboard: All monitoring data in one call.
    
    Combines fleet status, token usage, and alerts.
    """
    monitor = get_ceo_monitor(db)
    
    # AsyncSession is not safe for concurrent statements on one request
    fleet_status = await monitor.get_fleet_real_time_status()
    token_usage = await monitor.get_token_usage_dashboard()
    alerts = await monitor.get_health_alerts()
    
    return {
        "fleet_status": fleet_status,
        "token_usage": token_usage,
        "alerts": alerts,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

