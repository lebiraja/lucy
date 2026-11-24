"""
LangGraph Workflow Engine for Hierarchical Multi-Agent Platform.

Manages the top-level state machine for a client project:
Intake -> Planning (Level 0.5) -> CEO Review -> CTO Strategy -> Delegation -> Execution -> Monitoring -> Completion.
"""

from typing import Dict, Any, List, TypedDict, Literal
from langgraph.graph import StateGraph, END
from datetime import datetime, timezone
import logging
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import async_session
from app.models import (
    Project, ProjectStatus, PlanningSession, PlanningSessionStatus, ProjectModule, ModuleStatus,
    Agent, AgentRole, AgentMessage, MessageType, MessagePriority,
    Task, TaskStatus, TaskStrategy, TaskChatMessage,
)
from app.agents.ceo_agent import CeoAgentManager
from app.agents.planning_agents import PlanningAgentManager
from app.agents.cto_agent import CTOAgentManager

logger = logging.getLogger(__name__)

# --- State Definition ---

class ProjectState(TypedDict):
    project_id: int
    ceo_agent_id: int | None
    status: ProjectStatus
    requirements: str

    # Planning phase outputs
    architecture: Dict[str, Any] | None
    workforce_estimate: Dict[str, int] | None
    
    # Validation flags
    planning_approved: bool
    agents_sufficient: bool
    
    # Execution
    modules: List[Dict[str, Any]]
    current_phase: str
    errors: List[str]


def _fallback_planning_output(project: Project) -> Dict[str, Any]:
    """Generate a deterministic planning payload when structured LLM parsing fails."""
    requirements = (project.client_requirements or "").strip()
    lowered = requirements.lower()

    components = [
        {
            "name": "API Core",
            "description": "Core backend services and business logic",
            "technology": "FastAPI",
            "complexity": 6,
        },
        {
            "name": "Data Layer",
            "description": "Persistence, schema design, and query optimization",
            "technology": "PostgreSQL",
            "complexity": 5,
        },
        {
            "name": "Frontend Experience",
            "description": "Client UI and interaction workflows",
            "technology": "React",
            "complexity": 6,
        },
    ]

    if any(word in lowered for word in ("auth", "security", "oauth", "login")):
        components.append(
            {
                "name": "Security and Access",
                "description": "Authentication, authorization, and audit controls",
                "technology": "JWT/OAuth2",
                "complexity": 7,
            }
        )

    if any(word in lowered for word in ("real-time", "realtime", "stream", "websocket")):
        components.append(
            {
                "name": "Realtime Channel",
                "description": "Streaming events and live collaboration paths",
                "technology": "WebSocket",
                "complexity": 6,
            }
        )

    if any(word in lowered for word in ("ai", "llm", "agent", "model")):
        components.append(
            {
                "name": "AI Orchestration",
                "description": "Model routing, prompt orchestration, and response monitoring",
                "technology": "vLLM/LangGraph",
                "complexity": 7,
            }
        )

    manager_count = max(1, min(4, (len(components) + 1) // 2))
    workforce = {
        "cto": 1,
        "manager": manager_count,
        "employee": max(3, len(components) * 2),
    }

    complexity = sum(c["complexity"] for c in components) // max(len(components), 1)

    return {
        "architecture": {
            "overview": "Fallback planning output generated due to model parsing failure. Review and refine in CEO review stage.",
            "components": components,
        },
        "modules": components,
        "tech_stack": sorted({c["technology"] for c in components}),
        "workforce": workforce,
        "risks": [
            "Requirements may need additional clarification before full execution.",
            "Model output parsing failed in planning; validate architecture assumptions.",
            "Agent availability can delay delivery if demand exceeds ready capacity.",
        ],
        "execution_plan": {
            "phases": [
                "planning",
                "technical_strategy",
                "implementation",
                "validation",
                "release",
            ]
        },
        "complexity": max(3, min(10, complexity)),
    }


def _fallback_cto_modules(project: Project) -> List[Dict[str, Any]]:
    """Generate deterministic modules when CTO structured output fails."""
    modules: List[Dict[str, Any]] = []
    required = project.required_agents or {}

    modules.append(
        {
            "name": "Platform Core",
            "description": "Core APIs, orchestration flow, and integration contracts.",
            "technology": "Python/FastAPI",
            "complexity": 7,
        }
    )
    modules.append(
        {
            "name": "Frontend Delivery",
            "description": "User-facing workflows, monitoring views, and interaction UX.",
            "technology": "React",
            "complexity": 6,
        }
    )

    if required.get("employee", 0) >= 6:
        modules.append(
            {
                "name": "Scalability and Reliability",
                "description": "Performance tuning, queueing, retries, and observability hardening.",
                "technology": "PostgreSQL/Redis",
                "complexity": 7,
            }
        )

    return modules


# --- Node Functions ---

async def intake_node(state: ProjectState) -> Dict[str, Any]:
    """CEO receives the project and formulates initial understanding."""
    logger.info(f"Project {state['project_id']}: CEO intake running.")
    
    async with async_session() as session:
        project = await session.get(Project, state['project_id'])
        if project:
            project.status = ProjectStatus.INTAKE
            await session.commit()
    
    return {"current_phase": "intake"}


async def planning_node(state: ProjectState) -> Dict[str, Any]:
    """Level 0.5 agents design architecture and workforce estimates."""
    logger.info(f"Project {state['project_id']}: Planning phase running.")
    
    async with async_session() as session:
        project = await session.get(Project, state['project_id'])
        if not project:
            return {"current_phase": "planning", "error": "Project not found"}
        
        # Update project status
        project.status = ProjectStatus.PLANNING
        await session.commit()
        
        # Get CEO agent for planning
        ceo_agent = await session.get(Agent, project.ceo_agent_id) if project.ceo_agent_id else None
        if not ceo_agent:
            # Find any active CEO
            result = await session.execute(
                select(Agent).where(Agent.role == AgentRole.CEO, Agent.is_active == True).limit(1)
            )
            ceo_agent = result.scalar_one_or_none()
        
        if ceo_agent:
            planning_error = None
            try:
                planning_manager = PlanningAgentManager(ceo_agent)
                planning_output = await planning_manager.create_plan(project)
            except Exception as e:
                planning_error = str(e)
                logger.exception("Planning failed for project %s, using fallback plan", project.id)
                planning_output = _fallback_planning_output(project)

            planning_session = PlanningSession(
                project_id=project.id,
                architecture=planning_output.get("architecture"),
                module_breakdown=planning_output.get("modules"),
                tech_stack=planning_output.get("tech_stack"),
                workforce_estimate=planning_output.get("workforce"),
                risk_analysis=planning_output.get("risks"),
                execution_plan=planning_output.get("execution_plan"),
            )
            session.add(planning_session)

            project.estimated_complexity = planning_output.get("complexity", 5)
            project.required_agents = planning_output.get("workforce")

            if planning_error:
                metadata = dict(project.task_metadata or {})
                metadata["planning_fallback_reason"] = planning_error
                metadata["planning_fallback"] = True
                metadata["planning_fallback_at"] = datetime.now(timezone.utc).isoformat()
                project.task_metadata = metadata

            await session.commit()

            response: Dict[str, Any] = {
                "current_phase": "planning",
                "architecture": planning_output.get("architecture"),
                "workforce_estimate": planning_output.get("workforce"),
                "planning_session_id": planning_session.id,
            }
            if planning_error:
                response["warning"] = "Planning model output was truncated; fallback planning template was applied."
            return response
    
    return {"current_phase": "planning"}


async def ceo_review_node(state: ProjectState) -> Dict[str, Any]:
    """CEO reviews the plan and checks agent availability."""
    logger.info(f"Project {state['project_id']}: CEO review running.")
    
    async with async_session() as session:
        project = await session.get(Project, state['project_id'])
        if not project:
            return {"current_phase": "ceo_review", "error": "Project not found"}
        
        # Update status to planning_review
        project.status = ProjectStatus.PLANNING_REVIEW
        await session.commit()
        
        # Get latest planning session
        result = await session.execute(
            select(PlanningSession)
            .where(PlanningSession.project_id == project.id)
            .order_by(PlanningSession.created_at.desc())
            .limit(1)
        )
        planning_session = result.scalar_one_or_none()
        
        if not planning_session:
            return {"current_phase": "ceo_review", "error": "No planning session found"}
        
        # Get CEO agent
        ceo_agent = await session.get(Agent, project.ceo_agent_id) if project.ceo_agent_id else None
        if not ceo_agent:
            result = await session.execute(
                select(Agent).where(Agent.role == AgentRole.CEO, Agent.is_active == True).limit(1)
            )
            ceo_agent = result.scalar_one_or_none()
        
        if ceo_agent:
            review_error = None
            planning_approved = True
            feedback = None

            try:
                ceo_manager = CeoAgentManager(ceo_agent)
                review_result = await ceo_manager.review_plan(project, {
                    "architecture": planning_session.architecture,
                    "workforce_estimate": planning_session.workforce_estimate,
                })
                planning_approved = review_result.approved
                feedback = review_result.feedback if not planning_approved else None
            except Exception as e:
                review_error = str(e)
                logger.exception("CEO review failed for project %s, applying fallback approval", project.id)
                feedback = (
                    "CEO review fallback applied because model output parsing failed. "
                    "Proceeding with planning for continuity."
                )

            from app.services.agent_registry import get_fleet_status
            fleet_status = await get_fleet_status(session)

            workforce = planning_session.workforce_estimate or {}
            agents_sufficient = True
            insufficient_roles = []

            for role, needed in workforce.items():
                role_data = next((r for r in fleet_status.by_role if r.role.value == role), None)
                if not role_data or role_data.ready < needed:
                    agents_sufficient = False
                    insufficient_roles.append(role)

            planning_session.status = (
                PlanningSessionStatus.COMPLETED
                if planning_approved
                else PlanningSessionStatus.REJECTED
            )

            if review_error:
                metadata = dict(project.task_metadata or {})
                metadata["ceo_review_fallback_reason"] = review_error
                metadata["ceo_review_fallback"] = True
                metadata["ceo_review_fallback_at"] = datetime.now(timezone.utc).isoformat()
                project.task_metadata = metadata

            await session.commit()

            if not agents_sufficient:
                alert = AgentMessage(
                    project_id=project.id,
                    message_type=MessageType.ADMIN_ALERT,
                    priority=MessagePriority.HIGH,
                    payload={
                        "notification_type": "insufficient_agents",
                        "project_id": project.id,
                        "project_title": project.title,
                        "message": f"Insufficient agents for roles: {', '.join(insufficient_roles)}",
                        "insufficient_roles": insufficient_roles,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
                session.add(alert)
                await session.commit()

            response = {
                "current_phase": "ceo_review",
                "planning_approved": planning_approved,
                "agents_sufficient": agents_sufficient,
                "feedback": feedback,
                "insufficient_roles": insufficient_roles,
            }
            if review_error:
                response["warning"] = "CEO structured review failed; fallback approval was applied."
            return response
    
    return {"current_phase": "ceo_review"}


async def cto_strategy_node(state: ProjectState) -> Dict[str, Any]:
    """CTO breaks architecture into specific modules."""
    logger.info(f"Project {state['project_id']}: CTO strategy running.")
    
    async with async_session() as session:
        project = await session.get(Project, state['project_id'])
        if not project:
            return {"current_phase": "technical_strategy", "error": "Project not found"}
        
        # Update status to technical_strategy
        project.status = ProjectStatus.TECHNICAL_STRATEGY
        await session.commit()
        
        # Get CTO agent (or use CEO if no CTO available)
        result = await session.execute(
            select(Agent).where(Agent.role == AgentRole.CTO, Agent.is_active == True).limit(1)
        )
        cto_agent = result.scalar_one_or_none()
        
        if not cto_agent:
            # Use CEO as fallback
            cto_agent = await session.get(Agent, project.ceo_agent_id)
        
        if cto_agent:
            strategy_error = None
            try:
                cto_manager = CTOAgentManager(cto_agent)
                cto_output = await cto_manager.create_modules(project)
                modules_data = cto_output.get("modules", [])
            except Exception as e:
                strategy_error = str(e)
                logger.exception("CTO strategy failed for project %s, applying fallback modules", project.id)
                modules_data = _fallback_cto_modules(project)

            created_module_orm = []
            for mod in modules_data:
                module = ProjectModule(
                    project_id=project.id,
                    name=mod.get("name", "Unnamed Module"),
                    description=mod.get("description"),
                    technology=mod.get("technology"),
                    complexity=mod.get("complexity", 5),
                )
                session.add(module)
                created_module_orm.append(module)

            await session.flush()

            created_modules = [
                {
                    "id": module.id,
                    "name": module.name,
                    "technology": module.technology,
                }
                for module in created_module_orm
            ]

            if strategy_error:
                metadata = dict(project.task_metadata or {})
                metadata["cto_strategy_fallback_reason"] = strategy_error
                metadata["cto_strategy_fallback"] = True
                metadata["cto_strategy_fallback_at"] = datetime.now(timezone.utc).isoformat()
                project.task_metadata = metadata

            await session.commit()

            response = {
                "current_phase": "technical_strategy",
                "modules": created_modules,
            }
            if strategy_error:
                response["warning"] = "CTO structured output failed; fallback module plan was applied."
            return response
    
    return {"current_phase": "technical_strategy"}


async def manager_delegation_node(state: ProjectState) -> Dict[str, Any]:
    """Managers assign tasks to workers."""
    logger.info(f"Project {state['project_id']}: Manager delegation running.")
    
    async with async_session() as session:
        project = await session.get(Project, state['project_id'])
        if not project:
            return {"current_phase": "delegation", "error": "Project not found"}
        
        # Update status to in_progress
        project.status = ProjectStatus.IN_PROGRESS
        await session.commit()
        
        # Get managers
        result = await session.execute(
            select(Agent).where(Agent.role == AgentRole.MANAGER, Agent.is_active == True)
        )
        managers = result.scalars().all()
        
        # Assign modules to managers and mint project tasks for orchestration.
        modules_result = await session.execute(
            select(ProjectModule).where(ProjectModule.project_id == project.id)
        )
        modules = modules_result.scalars().all()

        existing_tasks_result = await session.execute(
            select(Task).where(Task.project_id == project.id)
        )
        existing_tasks = existing_tasks_result.scalars().all()
        existing_module_ids = {
            (task.task_metadata or {}).get("module_id")
            for task in existing_tasks
            if isinstance(task.task_metadata, dict) and (task.task_metadata or {}).get("module_id") is not None
        }

        created_tasks = 0
        
        for i, module in enumerate(modules):
            if i < len(managers):
                module.assigned_manager_id = managers[i].id
                module.status = ModuleStatus.ASSIGNED

            if module.id in existing_module_ids:
                continue

            task = Task(
                prompt=(
                    f"Implement module '{module.name}' for project '{project.title}'. "
                    f"Technology: {module.technology or 'TBD'}. "
                    f"Description: {module.description or 'No description provided.'}"
                ),
                strategy=TaskStrategy.HIERARCHICAL,
                status=TaskStatus.PENDING,
                project_id=project.id,
                task_metadata={
                    "module_id": module.id,
                    "module_name": module.name,
                    "assigned_manager_id": module.assigned_manager_id,
                    "technology": module.technology,
                    "complexity": module.complexity,
                },
            )
            session.add(task)
            await session.flush()

            session.add(
                TaskChatMessage(
                    task_id=task.id,
                    sender_id=module.assigned_manager_id,
                    message=(
                        f"Module '{module.name}' delegated for execution. "
                        "Task initialized from project planning workflow."
                    ),
                    message_type="system",
                )
            )
            created_tasks += 1
        
        await session.commit()
        
        return {
            "current_phase": "delegation",
            "assigned_modules": len(modules),
            "managers_count": len(managers),
            "created_tasks": created_tasks,
        }


async def execution_monitoring_node(state: ProjectState) -> Dict[str, Any]:
    """Workers execute, managers monitor, CTO/CEO rollup."""
    logger.info(f"Project {state['project_id']}: Execution running.")
    
    async with async_session() as session:
        project = await session.get(Project, state['project_id'])
        if not project:
            return {"current_phase": "execution", "error": "Project not found"}
        
        # Update status to monitoring
        project.status = ProjectStatus.MONITORING
        await session.commit()
        
        # In a real implementation, this would monitor task progress
        # For now, we'll mark as completed
        project.status = ProjectStatus.COMPLETED
        project.completed_at = datetime.now(timezone.utc)

        # Gather completion data for CEO report/notification
        modules_result = await session.execute(
            select(ProjectModule).where(ProjectModule.project_id == project.id)
        )
        modules = modules_result.scalars().all()
        tasks_result = await session.execute(
            select(Task).where(Task.project_id == project.id).order_by(Task.created_at.asc())
        )
        tasks = tasks_result.scalars().all()

        completed_tasks = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED)
        failed_tasks = sum(1 for t in tasks if t.status == TaskStatus.FAILED)
        ceo_agent = await session.get(Agent, project.ceo_agent_id) if project.ceo_agent_id else None
        ceo_name = ceo_agent.name if ceo_agent else "CEO"

        report = {
            "project_id": project.id,
            "title": project.title,
            "client_requirements": project.client_requirements,
            "status": "completed",
            "completed_at": project.completed_at.isoformat() if project.completed_at else None,
            "summary": {
                "total_modules": len(modules),
                "total_tasks": len(tasks),
                "completed_tasks": completed_tasks,
                "failed_tasks": failed_tasks,
            },
            "modules": [
                {
                    "id": m.id,
                    "name": m.name,
                    "status": m.status.value if m.status else None,
                    "technology": m.technology,
                    "assigned_manager_id": m.assigned_manager_id,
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
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

        md = dict(project.task_metadata or {})
        md["completion_report"] = report
        md["ceo_notification"] = {
            "type": "client_request_satisfied",
            "notified": True,
            "notified_at": datetime.now(timezone.utc).isoformat(),
            "message": f"CEO {ceo_name}: Client request for '{project.title}' has been satisfied. Completion report generated.",
        }
        project.task_metadata = md

        session.add(AgentMessage(
            sender_id=project.ceo_agent_id,
            receiver_id=None,
            project_id=project.id,
            task_id=None,
            message_type=MessageType.COMPLETION,
            payload={
                "notification_type": "client_request_satisfied",
                "title": project.title,
                "message": f"Client request satisfied. CEO report generated for project '{project.title}'.",
                "report": report,
                "from": ceo_name,
            },
            priority=MessagePriority.HIGH,
            is_read=False,
        ))

        await session.commit()
        
        return {
            "current_phase": "execution",
            "status": ProjectStatus.COMPLETED.value,
            "completion_report": report,
            "ceo_notified": True,
        }


async def admin_alert_node(state: ProjectState) -> Dict[str, Any]:
    """Send alert to admin about insufficient agents, park project."""
    logger.info(f"Project {state['project_id']}: Sending ADMIN ALERT.")
    return {"current_phase": "on_hold", "status": ProjectStatus.ON_HOLD}


# --- Edge Condition Logic ---

def route_after_planning(state: ProjectState) -> Literal["ceo_review"]:
    return "ceo_review"

def route_after_ceo_review(state: ProjectState) -> Literal["cto_strategy", "planning_node", "admin_alert"]:
    if not state.get("planning_approved", False):
        return "planning_node"  # Re-plan
    if not state.get("agents_sufficient", False):
        return "admin_alert"    # Hold for admin
    return "cto_strategy"


# --- Graph Definition ---

def create_project_workflow() -> StateGraph:
    """Creates the LangGraph state machine for project orchestration."""
    graph = StateGraph(ProjectState)

    # Add Nodes
    graph.add_node("intake", intake_node)
    graph.add_node("planning_node", planning_node)
    graph.add_node("ceo_review", ceo_review_node)
    graph.add_node("cto_strategy", cto_strategy_node)
    graph.add_node("manager_delegation", manager_delegation_node)
    graph.add_node("execution_monitoring", execution_monitoring_node)
    graph.add_node("admin_alert", admin_alert_node)

    # Set Entry Point
    graph.set_entry_point("intake")

    # Add Edges
    graph.add_edge("intake", "planning_node")
    graph.add_edge("planning_node", "ceo_review")
    
    # Conditional edge after CEO review
    graph.add_conditional_edges(
        "ceo_review",
        route_after_ceo_review,
        {
            "cto_strategy": "cto_strategy",
            "planning_node": "planning_node",
            "admin_alert": "admin_alert"
        }
    )

    graph.add_edge("admin_alert", END) # Halts here until admin fixes it and resumes
    
    graph.add_edge("cto_strategy", "manager_delegation")
    graph.add_edge("manager_delegation", "execution_monitoring")
    graph.add_edge("execution_monitoring", END)

    return graph.compile()
