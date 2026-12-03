"""Project CRUD and workflow API routes."""

import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, async_session
from app.models import (
    Agent, AgentRole, OperationalStatus, InfrastructureStatus, AgentState,
    Project, ProjectStatus, ProjectModule, PlanningSession, AgentMessage, Task, TaskStep,
    TaskStatus, TaskChatMessage, AuditLog, MessageType, MessagePriority, RoleAssignment,
)
from app.schemas import (
    ProjectCreate, ProjectResponse, ProjectModuleResponse,
    PlanningSessionResponse, AgentMessageResponse, TaskResponse,
    ProjectStrategy, AgentAssignmentRequest, AgentAssignmentResult,
    AvailabilityNotification, ChatMessageCreate, ChatMessageResponse,
    WorkAllocationResponse, ProjectRoleSummary,
)

router = APIRouter(prefix="/api/projects", tags=["projects"])
logger = logging.getLogger(__name__)

# Keep references to in-flight workflow jobs so they are not GC-canceled.
_workflow_tasks: set[asyncio.Task] = set()


def _track_background_task(task: asyncio.Task) -> None:
    _workflow_tasks.add(task)
    task.add_done_callback(_workflow_tasks.discard)


async def _run_project_workflow(project_id: int, ceo_agent_id: int, requirements: str) -> None:
    """Run project workflow in the background and persist failures to project metadata."""
    from app.models import ProjectStatus
    from app.services.workflow_engine import create_project_workflow, ProjectState

    workflow = create_project_workflow()
    initial_state = ProjectState(
        project_id=project_id,
        ceo_agent_id=ceo_agent_id,
        status=ProjectStatus.PLANNING,
        requirements=requirements,
        architecture=None,
        workforce_estimate=None,
        planning_approved=False,
        agents_sufficient=False,
        modules=[],
        current_phase="planning",
        errors=[],
    )

    try:
        await workflow.ainvoke(initial_state)
    except Exception as exc:
        logger.exception("Workflow execution failed for project %s", project_id)
        async with async_session() as session:
            project = await session.get(Project, project_id)
            if project:
                project.status = ProjectStatus.FAILED
                task_metadata = dict(project.task_metadata or {})
                task_metadata["last_workflow_error"] = str(exc)
                task_metadata["last_workflow_error_at"] = datetime.now(timezone.utc).isoformat()
                project.task_metadata = task_metadata
                await session.commit()


async def _ensure_completion_report(
    db: AsyncSession, project: Project
) -> tuple[dict | None, dict | None]:
    """Generate and persist the CEO report/notification for completed projects if missing."""
    md = dict(project.task_metadata or {})
    report = md.get("completion_report")
    notification = md.get("ceo_notification")

    if report or project.status != ProjectStatus.COMPLETED:
        return report, notification

    modules_result = await db.execute(
        select(ProjectModule).where(ProjectModule.project_id == project.id)
    )
    modules = modules_result.scalars().all()
    tasks_result = await db.execute(
        select(Task)
        .where(Task.project_id == project.id)
        .order_by(Task.created_at.asc())
    )
    tasks = tasks_result.scalars().all()
    ceo_agent = await db.get(Agent, project.ceo_agent_id) if project.ceo_agent_id else None
    ceo_name = ceo_agent.name if ceo_agent else "CEO"
    generated_at = datetime.now(timezone.utc).isoformat()

    report = {
        "project_id": project.id,
        "title": project.title,
        "client_requirements": project.client_requirements,
        "status": "completed",
        "completed_at": project.completed_at.isoformat() if project.completed_at else None,
        "summary": {
            "total_modules": len(modules),
            "total_tasks": len(tasks),
            "completed_tasks": sum(1 for t in tasks if t.status == TaskStatus.COMPLETED),
            "failed_tasks": sum(1 for t in tasks if t.status == TaskStatus.FAILED),
        },
        "modules": [
            {
                "id": m.id,
                "name": m.name,
                "status": m.status.value if m.status else None,
                "technology": m.technology,
            }
            for m in modules
        ],
        "tasks": [
            {
                "id": t.id,
                "status": t.status.value if t.status else None,
                "strategy": t.strategy.value if t.strategy else None,
                "prompt": (t.prompt or "")[:300],
                "final_output": (t.final_output or "")[:2000],
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in tasks
        ],
        "generated_by": ceo_name,
        "generated_at": generated_at,
    }

    if not (notification or {}).get("notified"):
        notification = {
            "type": "client_request_satisfied",
            "notified": True,
            "notified_at": generated_at,
            "message": f"CEO {ceo_name}: Client request for '{project.title}' has been satisfied. Completion report generated.",
        }
        db.add(AgentMessage(
            sender_id=project.ceo_agent_id,
            receiver_id=None,
            project_id=project.id,
            message_type=MessageType.COMPLETION,
            payload={
                "notification_type": "client_request_satisfied",
                "title": project.title,
                "message": notification["message"],
                "report": report,
                "from": ceo_name,
            },
            priority=MessagePriority.HIGH,
            is_read=False,
        ))

    md["completion_report"] = report
    md["ceo_notification"] = notification
    project.task_metadata = md
    await db.commit()

    return report, notification


@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(data: ProjectCreate, db: AsyncSession = Depends(get_db)):
    """Submit a new client project. CEO agent will pick it up for processing."""
    # Find a CEO agent to assign
    result = await db.execute(
        select(Agent).where(
            Agent.role == AgentRole.CEO,
            Agent.is_active == True,
        ).limit(1)
    )
    ceo_agent = result.scalar_one_or_none()

    project = Project(
        title=data.title,
        client_requirements=data.client_requirements,
        deadline=data.deadline,
        status=ProjectStatus.INTAKE,
        ceo_agent_id=ceo_agent.id if ceo_agent else None,
    )
    db.add(project)
    await db.flush()
    await db.refresh(project)
    return project


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """List all projects."""
    result = await db.execute(
        select(Project)
        .order_by(Project.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("/{project_id}/modules", response_model=list[ProjectModuleResponse])
async def get_project_modules(project_id: int, db: AsyncSession = Depends(get_db)):
    """Get all modules for a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(ProjectModule)
        .where(ProjectModule.project_id == project_id)
        .order_by(ProjectModule.id)
    )
    return result.scalars().all()


@router.get("/{project_id}/planning", response_model=list[PlanningSessionResponse])
async def get_planning_sessions(project_id: int, db: AsyncSession = Depends(get_db)):
    """Get all planning sessions for a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(PlanningSession)
        .where(PlanningSession.project_id == project_id)
        .order_by(PlanningSession.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{project_id}/messages", response_model=list[AgentMessageResponse])
async def get_project_messages(
    project_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """Get all agent messages for a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(AgentMessage)
        .where(AgentMessage.project_id == project_id)
        .order_by(AgentMessage.timestamp.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/{project_id}/status")
async def get_project_status(project_id: int, db: AsyncSession = Depends(get_db)):
    """Get real-time project status with hierarchy breakdown."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Get modules
    modules_result = await db.execute(
        select(ProjectModule).where(ProjectModule.project_id == project_id)
    )
    modules = modules_result.scalars().all()

    # Calculate progress
    total_modules = len(modules)
    completed_modules = sum(1 for m in modules if m.status.value == "completed")
    progress_pct = round((completed_modules / total_modules * 100), 1) if total_modules > 0 else 0

    report, notification = await _ensure_completion_report(db, project)

    return {
        "project_id": project.id,
        "title": project.title,
        "status": project.status.value,
        "progress_percent": progress_pct,
        "total_modules": total_modules,
        "completed_modules": completed_modules,
        "ceo_agent_id": project.ceo_agent_id,
        "required_agents": project.required_agents,
        "deadline": project.deadline.isoformat() if project.deadline else None,
        "ceo_notified": bool((notification or {}).get("notified")),
        "client_request_satisfied": project.status == ProjectStatus.COMPLETED,
        "ceo_notification": notification,
        "completion_report_available": bool(report),
    }


@router.get("/{project_id}/tasks", response_model=list[TaskResponse])
async def get_project_tasks(project_id: int, db: AsyncSession = Depends(get_db)):
    """Get all orchestration tasks for a project, including per-step agent details."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(Task)
        .options(selectinload(Task.steps).joinedload(TaskStep.agent))
        .where(Task.project_id == project_id)
        .order_by(Task.created_at.desc())
    )
    tasks = result.scalars().all()

    response = []
    for task in tasks:
        task_resp = TaskResponse.model_validate(task)
        # Step agents are included via joinedload; add extra fields for client convenience.
        for step in task_resp.steps:
            if step.agent_id is not None:
                orm_step = next((s for s in task.steps if s.id == step.id), None)
                if orm_step and orm_step.agent:
                    step.agent_name = orm_step.agent.name
                    step.agent_role = orm_step.agent.role.value
        response.append(task_resp)

    return response


@router.post("/{project_id}/assign-ceo")
async def assign_ceo(project_id: int, ceo_agent_id: int, db: AsyncSession = Depends(get_db)):
    """Assign a specific CEO agent to a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    agent = await db.get(Agent, ceo_agent_id)
    if not agent or agent.role != AgentRole.CEO:
        raise HTTPException(status_code=400, detail="Invalid CEO agent ID provided.")
        
    project.ceo_agent_id = ceo_agent_id
    await db.commit()
    return {"status": "success", "ceo_agent_id": ceo_agent_id}


@router.post("/{project_id}/start-planning")
async def start_planning(project_id: int, db: AsyncSession = Depends(get_db)):
    """Trigger planning workflow as a background job and return immediately."""
    from app.models import ProjectStatus
    
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not project.ceo_agent_id:
        raise HTTPException(status_code=400, detail="Project requires a CEO to start planning.")

    if project.status in {
        ProjectStatus.PLANNING,
        ProjectStatus.PLANNING_REVIEW,
        ProjectStatus.TECHNICAL_STRATEGY,
        ProjectStatus.IN_PROGRESS,
        ProjectStatus.MONITORING,
    }:
        return {
            "status": "accepted",
            "project_id": project_id,
            "message": f"Project is already in workflow stage '{project.status.value}'.",
        }

    if project.status in {ProjectStatus.COMPLETED, ProjectStatus.FAILED}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot start planning for a project in '{project.status.value}' state.",
        )

    # Update project status
    project.status = ProjectStatus.PLANNING
    task_metadata = dict(project.task_metadata or {})
    task_metadata["planning_requested_at"] = datetime.now(timezone.utc).isoformat()
    project.task_metadata = task_metadata
    await db.commit()

    workflow_task = asyncio.create_task(
        _run_project_workflow(
            project_id=project_id,
            ceo_agent_id=project.ceo_agent_id,
            requirements=project.client_requirements,
        )
    )
    _track_background_task(workflow_task)

    return {
        "status": "accepted",
        "project_id": project_id,
        "message": "Planning workflow started in background. Track progress via project status/logs.",
    }


# ---------- Agent Assignment & Strategy Endpoints ----------

@router.post("/{project_id}/select-strategy", response_model=dict)
async def select_project_strategy(
    project_id: int,
    strategy: ProjectStrategy,
    db: AsyncSession = Depends(get_db),
):
    """CEO selects strategy for a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Store strategy in project metadata
    if project.task_metadata is None:
        project.task_metadata = {}
    
    project.task_metadata["strategy"] = strategy.model_dump()
    project.task_metadata["priority"] = strategy.priority
    project.task_metadata["estimated_duration_days"] = strategy.estimated_duration_days
    
    await db.commit()
    await db.refresh(project)

    # Log audit trail
    audit = AuditLog(
        agent_id=project.ceo_agent_id,
        action_type="strategy_selected",
        entity_type="project",
        entity_id=project_id,
        task_metadata=strategy.model_dump(),
    )
    db.add(audit)
    await db.commit()

    return {
        "status": "success",
        "project_id": project_id,
        "strategy": strategy.strategy_type.value,
        "priority": strategy.priority,
    }


@router.post("/{project_id}/assign-agents", response_model=AgentAssignmentResult)
async def assign_agents_to_project(
    project_id: int,
    assignment: AgentAssignmentRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    CEO assigns agents to a project manually.
    If agents are not available, returns warning with insufficient agents.
    """
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    assigned_agents = []
    unassigned_agents = []
    warnings = []

    for agent_assignment in assignment.agents:
        agent = await db.get(Agent, agent_assignment.agent_id)
        if not agent:
            unassigned_agents.append({
                "agent_id": agent_assignment.agent_id,
                "reason": "Agent not found",
            })
            continue

        # Check if agent is available
        if agent.operational_status != OperationalStatus.ACTIVE:
            unassigned_agents.append({
                "agent_id": agent_assignment.agent_id,
                "reason": f"Agent is {agent.operational_status.value}",
            })
            warnings.append(f"Agent {agent.name} is {agent.operational_status.value}")
            continue

        if agent.infrastructure_status != InfrastructureStatus.ONLINE:
            unassigned_agents.append({
                "agent_id": agent_assignment.agent_id,
                "reason": "Agent is offline",
            })
            warnings.append(f"Agent {agent.name} is offline")
            continue

        # Assign agent to project
        agent.state = AgentState.ASSIGNED
        agent.operational_status = OperationalStatus.ACTIVE
        
        # If agent is CEO, assign to project
        if agent.role == AgentRole.CEO:
            project.ceo_agent_id = agent.id
        
        assigned_agents.append({
            "agent_id": agent.id,
            "agent_name": agent.name,
            "role": agent.role.value,
            "assigned_role": agent_assignment.role_on_project or agent.role.value,
        })

    # Apply strategy if provided
    if assignment.strategy:
        if project.task_metadata is None:
            project.task_metadata = {}
        project.task_metadata["strategy"] = assignment.strategy.model_dump()

    await db.commit()

    # Send notification if there are unassigned agents
    if unassigned_agents:
        notification = {
            "notification_type": "insufficient_agents",
            "project_id": project_id,
            "project_title": project.title,
            "message": f"Could not assign {len(unassigned_agents)} agent(s) to project",
            "timestamp": project.created_at.isoformat() if project.created_at else None,
        }
        # Store as project message
        msg = AgentMessage(
            project_id=project_id,
            message_type=MessageType.ADMIN_ALERT,
            priority=MessagePriority.HIGH,
            payload=notification,
        )
        db.add(msg)
        await db.commit()

    return AgentAssignmentResult(
        project_id=project_id,
        assigned_agents=assigned_agents,
        unassigned_agents=unassigned_agents,
        warnings=warnings,
    )


@router.post("/{project_id}/auto-assign-agents", response_model=AgentAssignmentResult)
async def auto_assign_idle_agents(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Auto-assign idle agents to a project.
    Prioritizes warm, online agents in IDLE state.
    """
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Get required roles from project metadata or planning
    required_roles = project.required_agents or {}
    if not required_roles:
        # Default: need 1 CEO, 1 CTO, 2 managers, 5 employees
        required_roles = {
            "ceo": 1,
            "cto": 1,
            "manager": 2,
            "employee": 5,
        }

    assigned_agents = []
    unassigned_roles = []
    auto_assigned_count = 0

    for role_name, needed_count in required_roles.items():
        try:
            role = AgentRole(role_name.lower())
        except ValueError:
            unassigned_roles.append({"role": role_name, "reason": "Invalid role"})
            continue

        # Find idle agents with this role
        result = await db.execute(
            select(Agent)
            .where(
                Agent.role == role,
                Agent.operational_status == OperationalStatus.ACTIVE,
                Agent.infrastructure_status == InfrastructureStatus.ONLINE,
                Agent.state == AgentState.IDLE,
            )
            .order_by(Agent.is_warm.desc(), Agent.created_at.asc())
            .limit(needed_count)
        )
        available_agents = result.scalars().all()

        assigned_count = len(available_agents)
        missing_count = needed_count - assigned_count

        for agent in available_agents:
            agent.state = AgentState.ASSIGNED
            assigned_agents.append({
                "agent_id": agent.id,
                "agent_name": agent.name,
                "role": agent.role.value,
                "auto_assigned": True,
            })
            auto_assigned_count += 1

        if missing_count > 0:
            unassigned_roles.append({
                "role": role_name,
                "needed": needed_count,
                "assigned": assigned_count,
                "missing": missing_count,
            })

    # If CEO not assigned, find any available CEO
    if not project.ceo_agent_id:
        ceo_result = await db.execute(
            select(Agent)
            .where(
                Agent.role == AgentRole.CEO,
                Agent.operational_status == OperationalStatus.ACTIVE,
                Agent.infrastructure_status == InfrastructureStatus.ONLINE,
            )
            .limit(1)
        )
        ceo = ceo_result.scalar_one_or_none()
        if ceo:
            ceo.state = AgentState.ASSIGNED
            project.ceo_agent_id = ceo.id
            assigned_agents.append({
                "agent_id": ceo.id,
                "agent_name": ceo.name,
                "role": "ceo",
                "auto_assigned": True,
            })

    await db.commit()

    # Send notification to CEO about auto-assignment
    if auto_assigned_count > 0:
        notification = {
            "notification_type": "auto_assigned",
            "project_id": project_id,
            "project_title": project.title,
            "message": f"Auto-assigned {auto_assigned_count} idle agent(s) to project",
            "available_agents": assigned_agents,
            "required_roles": required_roles,
            "timestamp": project.created_at.isoformat() if project.created_at else None,
        }
        
        # Create audit log
        audit = AuditLog(
            agent_id=project.ceo_agent_id,
            action_type="auto_assign_agents",
            entity_type="project",
            entity_id=project_id,
            task_metadata=notification,
        )
        db.add(audit)
        
        # Create message
        msg = AgentMessage(
            project_id=project_id,
            message_type=MessageType.STATUS_REPORT,
            priority=MessagePriority.NORMAL,
            payload=notification,
        )
        db.add(msg)

    # Warn if roles couldn't be filled
    warnings = []
    if unassigned_roles:
        for unassigned in unassigned_roles:
            warnings.append(
                f"Role {unassigned['role']}: needed {unassigned.get('needed', 1)}, "
                f"assigned {unassigned.get('assigned', 0)}, "
                f"missing {unassigned.get('missing', 1)}"
            )
        
        # Send insufficient agents alert
        if project.ceo_agent_id:
            alert = {
                "notification_type": "insufficient_agents",
                "project_id": project_id,
                "project_title": project.title,
                "message": "Insufficient agents available for required roles",
                "required_roles": required_roles,
                "timestamp": project.created_at.isoformat() if project.created_at else None,
            }
            msg = AgentMessage(
                project_id=project_id,
                receiver_id=project.ceo_agent_id,
                message_type=MessageType.ADMIN_ALERT,
                priority=MessagePriority.HIGH,
                payload=alert,
            )
            db.add(msg)

    await db.commit()

    return AgentAssignmentResult(
        project_id=project_id,
        assigned_agents=assigned_agents,
        unassigned_agents=unassigned_roles,
        warnings=warnings,
        auto_assigned=True,
    )


@router.get("/{project_id}/availability-check")
async def check_agent_availability(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Check agent availability for a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    required_roles = project.required_agents or {
        "ceo": 1, "cto": 1, "manager": 2, "employee": 5,
    }

    availability = {}
    available_agents = []

    for role_name, needed_count in required_roles.items():
        try:
            role = AgentRole(role_name.lower())
        except ValueError:
            continue

        result = await db.execute(
            select(Agent)
            .where(
                Agent.role == role,
                Agent.operational_status == OperationalStatus.ACTIVE,
                Agent.infrastructure_status == InfrastructureStatus.ONLINE,
                Agent.state.in_([AgentState.IDLE, AgentState.COMPLETED]),
            )
        )
        agents = result.scalars().all()

        availability[role_name] = {
            "needed": needed_count,
            "available": len(agents),
            "sufficient": len(agents) >= needed_count,
        }

        for agent in agents:
            available_agents.append({
                "id": agent.id,
                "name": agent.name,
                "role": agent.role.value,
                "state": agent.state.value,
                "is_warm": agent.is_warm,
            })

    # Check if all roles are satisfied
    all_sufficient = all(v["sufficient"] for v in availability.values())
    
    insufficient_roles = [
        role for role, data in availability.items() 
        if not data["sufficient"]
    ]

    return {
        "project_id": project_id,
        "project_title": project.title,
        "all_roles_satisfied": all_sufficient,
        "availability": availability,
        "insufficient_roles": insufficient_roles,
        "available_agents": available_agents,
        "total_available": len(available_agents),
        "total_needed": sum(required_roles.values()),
    }


@router.get("/{project_id}/notifications")
async def get_project_notifications(
    project_id: int,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """Get all notifications/alerts for a project (for CEO dashboard)."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(AgentMessage)
        .where(
            AgentMessage.project_id == project_id,
            AgentMessage.message_type.in_([
                MessageType.ADMIN_ALERT,
                MessageType.STATUS_REPORT,
                MessageType.PROGRESS_UPDATE,
            ]),
        )
        .order_by(AgentMessage.timestamp.desc())
        .limit(limit)
    )
    messages = result.scalars().all()

    return [
        {
            "id": msg.id,
            "type": msg.message_type.value,
            "priority": msg.priority.value,
            "payload": msg.payload,
            "timestamp": msg.timestamp.isoformat(),
            "is_read": msg.is_read,
        }
        for msg in messages
    ]


# ---------- Task Chat Endpoints ----------

@router.get("/{project_id}/tasks/{task_id}/chat")
async def get_task_chat(
    project_id: int,
    task_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    """Get chat messages for a task."""
    # Verify project
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Verify task belongs to project
    task = await db.get(Task, task_id)
    if not task or task.project_id != project_id:
        raise HTTPException(status_code=404, detail="Task not found")

    result = await db.execute(
        select(TaskChatMessage)
        .where(TaskChatMessage.task_id == task_id)
        .order_by(TaskChatMessage.created_at.desc())
        .limit(limit)
    )
    messages = result.scalars().all()

    response = []
    for msg in messages:
        response.append({
            "id": msg.id,
            "task_id": msg.task_id,
            "sender_id": msg.sender_id,
            "sender_name": msg.sender.name if msg.sender else None,
            "sender_role": msg.sender.role.value if msg.sender else None,
            "message": msg.message,
            "message_type": msg.message_type,
            "timestamp": msg.created_at.isoformat(),
        })

    return list(reversed(response))  # Return in chronological order


@router.post("/{project_id}/tasks/{task_id}/chat", response_model=ChatMessageResponse)
async def send_task_chat_message(
    project_id: int,
    task_id: int,
    chat_msg: ChatMessageCreate,
    db: AsyncSession = Depends(get_db),
):
    """Send a chat message on a task page."""
    # Verify project
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Verify task belongs to project
    task = await db.get(Task, task_id)
    if not task or task.project_id != project_id:
        raise HTTPException(status_code=404, detail="Task not found")

    # Verify sender if provided
    sender = None
    if chat_msg.sender_id:
        sender = await db.get(Agent, chat_msg.sender_id)
        if not sender:
            raise HTTPException(status_code=404, detail="Sender agent not found")

    # Create chat message
    message = TaskChatMessage(
        task_id=task_id,
        sender_id=chat_msg.sender_id,
        message=chat_msg.message,
        message_type=chat_msg.message_type,
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)

    return ChatMessageResponse(
        id=message.id,
        task_id=message.task_id,
        sender_id=message.sender_id,
        sender_name=sender.name if sender else None,
        sender_role=sender.role.value if sender else None,
        message=message.message,
        message_type=message.message_type,
        timestamp=message.created_at,
    )


# ---------- Role-Based Workflow Triggers ----------

@router.post("/{project_id}/trigger-role-allocation", response_model=WorkAllocationResponse)
async def trigger_role_allocation(
    project_id: int,
    auto_assign: bool = True,
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger role allocation workflow for a project.
    
    This is called when:
    - CEO approves the project plan
    - Project moves from PLANNING_REVIEW to TECHNICAL_STRATEGY
    - Manual trigger from CEO dashboard
    
    If auto_assign=True, uses LLM to automatically assign agents to roles.
    If auto_assign=False, creates pending assignments for CEO manual review.
    """
    from app.services.role_allocator import get_role_allocator
    from app.agents.ceo_agent import CeoAgentManager
    
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Get planning session to extract workforce estimate
    result = await db.execute(
        select(PlanningSession)
        .where(PlanningSession.project_id == project_id)
        .order_by(PlanningSession.created_at.desc())
        .limit(1)
    )
    planning_session = result.scalar_one_or_none()
    
    if not planning_session:
        raise HTTPException(
            status_code=400,
            detail="No planning session found. Complete planning phase first."
        )
    
    # Get workforce estimate from planning
    workforce_estimate = planning_session.workforce_estimate or {}
    
    # Find CEO agent
    ceo_result = await db.execute(
        select(Agent).where(
            Agent.role == AgentRole.CEO,
            Agent.is_active == True,
            Agent.operational_status == OperationalStatus.ACTIVE,
            Agent.infrastructure_status == InfrastructureStatus.ONLINE,
        ).limit(1)
    )
    ceo_agent = ceo_result.scalar_one_or_none()
    
    if not ceo_agent:
        raise HTTPException(
            status_code=400,
            detail="No active CEO agent available for role allocation"
        )
    
    # Initialize CEO manager for LLM decisions
    ceo_manager = CeoAgentManager(ceo_agent)
    allocator = get_role_allocator(db)
    
    # Get available agents
    available_result = await db.execute(
        select(Agent).where(
            Agent.is_active == True,
            Agent.operational_status == OperationalStatus.ACTIVE,
            Agent.infrastructure_status == InfrastructureStatus.ONLINE,
            Agent.state.in_([AgentState.IDLE, AgentState.COMPLETED]),
        )
    )
    available_agents = list(available_result.scalars().all())
    
    # Use LLM to decide allocation strategy
    allocation_decision = await ceo_manager.decide_work_allocation(
        project=project,
        workforce_estimate=workforce_estimate,
        available_agents=[
            {"id": a.id, "name": a.name, "role": a.role.value, "model": a.model_name}
            for a in available_agents
        ],
    )
    
    logger.info(f"Role allocation triggered for project {project.title}")
    logger.info(f"Strategy: {allocation_decision.strategy}")
    logger.info(f"Required roles: {allocation_decision.required_roles}")
    
    # Create assignments
    successful = []
    failed = []
    warnings = []
    
    for role_str in allocation_decision.required_roles:
        try:
            role = AgentRole(role_str)
        except ValueError:
            warnings.append(f"Invalid role: {role_str}")
            continue
        
        # Find agents for this role
        role_agents = [a for a in available_agents if a.role == role]
        
        if not role_agents:
            warnings.append(f"No available agents for role: {role}")
            continue
        
        if auto_assign:
            # Use LLM to select best agent
            task_description = f"Work on {project.title} - {allocation_decision.special_instructions.get(role_str, 'General project tasks')}"
            
            selection = await ceo_manager.select_agent_for_role(
                role=role,
                task_description=task_description,
                available_agents=role_agents,
                project_context=project.client_requirements[:500] if project.client_requirements else None,
            )
            
            if selection:
                try:
                    assignment = await allocator.allocate_work(
                        agent_id=selection.agent_id,
                        role=role,
                        project_id=project_id,
                        priority=selection.priority,
                        instructions=selection.reasoning,
                        assigned_by=ceo_agent.id,
                    )
                    successful.append(assignment)
                except Exception as e:
                    logger.exception(f"Failed to create assignment for role {role}")
                    failed.append({"role": role_str, "error": str(e)})
        else:
            # Create pending assignments for all agents in this role (CEO will review)
            for agent in role_agents[:workforce_estimate.get(role_str, 1)]:
                try:
                    assignment = await allocator.allocate_work(
                        agent_id=agent.id,
                        role=role,
                        project_id=project_id,
                        priority="normal",
                        instructions=f"Pending CEO review for role: {role_str}",
                        assigned_by=ceo_agent.id,
                    )
                    successful.append(assignment)
                except Exception as e:
                    failed.append({"role": role_str, "agent_id": agent.id, "error": str(e)})
    
    # Update project status
    if successful:
        project.status = ProjectStatus.TECHNICAL_STRATEGY
        await db.commit()
    
    # Convert to responses
    assignments = [
        {
            "id": a.id,
            "agent_id": a.agent_id,
            "agent_name": a.agent.name if a.agent else "Unknown",
            "agent_role": a.agent.role if a.agent else a.assigned_role,
            "task_id": a.task_id,
            "project_id": a.project_id,
            "assigned_role": a.assigned_role,
            "priority": a.priority,
            "deadline": a.deadline,
            "instructions": a.instructions,
            "status": a.status,
            "created_at": a.created_at,
            "accepted_at": a.accepted_at,
            "completed_at": a.completed_at,
        }
        for a in successful
    ]
    
    return WorkAllocationResponse(
        project_id=project_id,
        total_allocations=len(allocation_decision.required_roles),
        successful_allocations=len(successful),
        failed_allocations=len(failed),
        assignments=assignments,
        warnings=warnings,
    )


@router.get("/{project_id}/role-assignments", response_model=ProjectRoleSummary)
async def get_project_role_assignments(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Get all role assignments for a project.
    
    This provides the CEO with visibility into:
    - Who is assigned to what role
    - Assignment status (pending, accepted, in_progress, completed)
    - Workload distribution
    """
    from app.services.role_allocator import get_role_allocator
    
    allocator = get_role_allocator(db)
    
    try:
        summary = await allocator.get_project_role_summary(project_id)
        return summary
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{project_id}/rebalance-workload", response_model=dict)
async def rebalance_project_workload(
    project_id: int,
    max_load_threshold: float = 80.0,
    db: AsyncSession = Depends(get_db),
):
    """
    Rebalance workload across agents for a project.
    
    Identifies overloaded agents and redistributes their tasks
    to agents with lower workload.
    """
    from app.services.role_allocator import get_role_allocator
    
    allocator = get_role_allocator(db)
    
    try:
        actions = await allocator.rebalance_workload(
            project_id=project_id,
            max_load_threshold=max_load_threshold,
        )
        
        return {
            "success": True,
            "project_id": project_id,
            "rebalanced_count": len(actions),
            "actions": actions,
            "message": f"Rebalanced {len(actions)} assignments" if actions else "No rebalancing needed",
        }
    except Exception as e:
        logger.exception("Failed to rebalance workload")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{project_id}/accept-all-assignments", response_model=dict)
async def accept_all_pending_assignments(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Accept all pending assignments for a project.
    
    This is a convenience endpoint for the CEO to quickly
    start work on all assigned roles at once.
    """
    from app.services.role_allocator import get_role_allocator
    
    allocator = get_role_allocator(db)
    
    # Get all pending assignments for this project
    result = await db.execute(
        select(RoleAssignment).where(
            RoleAssignment.project_id == project_id,
            RoleAssignment.status == "pending",
        )
    )
    pending_assignments = list(result.scalars().all())
    
    accepted_count = 0
    for assignment in pending_assignments:
        try:
            await allocator.accept_assignment(assignment.id)
            accepted_count += 1
        except Exception as e:
            logger.error(f"Failed to accept assignment {assignment.id}: {e}")
    
    return {
        "success": True,
        "project_id": project_id,
        "accepted_count": accepted_count,
        "total_pending": len(pending_assignments),
        "message": f"Accepted {accepted_count}/{len(pending_assignments)} assignments",
    }


# ---------- CEO Complete Workflow Endpoints ----------

@router.post("/{project_id}/execute-workflow", response_model=dict)
async def execute_ceo_complete_workflow(
    project_id: int,
    auto_approve: bool = True,
    ceo_agent_id: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Execute complete CEO workflow for a project.
    
    This endpoint automates the entire process:
    1. CEO analyzes client requirements
    2. Creates planning session (Level 0.5 agents)
    3. Reviews and approves plan
    4. Automatically assigns roles to agents (with multi-role support)
    5. Starts execution
    
    Args:
        project_id: Project to process
        auto_approve: Auto-approve planning without manual review
        ceo_agent_id: Optional CEO agent ID (auto-detect if not provided)
    
    Returns:
        Complete workflow execution results
    """
    from app.services.ceo_workflow import get_ceo_workflow_manager
    
    workflow_manager = get_ceo_workflow_manager(db)
    
    try:
        result = await workflow_manager.execute_complete_workflow(
            project_id=project_id,
            ceo_agent_id=ceo_agent_id,
            auto_approve=auto_approve,
        )
        
        return result
        
    except Exception as e:
        logger.exception(f"Workflow execution failed for project {project_id}")
        return {
            "project_id": project_id,
            "workflow_status": "failed",
            "error": str(e),
        }


@router.get("/{project_id}/workflow-status", response_model=dict)
async def get_project_workflow_status(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Get detailed workflow status for a project.
    
    Shows:
    - Current project status
    - Planning session status
    - Role assignments
    - Agent workload distribution
    - Multi-role capabilities
    """
    from app.services.ceo_workflow import get_ceo_workflow_manager
    
    workflow_manager = get_ceo_workflow_manager(db)
    
    # Get project
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Get planning sessions
    planning_result = await db.execute(
        select(PlanningSession)
        .where(PlanningSession.project_id == project_id)
        .order_by(PlanningSession.created_at.desc())
    )
    planning_sessions = list(planning_result.scalars().all())
    
    # Get role assignments
    assignment_result = await db.execute(
        select(RoleAssignment)
        .where(RoleAssignment.project_id == project_id)
        .options(selectinload(RoleAssignment.agent))
    )
    assignments = list(assignment_result.scalars().all())
    
    # Build workflow status
    return {
        "project_id": project_id,
        "project_title": project.title,
        "project_status": project.status.value,
        "planning_sessions": [
            {
                "id": ps.id,
                "status": ps.status.value,
                "created_at": ps.created_at.isoformat(),
                "workforce_estimate": ps.workforce_estimate,
            }
            for ps in planning_sessions
        ],
        "role_assignments": [
            {
                "assignment_id": a.id,
                "agent_id": a.agent_id,
                "agent_name": a.agent.name if a.agent else "Unknown",
                "assigned_role": a.assigned_role.value,
                "status": a.status,
                "priority": a.priority,
                "created_at": a.created_at.isoformat(),
            }
            for a in assignments
        ],
        "workflow_metadata": project.task_metadata,
    }


@router.get("/agent/{agent_id}/multi-role-capabilities", response_model=dict)
async def get_agent_multi_role_capabilities(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Get all roles an agent can fulfill (primary + secondary).
    
    Shows:
    - Primary role
    - Secondary roles
    - Current workload
    - Availability for more work
    """
    from app.services.ceo_workflow import get_ceo_workflow_manager
    
    workflow_manager = get_ceo_workflow_manager(db)
    
    try:
        capabilities = await workflow_manager.get_agent_multi_role_capabilities(agent_id)
        return capabilities
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{project_id}/rebalance-multi-role", response_model=dict)
async def rebalance_multi_role_assignments(
    project_id: int,
    max_load_threshold: float = 80.0,
    db: AsyncSession = Depends(get_db),
):
    """
    Rebalance assignments considering multi-role capabilities.
    
    If an agent is overloaded, finds another agent who:
    1. Has the required role (primary or secondary)
    2. Has capacity (< max_load_threshold)
    """
    from app.services.ceo_workflow import get_ceo_workflow_manager
    
    workflow_manager = get_ceo_workflow_manager(db)
    
    try:
        result = await workflow_manager.rebalance_multi_role_assignments(
            project_id=project_id,
            max_load_threshold=max_load_threshold,
        )
        return result
    except Exception as e:
        logger.exception(f"Rebalancing failed for project {project_id}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{project_id}/completion-report")
async def get_project_completion_report(project_id: int, db: AsyncSession = Depends(get_db)):
    """Return CEO completion report and notification for a completed client request."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    report, notification = await _ensure_completion_report(db, project)

    if not report:
        raise HTTPException(status_code=404, detail="Completion report not available yet. Project is not completed.")

    return {
        "project_id": project.id,
        "title": project.title,
        "client_request_satisfied": project.status == ProjectStatus.COMPLETED,
        "ceo_notified": bool((notification or {}).get("notified")),
        "notification": notification,
        "report": report,
    }



_PROJECT_NEXT_STAGE = {
    ProjectStatus.INTAKE: ProjectStatus.PLANNING,
    ProjectStatus.PLANNING: ProjectStatus.PLANNING_REVIEW,
    ProjectStatus.PLANNING_REVIEW: ProjectStatus.TECHNICAL_STRATEGY,
    ProjectStatus.TECHNICAL_STRATEGY: ProjectStatus.IN_PROGRESS,
    ProjectStatus.IN_PROGRESS: ProjectStatus.MONITORING,
    ProjectStatus.MONITORING: ProjectStatus.COMPLETED,
}


def _project_metadata(project: Project, **values) -> None:
    metadata = dict(project.task_metadata or {})
    metadata.update(values)
    project.task_metadata = metadata


def _audit_project(db: AsyncSession, project: Project, action: str, metadata: dict | None = None) -> None:
    db.add(AuditLog(
        agent_id=project.ceo_agent_id,
        action_type=action,
        entity_type="project",
        entity_id=project.id,
        task_metadata=metadata or {},
    ))


@router.post("/{project_id}/pause")
async def pause_project(project_id: int, db: AsyncSession = Depends(get_db)):
    """Pause a project without losing its current stage."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status in {ProjectStatus.COMPLETED, ProjectStatus.FAILED}:
        raise HTTPException(status_code=400, detail=f"Cannot pause a project in '{project.status.value}' state.")
    if project.status == ProjectStatus.ON_HOLD:
        return {"status": "success", "project_id": project.id, "project_status": project.status.value}

    _project_metadata(
        project,
        resume_status=project.status.value,
        paused_at=datetime.now(timezone.utc).isoformat(),
    )
    project.status = ProjectStatus.ON_HOLD
    _audit_project(db, project, "project_paused", {"previous_status": project.task_metadata.get("resume_status")})
    await db.commit()
    await db.refresh(project)
    return {"status": "success", "project_id": project.id, "project_status": project.status.value}


@router.post("/{project_id}/resume")
async def resume_project(project_id: int, db: AsyncSession = Depends(get_db)):
    """Resume a paused project at its previous stage."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != ProjectStatus.ON_HOLD:
        raise HTTPException(status_code=400, detail="Project is not paused.")

    metadata = dict(project.task_metadata or {})
    target_value = metadata.get("resume_status") or ProjectStatus.IN_PROGRESS.value
    try:
        target = ProjectStatus(target_value)
    except ValueError:
        target = ProjectStatus.IN_PROGRESS

    project.status = target
    _project_metadata(project, resumed_at=datetime.now(timezone.utc).isoformat())
    _audit_project(db, project, "project_resumed", {"resumed_status": target.value})
    await db.commit()
    await db.refresh(project)
    return {"status": "success", "project_id": project.id, "project_status": project.status.value}


@router.post("/{project_id}/cancel")
async def cancel_project(project_id: int, db: AsyncSession = Depends(get_db)):
    """Cancel a project and mark it as needing attention."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status == ProjectStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Cannot cancel a completed project.")

    _project_metadata(
        project,
        canceled=True,
        canceled_at=datetime.now(timezone.utc).isoformat(),
        previous_status=project.status.value,
    )
    project.status = ProjectStatus.FAILED
    project.completed_at = None
    _audit_project(db, project, "project_canceled", {"previous_status": project.task_metadata.get("previous_status")})
    await db.commit()
    await db.refresh(project)
    return {"status": "success", "project_id": project.id, "project_status": project.status.value}


@router.post("/{project_id}/retry")
async def retry_project(project_id: int, db: AsyncSession = Depends(get_db)):
    """Restart a failed, paused, or completed project workflow."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.ceo_agent_id:
        raise HTTPException(status_code=400, detail="Project requires a CEO to retry.")
    if project.status == ProjectStatus.PLANNING:
        raise HTTPException(status_code=400, detail="Project planning is already running.")

    metadata = dict(project.task_metadata or {})
    retry_count = int(metadata.get("retry_count") or 0) + 1
    _project_metadata(
        project,
        retry_count=retry_count,
        retried_at=datetime.now(timezone.utc).isoformat(),
        canceled=False,
    )
    project.status = ProjectStatus.PLANNING
    project.completed_at = None
    _audit_project(db, project, "project_retried", {"retry_count": retry_count})
    await db.commit()

    workflow_task = asyncio.create_task(
        _run_project_workflow(
            project_id=project.id,
            ceo_agent_id=project.ceo_agent_id,
            requirements=project.client_requirements,
        )
    )
    _track_background_task(workflow_task)

    return {
        "status": "accepted",
        "project_id": project.id,
        "project_status": project.status.value,
        "retry_count": retry_count,
    }


@router.post("/{project_id}/advance")
async def advance_project(project_id: int, db: AsyncSession = Depends(get_db)):
    """Manually move a project to its next workflow stage."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    next_status = _PROJECT_NEXT_STAGE.get(project.status)
    if not next_status:
        raise HTTPException(status_code=400, detail=f"Project cannot advance from '{project.status.value}'.")

    previous = project.status
    project.status = next_status
    if next_status == ProjectStatus.COMPLETED:
        project.completed_at = datetime.now(timezone.utc)
    _project_metadata(project, last_manual_advance_at=datetime.now(timezone.utc).isoformat())
    _audit_project(db, project, "project_advanced", {"from": previous.value, "to": next_status.value})
    await db.commit()
    await db.refresh(project)
    return {
        "status": "success",
        "project_id": project.id,
        "previous_status": previous.value,
        "project_status": project.status.value,
    }
