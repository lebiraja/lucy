"""
Role Allocation Service - Intelligent LLM-based work allocation.

Provides:
  - LLM-based agent-task matching
  - Workload balancing across agents
  - Role hierarchy validation
  - Auto-assignment with CEO oversight
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Agent, AgentRole, OperationalStatus, InfrastructureStatus, AgentState,
    RoleAssignment, Task, Project, ProjectStatus
)
from app.schemas import AgentWorkloadResponse, ProjectRoleSummary
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class AgentMatchingInput(BaseModel):
    """Input for LLM-based agent matching."""
    task_description: str = Field(description="Description of the task or work")
    required_role: str = Field(description="Required agent role")
    available_agents: list[dict] = Field(description="List of available agents with their capabilities")


class AgentMatchingOutput(BaseModel):
    """Output from LLM-based agent matching."""
    recommended_agent_id: int = Field(description="ID of the best matched agent")
    confidence_score: float = Field(description="Confidence score 0-100")
    reasoning: str = Field(description="Reasoning for this selection")
    alternative_agent_ids: list[int] = Field(description="Backup agent IDs if primary unavailable")


class RoleAllocator:
    """Intelligent role allocation with LLM-based matching."""

    def __init__(self, db_session: AsyncSession):
        self.db = db_session

    async def get_agent_workload(self, agent_id: int) -> AgentWorkloadResponse:
        """Calculate current workload for an agent."""
        agent = await self.db.get(Agent, agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")

        # Count assignments by status
        result = await self.db.execute(
            select(
                func.sum(case((RoleAssignment.status == "pending", 1), else_=0)),
                func.sum(case((RoleAssignment.status == "accepted", 1), else_=0)),
                func.sum(case((RoleAssignment.status == "in_progress", 1), else_=0)),
                func.sum(case((RoleAssignment.status == "completed", 1), else_=0)),
                func.count(RoleAssignment.id),
            ).where(RoleAssignment.agent_id == agent_id)
        )
        row = result.one()
        pending_count = row[0] or 0
        accepted_count = row[1] or 0
        in_progress_count = row[2] or 0
        completed_count = row[3] or 0
        total_count = row[4] or 0

        # Active = pending + accepted + in_progress
        active_tasks = pending_count + accepted_count + in_progress_count

        # Calculate load percentage (assuming max 10 concurrent tasks as baseline)
        max_concurrent = 10
        load_percentage = min(100, (active_tasks / max_concurrent) * 100)

        return AgentWorkloadResponse(
            agent_id=agent_id,
            agent_name=agent.name,
            agent_role=agent.role,
            active_tasks=active_tasks,
            pending_tasks=pending_count,
            completed_tasks=completed_count,
            total_assignments=total_count,
            current_load_percentage=round(load_percentage, 2),
            available_capacity=load_percentage < 80,  # 80% threshold
        )

    async def find_available_agents_by_role(
        self,
        role: AgentRole,
        exclude_agent_ids: Optional[list[int]] = None,
        min_capacity: float = 20.0,
    ) -> list[Agent]:
        """Find available agents for a specific role with sufficient capacity."""
        conditions = [
            Agent.is_active == True,
            Agent.operational_status == OperationalStatus.ACTIVE,
            Agent.infrastructure_status == InfrastructureStatus.ONLINE,
            Agent.state.in_([AgentState.IDLE, AgentState.COMPLETED]),
            Agent.role == role,
        ]

        if exclude_agent_ids:
            conditions.append(Agent.id.notin_(exclude_agent_ids))

        result = await self.db.execute(
            select(Agent).where(and_(*conditions)).order_by(Agent.created_at)
        )
        agents = list(result.scalars().all())

        # Filter by capacity
        available_agents = []
        for agent in agents:
            workload = await self.get_agent_workload(agent.id)
            if workload.current_load_percentage < min_capacity:
                available_agents.append(agent)

        return available_agents

    async def llm_match_agent_to_task(
        self,
        task_description: str,
        required_role: AgentRole,
        available_agents: list[Agent],
        ceo_agent: Optional[Agent] = None,
    ) -> Optional[Agent]:
        """Use LLM to intelligently match the best agent for a task."""
        if not available_agents:
            return None

        # Use CEO's LLM if available, otherwise create default
        if ceo_agent:
            llm = ChatOpenAI(
                model=ceo_agent.model_name or "default-model",
                api_key="EMPTY",
                base_url=f"{ceo_agent.endpoint}/v1",
                temperature=0.3,  # Lower temperature for more deterministic matching
                max_tokens=512,
            )
        else:
            # Default fallback - would need a configured LLM endpoint
            logger.warning("No CEO agent configured for LLM matching, using random selection")
            return available_agents[0]  # Fallback to first available

        # Prepare agent info for LLM
        agent_info = []
        for i, agent in enumerate(available_agents):
            workload = await self.get_agent_workload(agent.id)
            agent_info.append({
                "id": agent.id,
                "name": agent.name,
                "role": agent.role.value,
                "model": agent.model_name,
                "current_load": workload.current_load_percentage,
                "active_tasks": workload.active_tasks,
                "temperature": agent.temperature,
                "max_tokens": agent.max_tokens,
            })

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an intelligent work allocation system.
Your task is to match the best agent to a task based on:
1. Agent's role and capabilities
2. Current workload (prefer less loaded agents)
3. Model suitability for the task
4. Historical performance (if available)

Be fair and balanced in distribution. Prefer agents with lower current workload."""),
            ("human", """Task Description: {task_description}
Required Role: {required_role}

Available Agents:
{agent_info}

Select the BEST agent for this task. Consider:
- Role match (must match required role)
- Current workload (prefer agents with < 50% load)
- Model capabilities (match task complexity to model strength)
- Fair distribution (don't overload single agents)

Respond with ONLY the agent ID number and brief reasoning.""")
        ])

        structured_llm = llm.with_structured_output(AgentMatchingOutput)
        chain = prompt | structured_llm

        try:
            result = await chain.ainvoke({
                "task_description": task_description[:2000],  # Truncate to avoid token limits
                "required_role": required_role.value,
                "agent_info": str(agent_info),
            })

            # Find the agent by ID
            selected_id = result.recommended_agent_id
            for agent in available_agents:
                if agent.id == selected_id:
                    logger.info(f"LLM selected agent {agent.name} (ID: {selected_id}) with confidence {result.confidence_score}")
                    return agent

            # Fallback if ID not found
            logger.warning(f"LLM selected invalid agent ID {selected_id}, using first available")
            return available_agents[0]

        except Exception as e:
            logger.error(f"LLM matching failed: {e}, using fallback selection")
            # Fallback: select agent with lowest workload
            workloads = [(a, await self.get_agent_workload(a.id)) for a in available_agents]
            workloads.sort(key=lambda x: x[1].current_load_percentage)
            return workloads[0][0]

    async def allocate_work(
        self,
        agent_id: int,
        role: AgentRole,
        task_id: Optional[int] = None,
        project_id: Optional[int] = None,
        priority: str = "normal",
        instructions: Optional[str] = None,
        deadline: Optional[datetime] = None,
        assigned_by: Optional[int] = None,
    ) -> RoleAssignment:
        """Create a role assignment."""
        # Validate agent exists
        agent = await self.db.get(Agent, agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")

        # Validate task/project if provided
        if task_id:
            task = await self.db.get(Task, task_id)
            if not task:
                raise ValueError(f"Task {task_id} not found")

        if project_id:
            project = await self.db.get(Project, project_id)
            if not project:
                raise ValueError(f"Project {project_id} not found")

        # Create assignment
        assignment = RoleAssignment(
            agent_id=agent_id,
            assigned_role=role,
            task_id=task_id,
            project_id=project_id,
            priority=priority,
            instructions=instructions,
            deadline=deadline,
            status="pending",
            assigned_by=assigned_by,
        )

        self.db.add(assignment)
        await self.db.flush()
        await self.db.refresh(assignment)

        logger.info(f"Created role assignment: Agent {agent_id} -> Role {role.value} for Task {task_id}/Project {project_id}")

        return assignment

    async def auto_allocate_work(
        self,
        task_description: str,
        required_role: AgentRole,
        task_id: Optional[int] = None,
        project_id: Optional[int] = None,
        priority: str = "normal",
        instructions: Optional[str] = None,
        deadline: Optional[datetime] = None,
        assigned_by: Optional[int] = None,
        ceo_agent: Optional[Agent] = None,
    ) -> Optional[RoleAssignment]:
        """Intelligently allocate work to the best available agent."""
        # Find available agents for this role
        available_agents = await self.find_available_agents_by_role(required_role)

        if not available_agents:
            logger.warning(f"No available agents for role {required_role.value}")
            return None

        # Use LLM to select best agent
        best_agent = await self.llm_match_agent_to_task(
            task_description=task_description,
            required_role=required_role,
            available_agents=available_agents,
            ceo_agent=ceo_agent,
        )

        if not best_agent:
            return None

        # Create the assignment
        assignment = await self.allocate_work(
            agent_id=best_agent.id,
            role=required_role,
            task_id=task_id,
            project_id=project_id,
            priority=priority,
            instructions=instructions,
            deadline=deadline,
            assigned_by=assigned_by,
        )

        return assignment

    async def accept_assignment(self, assignment_id: int) -> RoleAssignment:
        """Mark an assignment as accepted by the agent."""
        assignment = await self.db.get(RoleAssignment, assignment_id)
        if not assignment:
            raise ValueError(f"Assignment {assignment_id} not found")

        assignment.status = "accepted"
        assignment.accepted_at = datetime.now(timezone.utc)

        # Update agent state
        agent = await self.db.get(Agent, assignment.agent_id)
        if agent:
            agent.state = AgentState.ASSIGNED

        await self.db.commit()
        await self.db.refresh(assignment)

        logger.info(f"Assignment {assignment_id} accepted by agent {assignment.agent_id}")
        return assignment

    async def complete_assignment(self, assignment_id: int) -> RoleAssignment:
        """Mark an assignment as completed."""
        assignment = await self.db.get(RoleAssignment, assignment_id)
        if not assignment:
            raise ValueError(f"Assignment {assignment_id} not found")

        assignment.status = "completed"
        assignment.completed_at = datetime.now(timezone.utc)

        # Update agent state back to IDLE
        agent = await self.db.get(Agent, assignment.agent_id)
        if agent:
            agent.state = AgentState.COMPLETED

        await self.db.commit()
        await self.db.refresh(assignment)

        logger.info(f"Assignment {assignment_id} completed by agent {assignment.agent_id}")
        return assignment

    async def fail_assignment(self, assignment_id: int, reason: str) -> RoleAssignment:
        """Mark an assignment as failed."""
        assignment = await self.db.get(RoleAssignment, assignment_id)
        if not assignment:
            raise ValueError(f"Assignment {assignment_id} not found")

        assignment.status = "failed"
        assignment.completed_at = datetime.now(timezone.utc)

        # Store failure reason in instructions (append)
        if assignment.instructions:
            assignment.instructions += f"\n\n[FAILED: {reason}]"
        else:
            assignment.instructions = f"[FAILED: {reason}]"

        # Update agent state
        agent = await self.db.get(Agent, assignment.agent_id)
        if agent:
            agent.state = AgentState.FAILED

        await self.db.commit()
        await self.db.refresh(assignment)

        logger.warning(f"Assignment {assignment_id} failed: {reason}")
        return assignment

    async def get_project_role_summary(self, project_id: int) -> ProjectRoleSummary:
        """Get role assignment summary for a project."""
        project = await self.db.get(Project, project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")

        result = await self.db.execute(
            select(RoleAssignment)
            .where(RoleAssignment.project_id == project_id)
            .options(selectinload(RoleAssignment.agent))
            .order_by(RoleAssignment.created_at.desc())
        )
        assignments = list(result.scalars().all())

        # Build summary
        by_role = {}
        by_status = {}

        for assignment in assignments:
            role_key = assignment.assigned_role.value
            status_key = assignment.status

            by_role[role_key] = by_role.get(role_key, 0) + 1
            by_status[status_key] = by_status.get(status_key, 0) + 1

        # Convert to response schema
        assignment_responses = []
        for assignment in assignments:
            assignment_responses.append({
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
            })

        return ProjectRoleSummary(
            project_id=project_id,
            project_title=project.title,
            total_assignments=len(assignments),
            by_role=by_role,
            by_status=by_status,
            assignments=assignment_responses,
        )

    async def rebalance_workload(
        self,
        project_id: Optional[int] = None,
        max_load_threshold: float = 80.0,
    ) -> list[dict]:
        """Rebalance workload by reassigning tasks from overloaded agents."""
        actions = []

        # Get all assignments for the project (or all if no project specified)
        query = select(RoleAssignment).where(
            and_(
                RoleAssignment.status.in_(["pending", "accepted", "in_progress"]),
            )
        )
        if project_id:
            query = query.where(RoleAssignment.project_id == project_id)

        result = await self.db.execute(query)
        active_assignments = list(result.scalars().all())

        # Check each agent's workload
        overloaded_agents = set()
        for assignment in active_assignments:
            workload = await self.get_agent_workload(assignment.agent_id)
            if workload.current_load_percentage > max_load_threshold:
                overloaded_agents.add(assignment.agent_id)

        # For each overloaded agent, try to reassign some tasks
        for agent_id in overloaded_agents:
            agent = await self.db.get(Agent, agent_id)
            if not agent:
                continue

            # Find assignments for this agent
            agent_assignments = [a for a in active_assignments if a.agent_id == agent_id]

            # Try to reassign the lowest priority tasks
            agent_assignments.sort(key=lambda x: {"critical": 0, "high": 1, "normal": 2, "low": 3}.get(x.priority, 2))

            for assignment in agent_assignments[:2]:  # Reassign up to 2 tasks
                # Find alternative agent
                alternative_agents = await self.find_available_agents_by_role(
                    assignment.assigned_role,
                    exclude_agent_ids=[agent_id],
                )

                if alternative_agents:
                    # Select agent with lowest workload
                    workloads = [(a, await self.get_agent_workload(a.id)) for a in alternative_agents]
                    workloads.sort(key=lambda x: x[1].current_load_percentage)
                    best_alternative = workloads[0][0]

                    # Reassign
                    assignment.agent_id = best_alternative.id
                    assignment.status = "pending"  # Reset to pending for new agent
                    assignment.instructions = f"[Reassigned from Agent {agent_id} due to workload balance]\n\n{assignment.instructions or ''}"

                    actions.append({
                        "action": "reassigned",
                        "assignment_id": assignment.id,
                        "from_agent": agent_id,
                        "to_agent": best_alternative.id,
                        "reason": "workload_balance",
                    })

                    logger.info(f"Reassigned assignment {assignment.id} from agent {agent_id} to {best_alternative.id}")

        if actions:
            await self.db.commit()

        return actions


# Singleton instance for easy access
_allocator_instance: Optional[RoleAllocator] = None


def get_role_allocator(db_session: AsyncSession) -> RoleAllocator:
    """Get or create role allocator instance with current session."""
    # Always create new instance with current session to avoid stale session issues
    return RoleAllocator(db_session)
