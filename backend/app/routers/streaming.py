"""Streaming and CEO Monitoring API routes."""

import json
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Agent, AgentRole, OperationalStatus, InfrastructureStatus, Task, TaskStatus, Project, ProjectStatus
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



@router.get("/ceo/updates")
async def get_ceo_updates(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """CEO briefing feed for the admin: alerts, project movement, task outcomes, and a periodic summary."""
    monitor = get_ceo_monitor(db)
    alerts = await monitor.get_health_alerts()

    agents_result = await db.execute(select(Agent).where(Agent.is_active == True))
    agents = list(agents_result.scalars().all())
    online_count = sum(1 for agent in agents if agent.infrastructure_status == InfrastructureStatus.ONLINE)

    projects_result = await db.execute(
        select(Project).order_by(desc(Project.updated_at)).limit(30)
    )
    projects = list(projects_result.scalars().all())
    active_projects = [
        project for project in projects
        if project.status not in {ProjectStatus.COMPLETED, ProjectStatus.FAILED}
    ]

    tasks_result = await db.execute(
        select(Task).order_by(desc(Task.created_at)).limit(30)
    )
    tasks = list(tasks_result.scalars().all())
    running_tasks = [task for task in tasks if task.status == TaskStatus.RUNNING]

    now = datetime.now(timezone.utc)
    updates = []
    for alert in alerts:
        updates.append({
            "id": f"alert:{alert.get('type')}:{alert.get('message')}",
            "kind": "alert",
            "severity": alert.get("severity", "warning"),
            "title": "Lucy needs your attention",
            "message": alert.get("message", "A platform alert needs attention."),
            "details": {key: value for key, value in alert.items() if key not in {"type", "severity", "message"}},
            "timestamp": now.isoformat(),
        })

    for task in tasks[:8]:
        if task.status not in {TaskStatus.COMPLETED, TaskStatus.FAILED}:
            continue
        updates.append({
            "id": f"task:{task.id}:{task.status.value}",
            "kind": "task",
            "severity": "success" if task.status == TaskStatus.COMPLETED else "warning",
            "title": f"Task #{task.id} {'finished' if task.status == TaskStatus.COMPLETED else 'failed'}",
            "message": (task.prompt or "")[:220],
            "details": {"task_id": task.id, "project_id": task.project_id},
            "timestamp": (task.completed_at or task.created_at or now).isoformat(),
        })

    for project in projects[:8]:
        updates.append({
            "id": f"project:{project.id}:{project.status.value}:{project.updated_at.isoformat() if project.updated_at else ''}",
            "kind": "project",
            "severity": "success" if project.status == ProjectStatus.COMPLETED else "warning" if project.status in {ProjectStatus.FAILED, ProjectStatus.ON_HOLD} else "info",
            "title": f"{project.title} · {project.status.value.replace('_', ' ')}",
            "message": (project.client_requirements or "")[:220],
            "details": {"project_id": project.id},
            "timestamp": (project.updated_at or project.created_at or now).isoformat(),
        })

    bucket = int(now.timestamp() // 300)
    updates.append({
        "id": f"briefing:{bucket}",
        "kind": "briefing",
        "severity": "info",
        "title": "Lucy's live briefing",
        "message": f"{online_count} of {len(agents)} teammates online · {len(active_projects)} active project(s) · {len(running_tasks)} task(s) running · {len(alerts)} alert(s).",
        "details": {
            "online_agents": online_count,
            "total_agents": len(agents),
            "active_projects": len(active_projects),
            "running_tasks": len(running_tasks),
            "alerts": len(alerts),
        },
        "timestamp": now.isoformat(),
    })

    updates.sort(key=lambda item: item["timestamp"], reverse=True)
    return updates[:limit]
