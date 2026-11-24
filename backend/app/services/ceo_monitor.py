"""
CEO Real-Time Monitoring Service.

Provides comprehensive monitoring capabilities for the CEO to track:
- All agent activities in real-time
- Task progress with streaming updates
- Token usage and costs
- Workload distribution
- Health status
- Performance metrics
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Agent, AgentRole, OperationalStatus, InfrastructureStatus, AgentState,
    Task, TaskStatus, Project, ProjectStatus,
    RoleAssignment, QualityRating,
)
from app.services.streaming_service import get_streaming_manager

logger = logging.getLogger(__name__)


class CeoMonitoringService:
    """Real-time monitoring service for CEO oversight."""
    
    def __init__(self, db_session: AsyncSession):
        self.db = db_session
    
    async def get_agent_real_time_status(self, agent_id: int) -> dict:
        """Get comprehensive real-time status for a single agent."""
        agent = await self.db.get(Agent, agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")
        
        # Get current task assignments
        result = await self.db.execute(
            select(RoleAssignment)
            .where(
                RoleAssignment.agent_id == agent_id,
                RoleAssignment.status.in_(["pending", "accepted", "in_progress"]),
            )
            .options(selectinload(RoleAssignment.task), selectinload(RoleAssignment.project))
        )
        active_assignments = list(result.scalars().all())
        
        # Get streaming status if active
        streaming_status = None
        for assignment in active_assignments:
            if assignment.task_id:
                stream_mgr = get_streaming_manager(self.db)
                status = stream_mgr.get_stream_status(assignment.task_id)
                if status:
                    streaming_status = status
                    break
        
        # Calculate workload
        total_active = len(active_assignments)
        max_concurrent = 10
        load_percentage = min(100, (total_active / max_concurrent) * 100)
        
        # Get recent performance
        result = await self.db.execute(
            select(func.avg(QualityRating.overall_score))
            .where(QualityRating.agent_id == agent_id)
        )
        avg_quality = result.scalar()
        
        return {
            "agent_id": agent_id,
            "agent_name": agent.name,
            "role": agent.role.value,
            "state": agent.state.value,
            "operational_status": agent.operational_status.value,
            "infrastructure_status": agent.infrastructure_status.value,
            "is_warm": agent.is_warm,
            "is_online": agent.infrastructure_status == InfrastructureStatus.ONLINE,
            "current_load": {
                "active_assignments": total_active,
                "load_percentage": round(load_percentage, 2),
                "available_capacity": load_percentage < 80,
            },
            "active_tasks": [
                {
                    "assignment_id": a.id,
                    "task_id": a.task_id,
                    "project_id": a.project_id,
                    "role": a.assigned_role.value,
                    "priority": a.priority,
                    "status": a.status,
                    "instructions": a.instructions[:200] if a.instructions else None,
                    "deadline": a.deadline.isoformat() if a.deadline else None,
                }
                for a in active_assignments
            ],
            "streaming_status": streaming_status,
            "performance": {
                "avg_response_time_ms": agent.avg_response_time_ms,
                "avg_quality_score": float(avg_quality) if avg_quality else None,
                "crash_count": agent.crash_count,
            },
            "model_info": {
                "model_name": agent.model_name,
                "endpoint": agent.endpoint,
                "temperature": agent.temperature,
                "max_tokens": agent.max_tokens,
                "context_window": agent.context_window_tokens,
            },
            "last_heartbeat": agent.last_heartbeat.isoformat() if agent.last_heartbeat else None,
            "last_checkpoint": agent.last_checkpoint,
        }
    
    async def get_fleet_real_time_status(self) -> dict:
        """Get real-time status for entire agent fleet."""
        # Get all active agents
        result = await self.db.execute(
            select(Agent)
            .where(Agent.is_active == True)
            .order_by(Agent.role, Agent.name)
        )
        agents = list(result.scalars().all())
        
        # Get status for each agent in parallel
        agent_statuses = []
        for agent in agents:
            try:
                status = await self.get_agent_real_time_status(agent.id)
                agent_statuses.append(status)
            except Exception as e:
                logger.error(f"Failed to get status for agent {agent.id}: {e}")
                agent_statuses.append({
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "error": str(e),
                })
        
        # Aggregate statistics
        total_agents = len(agents)
        online_count = sum(1 for a in agents if a.infrastructure_status == InfrastructureStatus.ONLINE)
        active_count = sum(1 for a in agents if a.state in [AgentState.ASSIGNED, AgentState.EXECUTING, AgentState.PLANNING])
        idle_count = sum(1 for a in agents if a.state == AgentState.IDLE)
        
        # Workload distribution
        total_active_tasks = sum(
            status["current_load"].get("active_assignments", 0)
            for status in agent_statuses
            if "current_load" in status
        )
        avg_load = sum(
            status.get("current_load", {}).get("load_percentage", 0)
            for status in agent_statuses
        ) / max(total_agents, 1)
        
        # Role breakdown
        by_role = {}
        for agent in agents:
            role = agent.role.value
            if role not in by_role:
                by_role[role] = {"total": 0, "online": 0, "active": 0}
            by_role[role]["total"] += 1
            if agent.infrastructure_status == InfrastructureStatus.ONLINE:
                by_role[role]["online"] += 1
            if agent.state in [AgentState.ASSIGNED, AgentState.EXECUTING]:
                by_role[role]["active"] += 1
        
        return {
            "summary": {
                "total_agents": total_agents,
                "online_count": online_count,
                "offline_count": total_agents - online_count,
                "active_count": active_count,
                "idle_count": idle_count,
                "total_active_tasks": total_active_tasks,
                "average_load_percentage": round(avg_load, 2),
            },
            "by_role": by_role,
            "agents": agent_statuses,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    
    async def get_project_real_time_status(self, project_id: int) -> dict:
        """Get real-time status for a specific project."""
        project = await self.db.get(Project, project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")
        
        # Get all role assignments for this project
        result = await self.db.execute(
            select(RoleAssignment)
            .where(RoleAssignment.project_id == project_id)
            .options(selectinload(RoleAssignment.agent), selectinload(RoleAssignment.task))
            .order_by(RoleAssignment.created_at)
        )
        assignments = list(result.scalars().all())
        
        # Get streaming status for active tasks
        streaming_tasks = []
        for assignment in assignments:
            if assignment.task_id and assignment.status == "in_progress":
                stream_mgr = get_streaming_manager(self.db)
                status = stream_mgr.get_stream_status(assignment.task_id)
                if status:
                    streaming_tasks.append(status)
        
        # Calculate progress
        total = len(assignments)
        completed = sum(1 for a in assignments if a.status == "completed")
        in_progress = sum(1 for a in assignments if a.status == "in_progress")
        pending = sum(1 for a in assignments if a.status == "pending")
        failed = sum(1 for a in assignments if a.status == "failed")
        
        progress_percentage = (completed / max(total, 1)) * 100
        
        # Get workload distribution for this project
        workload_by_agent = {}
        for assignment in assignments:
            agent_id = assignment.agent_id
            if agent_id not in workload_by_agent:
                workload_by_agent[agent_id] = {
                    "agent_name": assignment.agent.name if assignment.agent else "Unknown",
                    "assignments": 0,
                    "completed": 0,
                    "in_progress": 0,
                    "pending": 0,
                }
            workload_by_agent[agent_id]["assignments"] += 1
            workload_by_agent[agent_id][assignment.status] = \
                workload_by_agent[agent_id].get(assignment.status, 0) + 1
        
        return {
            "project_id": project_id,
            "project_title": project.title,
            "project_status": project.status.value,
            "progress": {
                "total_assignments": total,
                "completed": completed,
                "in_progress": in_progress,
                "pending": pending,
                "failed": failed,
                "progress_percentage": round(progress_percentage, 2),
            },
            "workload_distribution": workload_by_agent,
            "streaming_tasks": streaming_tasks,
            "assignments": [
                {
                    "assignment_id": a.id,
                    "agent_id": a.agent_id,
                    "agent_name": a.agent.name if a.agent else "Unknown",
                    "assigned_role": a.assigned_role.value,
                    "task_id": a.task_id,
                    "status": a.status,
                    "priority": a.priority,
                    "created_at": a.created_at.isoformat(),
                    "accepted_at": a.accepted_at.isoformat() if a.accepted_at else None,
                    "completed_at": a.completed_at.isoformat() if a.completed_at else None,
                }
                for a in assignments
            ],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    
    async def get_token_usage_dashboard(self) -> dict:
        """Get token usage dashboard for CEO cost monitoring."""
        result = await self.db.execute(select(Agent).where(Agent.is_active == True))
        agents = list(result.scalars().all())
        
        total_tokens = 0
        agent_usage = []
        
        for agent in agents:
            # Get token stats from last_checkpoint
            checkpoint = agent.last_checkpoint or {}
            if isinstance(checkpoint, dict):
                token_stats = checkpoint.get("token_stats", {})
            else:
                token_stats = {}
            
            tokens_used = token_stats.get("total_tokens", 0)
            total_tokens += tokens_used
            
            agent_usage.append({
                "agent_id": agent.id,
                "agent_name": agent.name,
                "role": agent.role.value,
                "tokens_used": tokens_used,
                "context_window": agent.context_window_tokens,
                "max_tokens": agent.max_tokens,
            })
        
        # Sort by usage
        agent_usage.sort(key=lambda x: x["tokens_used"], reverse=True)
        
        return {
            "total_tokens_used": total_tokens,
            "total_agents": len(agents),
            "average_tokens_per_agent": total_tokens // max(len(agents), 1),
            "top_consumers": agent_usage[:5],
            "agent_usage": agent_usage,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    
    async def get_health_alerts(self) -> list[dict]:
        """Get health alerts that CEO should know about."""
        alerts = []
        
        # Check for offline agents
        result = await self.db.execute(
            select(Agent)
            .where(
                Agent.is_active == True,
                Agent.infrastructure_status == InfrastructureStatus.OFFLINE,
            )
        )
        offline_agents = list(result.scalars().all())
        if offline_agents:
            alerts.append({
                "type": "offline_agents",
                "severity": "critical",
                "message": f"{len(offline_agents)} agents are offline",
                "affected_agents": [
                    {"id": a.id, "name": a.name, "role": a.role.value}
                    for a in offline_agents
                ],
            })
        
        # Check for overloaded agents (>90% load)
        result = await self.db.execute(
            select(Agent)
            .where(
                Agent.is_active == True,
                Agent.state.in_([AgentState.ASSIGNED, AgentState.EXECUTING]),
            )
        )
        busy_agents = list(result.scalars().all())
        
        overloaded = []
        for agent in busy_agents:
            # Count active assignments
            result = await self.db.execute(
                select(func.count(RoleAssignment.id))
                .where(
                    RoleAssignment.agent_id == agent.id,
                    RoleAssignment.status.in_(["pending", "accepted", "in_progress"]),
                )
            )
            active_count = result.scalar() or 0
            if active_count > 9:  # >90% of 10 max concurrent
                overloaded.append({
                    "id": agent.id,
                    "name": agent.name,
                    "active_tasks": active_count,
                })
        
        if overloaded:
            alerts.append({
                "type": "overloaded_agents",
                "severity": "warning",
                "message": f"{len(overloaded)} agents are overloaded (>90% capacity)",
                "affected_agents": overloaded,
            })
        
        # Check for failed tasks
        result = await self.db.execute(
            select(Task)
            .where(Task.status == TaskStatus.FAILED)
            .limit(10)
        )
        failed_tasks = list(result.scalars().all())
        if failed_tasks:
            alerts.append({
                "type": "failed_tasks",
                "severity": "warning",
                "message": f"{len(failed_tasks)} tasks have failed",
                "affected_tasks": [
                    {"id": t.id, "prompt": t.prompt[:100]}
                    for t in failed_tasks
                ],
            })
        
        # Check for stalled streams (no update in 5 minutes)
        five_min_ago = datetime.now(timezone.utc) - timedelta(minutes=5)
        result = await self.db.execute(
            select(Agent)
            .where(Agent.is_active == True)
        )
        agents = list(result.scalars().all())
        
        stalled_streams = []
        for agent in agents:
            checkpoint = agent.last_checkpoint
            if isinstance(checkpoint, dict):
                for key, value in checkpoint.items():
                    if isinstance(value, dict) and not value.get("is_complete"):
                        last_update = value.get("last_checkpoint_time")
                        if last_update:
                            try:
                                last_update_dt = datetime.fromisoformat(last_update.replace("Z", "+00:00"))
                                if last_update_dt < five_min_ago:
                                    stalled_streams.append({
                                        "agent_id": agent.id,
                                        "agent_name": agent.name,
                                        "task_key": key,
                                        "last_update": last_update,
                                    })
                            except Exception:
                                pass
        
        if stalled_streams:
            alerts.append({
                "type": "stalled_streams",
                "severity": "warning",
                "message": f"{len(stalled_streams)} streaming tasks appear stalled",
                "affected_streams": stalled_streams,
            })
        
        return alerts


def get_ceo_monitor(db_session: AsyncSession) -> CeoMonitoringService:
    """Get CEO monitoring service instance."""
    return CeoMonitoringService(db_session)
