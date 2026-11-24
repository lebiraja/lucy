"""Role Assignment API routes - CEO work allocation and role management."""

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import (
    Agent, AgentRole, OperationalStatus, InfrastructureStatus, AgentState,
    RoleAssignment, Task, Project,
)
from app.schemas import (
    RoleTaskAssignment, RoleTaskAssignmentResponse,
    WorkAllocationRequest, WorkAllocationResponse,
    RoleAssignmentQuery, AgentWorkloadResponse,
    ProjectRoleSummary, CeoWorkAllocationInput,
)
from app.services.role_allocator import RoleAllocator, get_role_allocator
from app.agents.ceo_agent import CeoAgentManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/roles", tags=["roles"])


def _assignment_to_response(assignment: RoleAssignment) -> dict:
    """Convert RoleAssignment ORM to response dict."""
    return {
        "id": assignment.id,
        "agent_id": assignment.agent_id,
        "agent_name": assignment.agent.name if assignment.agent else "Unknown",
        "agent_role": assignment.agent.role if assignment.agent else assignment.assigned_role,
        "task_id": assignment.task_id,
        "project_id": assignment.project_id,
        "assigned_role": assignment.assigned_role,
        "priority": assignment.priority,
        "deadline": assignment.deadline,
        "instructions": assignment.instructions,
        "status": assignment.status,
        "created_at": assignment.created_at,
        "accepted_at": assignment.accepted_at,
        "completed_at": assignment.completed_at,
    }


@router.post("/assign", response_model=RoleTaskAssignmentResponse)
async def assign_role_to_agent(
    data: RoleTaskAssignment,
    db: AsyncSession = Depends(get_db),
):
    """
    Assign an agent to a specific role for a task or project.
    
    This is a manual assignment endpoint where the CEO explicitly specifies:
    - Which agent to assign
    - What role to assign
    - Which task/project to work on
    - Priority and instructions
    """
    # Validate agent exists
    agent = await db.get(Agent, data.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {data.agent_id} not found")
    
    # Validate task if provided
    if data.task_id:
        task = await db.get(Task, data.task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"Task {data.task_id} not found")
    
    # Validate project if provided
    if data.project_id:
        project = await db.get(Project, data.project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project {data.project_id} not found")
    
    # At least one of task_id or project_id must be provided
    if not data.task_id and not data.project_id:
        raise HTTPException(
            status_code=400,
            detail="Either task_id or project_id must be provided"
        )
    
    # Create the assignment
    assignment = RoleAssignment(
        agent_id=data.agent_id,
        assigned_role=data.role,
        task_id=data.task_id,
        project_id=data.project_id,
        priority=data.priority,
        deadline=data.deadline,
        instructions=data.instructions,
        status="pending",
    )
    
    db.add(assignment)
    await db.flush()
    await db.refresh(assignment)
    
    logger.info(
        f"Role assigned: Agent {agent.name} ({agent.role.value}) -> "
        f"Role {data.role.value} for Task {data.task_id}/Project {data.project_id}"
    )
    
    return _assignment_to_response(assignment)


@router.post("/allocate", response_model=WorkAllocationResponse)
async def allocate_work_bulk(
    data: WorkAllocationRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    CEO bulk work allocation - assign multiple agents to roles/tasks at once.
    
    This endpoint allows the CEO to allocate work to multiple agents in a single request.
    Each allocation specifies:
    - agent_id: Which agent
    - role: What role they're assigned to
    - task_id (optional): Specific task
    - project_id (optional): Project context
    - priority: Task priority
    - instructions: CEO's instructions
    """
    # Validate project exists
    project = await db.get(Project, data.project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project {data.project_id} not found")
    
    successful = []
    failed = []
    warnings = []
    
    allocator = get_role_allocator(db)
    
    for alloc in data.allocations:
        try:
            agent_id = alloc.get("agent_id")
            role_str = alloc.get("role")
            task_id = alloc.get("task_id")
            priority = alloc.get("priority", "normal")
            instructions = alloc.get("instructions")
            
            if not agent_id or not role_str:
                failed.append({"allocation": alloc, "error": "Missing agent_id or role"})
                continue
            
            # Validate role
            try:
                role = AgentRole(role_str)
            except ValueError:
                failed.append({"allocation": alloc, "error": f"Invalid role: {role_str}"})
                continue
            
            # Validate agent
            agent = await db.get(Agent, agent_id)
            if not agent:
                failed.append({"allocation": alloc, "error": f"Agent {agent_id} not found"})
                continue
            
            # Create assignment
            assignment = await allocator.allocate_work(
                agent_id=agent_id,
                role=role,
                task_id=task_id,
                project_id=data.project_id,
                priority=priority,
                instructions=instructions,
            )
            
            successful.append(assignment)
            
        except Exception as e:
            logger.exception("Failed to create allocation")
            failed.append({"allocation": alloc, "error": str(e)})
    
    # Convert successful assignments to responses
    assignments = [_assignment_to_response(a) for a in successful]
    
    return WorkAllocationResponse(
        project_id=data.project_id,
        total_allocations=len(data.allocations),
        successful_allocations=len(successful),
        failed_allocations=len(failed),
        assignments=assignments,
        warnings=warnings,
    )


@router.post("/auto-allocate", response_model=WorkAllocationResponse)
async def auto_allocate_work_llm(
    data: CeoWorkAllocationInput,
    db: AsyncSession = Depends(get_db),
):
    """
    LLM-based intelligent work allocation.
    
    The CEO provides project requirements and the LLM:
    1. Analyzes the requirements
    2. Determines required roles
    3. Finds available agents
    4. Intelligently matches agents to roles based on capabilities and workload
    5. Creates assignments automatically
    """
    # Validate project exists
    project = await db.get(Project, data.project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project {data.project_id} not found")
    
    # Find CEO agent to use for LLM decisions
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
            detail="No active CEO agent available for LLM-based allocation"
        )
    
    # Initialize CEO agent manager for LLM decisions
    ceo_manager = CeoAgentManager(ceo_agent)
    allocator = get_role_allocator(db)
    
    # Get available agents
    available_agents_result = await db.execute(
        select(Agent).where(
            Agent.is_active == True,
            Agent.operational_status == OperationalStatus.ACTIVE,
            Agent.infrastructure_status == InfrastructureStatus.ONLINE,
            Agent.state.in_([AgentState.IDLE, AgentState.COMPLETED]),
        )
    )
    available_agents = list(available_agents_result.scalars().all())
    
    if len(available_agents) < data.min_agents:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient available agents: {len(available_agents)}, minimum required: {data.min_agents}"
        )
    
    # Use LLM to decide work allocation strategy
    allocation_decision = await ceo_manager.decide_work_allocation(
        project=project,
        workforce_estimate={"available_count": len(available_agents)},
        available_agents=[
            {
                "id": a.id,
                "name": a.name,
                "role": a.role.value,
                "model": a.model_name,
            }
            for a in available_agents
        ],
    )
    
    logger.info(f"LLM allocation strategy: {allocation_decision.strategy}")
    logger.info(f"Required roles: {allocation_decision.required_roles}")
    
    # Create assignments based on LLM decision
    successful = []
    failed = []
    warnings = []
    
    # For each required role, find and assign best agent
    for role_str in allocation_decision.required_roles:
        try:
            role = AgentRole(role_str)
        except ValueError:
            warnings.append(f"Invalid role in LLM decision: {role_str}")
            continue
        
        # Find available agents for this role
        role_agents = [a for a in available_agents if a.role == role]
        
        if not role_agents:
            warnings.append(f"No available agents for role: {role}")
            continue
        
        # Use LLM to select best agent for this role
        task_description = f"Work on {project.title} - {allocation_decision.special_instructions.get(role_str, 'General project tasks')}"
        
        selection = await ceo_manager.select_agent_for_role(
            role=role,
            task_description=task_description,
            available_agents=role_agents,
            project_context=project.client_requirements[:500] if project.client_requirements else None,
        )
        
        if selection:
            try:
                # Create the assignment
                assignment = await allocator.allocate_work(
                    agent_id=selection.agent_id,
                    role=role,
                    project_id=data.project_id,
                    priority=selection.priority,
                    instructions=selection.reasoning,
                    assigned_by=ceo_agent.id,
                )
                successful.append(assignment)
            except Exception as e:
                logger.exception(f"Failed to create assignment for role {role}")
                failed.append({"role": role_str, "error": str(e)})
    
    # Convert to responses
    assignments = [_assignment_to_response(a) for a in successful]
    
    return WorkAllocationResponse(
        project_id=data.project_id,
        total_allocations=len(allocation_decision.required_roles),
        successful_allocations=len(successful),
        failed_allocations=len(failed),
        assignments=assignments,
        warnings=warnings,
    )


@router.get("/assignments", response_model=list[RoleTaskAssignmentResponse])
async def list_role_assignments(
    project_id: Optional[int] = Query(None),
    task_id: Optional[int] = Query(None),
    agent_id: Optional[int] = Query(None),
    role: Optional[AgentRole] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    """
    Query role assignments with filters.
    
    Filters:
    - project_id: Filter by project
    - task_id: Filter by task
    - agent_id: Filter by agent
    - role: Filter by assigned role
    - status: Filter by assignment status (pending, accepted, in_progress, completed, failed)
    - limit: Maximum results (default 50, max 500)
    """
    query = select(RoleAssignment).options(
        selectinload(RoleAssignment.agent),
        selectinload(RoleAssignment.task),
        selectinload(RoleAssignment.project),
    )
    
    conditions = []
    if project_id:
        conditions.append(RoleAssignment.project_id == project_id)
    if task_id:
        conditions.append(RoleAssignment.task_id == task_id)
    if agent_id:
        conditions.append(RoleAssignment.agent_id == agent_id)
    if role:
        conditions.append(RoleAssignment.assigned_role == role)
    if status:
        conditions.append(RoleAssignment.status == status)
    
    if conditions:
        query = query.where(and_(*conditions))
    
    query = query.order_by(RoleAssignment.created_at.desc()).limit(limit)
    
    result = await db.execute(query)
    assignments = list(result.scalars().all())
    
    return [_assignment_to_response(a) for a in assignments]


@router.get("/workload", response_model=list[AgentWorkloadResponse])
async def get_agent_workload_summary(
    agent_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get workload summary for agents.
    
    Shows:
    - Active tasks count
    - Pending tasks count
    - Completed tasks count
    - Load percentage
    - Available capacity
    """
    allocator = get_role_allocator(db)
    
    if agent_id:
        # Single agent
        workload = await allocator.get_agent_workload(agent_id)
        return [workload]
    else:
        # All active agents
        result = await db.execute(
            select(Agent).where(
                Agent.is_active == True,
            )
        )
        agents = list(result.scalars().all())
        
        workloads = []
        for agent in agents:
            try:
                workload = await allocator.get_agent_workload(agent.id)
                workloads.append(workload)
            except Exception as e:
                logger.error(f"Failed to get workload for agent {agent.id}: {e}")
        
        return workloads


@router.get("/project/{project_id}/summary", response_model=ProjectRoleSummary)
async def get_project_role_summary(
    project_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Get role assignment summary for a project.
    
    Shows:
    - Total assignments
    - Breakdown by role
    - Breakdown by status
    - Individual assignment details
    """
    allocator = get_role_allocator(db)
    
    try:
        summary = await allocator.get_project_role_summary(project_id)
        return summary
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/{assignment_id}/accept", response_model=RoleTaskAssignmentResponse)
async def accept_assignment(
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Agent accepts an assignment.
    
    This transitions the assignment status from 'pending' to 'accepted'
    and updates the agent state to ASSIGNED.
    """
    allocator = get_role_allocator(db)
    
    try:
        assignment = await allocator.accept_assignment(assignment_id)
        return _assignment_to_response(assignment)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/{assignment_id}/complete", response_model=RoleTaskAssignmentResponse)
async def complete_assignment(
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Agent completes an assignment.
    
    This transitions the assignment status to 'completed'
    and updates the agent state to COMPLETED.
    """
    allocator = get_role_allocator(db)
    
    try:
        assignment = await allocator.complete_assignment(assignment_id)
        return _assignment_to_response(assignment)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/{assignment_id}/fail", response_model=RoleTaskAssignmentResponse)
async def fail_assignment(
    assignment_id: int,
    reason: str = Query(..., min_length=1, max_length=1000),
    db: AsyncSession = Depends(get_db),
):
    """
    Mark an assignment as failed.
    
    This transitions the assignment status to 'failed'
    and records the failure reason.
    """
    allocator = get_role_allocator(db)
    
    try:
        assignment = await allocator.fail_assignment(assignment_id, reason)
        return _assignment_to_response(assignment)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{assignment_id}/rebalance", response_model=dict)
async def rebalance_assignment(
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Rebalance a specific assignment if the agent is overloaded.
    
    Finds an alternative agent with lower workload and reassigns.
    """
    allocator = get_role_allocator(db)
    
    assignment = await db.get(RoleAssignment, assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail=f"Assignment {assignment_id} not found")
    
    if assignment.status not in ["pending", "accepted", "in_progress"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot rebalance assignment in status: {assignment.status}"
        )
    
    # Find alternative agents
    alternative_agents = await allocator.find_available_agents_by_role(
        assignment.assigned_role,
        exclude_agent_ids=[assignment.agent_id],
    )
    
    if not alternative_agents:
        raise HTTPException(
            status_code=400,
            detail="No alternative agents available for rebalancing"
        )
    
    # Select agent with lowest workload
    workloads = [(a, await allocator.get_agent_workload(a.id)) for a in alternative_agents]
    workloads.sort(key=lambda x: x[1].current_load_percentage)
    best_alternative = workloads[0][0]
    
    # Reassign
    original_agent_id = assignment.agent_id
    assignment.agent_id = best_alternative.id
    assignment.status = "pending"
    assignment.instructions = (
        f"[Reassigned from Agent {original_agent_id} due to workload balance]\n\n"
        f"{assignment.instructions or ''}"
    )
    
    await db.commit()
    await db.refresh(assignment)
    
    logger.info(
        f"Rebalanced assignment {assignment_id} from agent {original_agent_id} "
        f"to agent {best_alternative.id}"
    )
    
    return {
        "success": True,
        "assignment_id": assignment_id,
        "from_agent": original_agent_id,
        "to_agent": best_alternative.id,
        "message": "Assignment rebalanced successfully",
    }


@router.delete("/{assignment_id}", response_model=dict)
async def delete_assignment(
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Delete/remove an assignment.
    
    Only pending assignments can be deleted.
    For accepted/in_progress assignments, use fail endpoint instead.
    """
    assignment = await db.get(RoleAssignment, assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail=f"Assignment {assignment_id} not found")
    
    if assignment.status not in ["pending"]:
        raise HTTPException(
            status_code=400,
            detail="Only pending assignments can be deleted. Use /fail endpoint for active assignments."
        )
    
    await db.delete(assignment)
    await db.commit()
    
    logger.info(f"Deleted assignment {assignment_id}")
    
    return {
        "success": True,
        "message": "Assignment deleted successfully",
    }


@router.get("/stats/overview", response_model=dict)
async def get_role_assignment_stats(
    db: AsyncSession = Depends(get_db),
):
    """
    Get overall statistics about role assignments.
    
    Useful for CEO dashboard analytics.
    """
    # Total assignments by status
    from sqlalchemy import func
    
    result = await db.execute(
        select(
            RoleAssignment.status,
            func.count(RoleAssignment.id),
        )
        .group_by(RoleAssignment.status)
    )
    by_status = {row[0]: row[1] for row in result.all()}
    
    # Total assignments by role
    result = await db.execute(
        select(
            RoleAssignment.assigned_role,
            func.count(RoleAssignment.id),
        )
        .group_by(RoleAssignment.assigned_role)
    )
    by_role = {row[0].value: row[1] for row in result.all()}
    
    # Assignments by priority
    result = await db.execute(
        select(
            RoleAssignment.priority,
            func.count(RoleAssignment.id),
        )
        .group_by(RoleAssignment.priority)
    )
    by_priority = {row[0]: row[1] for row in result.all()}
    
    # Recent assignments (last 24h)
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    result = await db.execute(
        select(func.count(RoleAssignment.id)).where(
            RoleAssignment.created_at >= cutoff
        )
    )
    recent_24h = result.scalar() or 0
    
    # Completion rate
    result = await db.execute(
        select(func.count(RoleAssignment.id)).where(
            RoleAssignment.status == "completed"
        )
    )
    completed = result.scalar() or 0
    total = sum(by_status.values()) or 1
    completion_rate = round((completed / total) * 100, 2)
    
    return {
        "total_assignments": sum(by_status.values()),
        "by_status": by_status,
        "by_role": by_role,
        "by_priority": by_priority,
        "recent_24h": recent_24h,
        "completion_rate": completion_rate,
    }
