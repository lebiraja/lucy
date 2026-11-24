"""
CEO Complete Workflow Service - Analysis, Planning, and Role Assignment.

Provides end-to-end workflow automation:
1. CEO analyzes client requirements
2. Creates planning session with Level 0.5 agents
3. Reviews and approves plan
4. Automatically assigns roles to agents (supporting multi-role)
5. Monitors execution and rebalances if needed
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Agent, AgentRole, OperationalStatus, InfrastructureStatus, AgentState,
    Project, ProjectStatus, PlanningSession, ProjectModule,
    RoleAssignment, Task,
)
from app.agents.ceo_agent import CeoAgentManager
from app.services.role_allocator import RoleAllocator
from app.services.ceo_monitor import CeoMonitoringService

logger = logging.getLogger(__name__)


class CeoWorkflowManager:
    """Manages complete CEO workflow from analysis to execution."""
    
    def __init__(self, db_session: AsyncSession):
        self.db = db_session
        self.allocator = RoleAllocator(db_session)
        self.monitor = CeoMonitoringService(db_session)
    
    async def execute_complete_workflow(
        self,
        project_id: int,
        ceo_agent_id: Optional[int] = None,
        auto_approve: bool = True,
    ) -> Dict[str, Any]:
        """
        Execute complete CEO workflow for a project.
        
        Steps:
        1. Find or use provided CEO agent
        2. Analyze client requirements
        3. Create planning session (Level 0.5 agents)
        4. Review and approve plan
        5. Assign roles to agents (multi-role support)
        6. Start execution
        
        Args:
            project_id: Project to process
            ceo_agent_id: Optional CEO agent ID (auto-detect if not provided)
            auto_approve: Auto-approve planning without manual review
        
        Returns:
            Workflow execution results
        """
        result = {
            "project_id": project_id,
            "workflow_status": "started",
            "steps_completed": [],
            "steps_failed": [],
            "assignments_created": 0,
            "agents_assigned": [],
        }
        
        try:
            # Step 1: Get project
            project = await self.db.get(Project, project_id)
            if not project:
                raise ValueError(f"Project {project_id} not found")
            
            result["project_title"] = project.title
            logger.info(f"Starting CEO workflow for project: {project.title}")
            result["steps_completed"].append("project_loaded")
            
            # Step 2: Find CEO agent
            ceo_agent = None
            if ceo_agent_id:
                ceo_agent = await self.db.get(Agent, ceo_agent_id)
            else:
                # Auto-detect CEO
                ceo_result = await self.db.execute(
                    select(Agent).where(
                        Agent.role == AgentRole.CEO,
                        Agent.is_active == True,
                        Agent.operational_status == OperationalStatus.ACTIVE,
                        Agent.infrastructure_status == InfrastructureStatus.ONLINE,
                    ).limit(1)
                )
                ceo_agent = ceo_result.scalar_one_or_none()
            
            if not ceo_agent:
                raise ValueError("No active CEO agent available")
            
            result["ceo_agent_id"] = ceo_agent.id
            result["ceo_agent_name"] = ceo_agent.name
            result["steps_completed"].append("ceo_identified")
            logger.info(f"Using CEO agent: {ceo_agent.name} (ID: {ceo_agent.id})")
            
            # Step 3: CEO analyzes requirements
            ceo_manager = CeoAgentManager(ceo_agent)
            analysis = await ceo_manager.analyze_requirements(project)
            
            result["requirements_analysis"] = {
                "is_clear": analysis.is_clear,
                "complexity_estimate": analysis.complexity_estimate,
                "project_scope": analysis.project_scope,
                "clarification_questions": analysis.clarification_questions if not analysis.is_clear else [],
            }
            result["steps_completed"].append("requirements_analyzed")
            logger.info(f"Requirements analysis complete: Clear={analysis.is_clear}, Complexity={analysis.complexity_estimate}/10")
            
            if not analysis.is_clear:
                result["workflow_status"] = "needs_clarification"
                result["clarification_needed"] = analysis.clarification_questions
                return result
            
            # Step 4: Create planning session (Level 0.5 agents)
            planning_session = PlanningSession(
                project_id=project_id,
                status="active",
            )
            self.db.add(planning_session)
            await self.db.flush()
            
            # Simulate planning output (in real system, this would use planning agents)
            planning_output = await self._generate_planning_output(
                project=project,
                analysis=analysis,
                ceo_manager=ceo_manager,
            )
            
            planning_session.architecture = planning_output.get("architecture")
            planning_session.module_breakdown = planning_output.get("modules")
            planning_session.tech_stack = planning_output.get("tech_stack")
            planning_session.workforce_estimate = planning_output.get("workforce")
            planning_session.execution_plan = planning_output.get("execution_plan")
            planning_session.status = "completed"
            planning_session.completed_at = datetime.now(timezone.utc)
            
            await self.db.flush()
            result["planning_session_id"] = planning_session.id
            result["steps_completed"].append("planning_created")
            logger.info(f"Planning session created: ID {planning_session.id}")
            
            # Step 5: CEO reviews plan
            if auto_approve:
                review_approved = True
                review_feedback = "Auto-approved"
            else:
                review = await ceo_manager.review_plan(project, planning_output)
                review_approved = review.approved
                review_feedback = review.feedback
            
            result["plan_review"] = {
                "approved": review_approved,
                "feedback": review_feedback,
            }
            
            if not review_approved:
                planning_session.status = "rejected"
                result["workflow_status"] = "plan_rejected"
                result["steps_completed"].append("plan_reviewed_rejected")
                return result
            
            result["steps_completed"].append("plan_approved")
            logger.info("Plan approved by CEO")
            
            # Step 6: Update project status
            project.status = ProjectStatus.TECHNICAL_STRATEGY
            project.required_agents = planning_output.get("workforce", {})
            project.task_metadata = {
                "strategy": "hierarchical",
                "priority": "normal",
                "complexity": analysis.complexity_estimate,
            }
            
            # Step 7: Assign roles to agents (with multi-role support)
            role_assignments = await self._assign_roles_intelligently(
                project=project,
                ceo_agent=ceo_agent,
                workforce_estimate=planning_output.get("workforce", {}),
            )
            
            result["assignments_created"] = len(role_assignments)
            result["agents_assigned"] = role_assignments
            result["steps_completed"].append("roles_assigned")
            logger.info(f"Created {len(role_assignments)} role assignments")
            
            # Step 8: Update workflow status
            result["workflow_status"] = "completed"
            result["steps_completed"].append("workflow_complete")
            
            logger.info(f"CEO workflow completed successfully for project {project_id}")
            
        except Exception as e:
            logger.exception(f"Workflow failed for project {project_id}: {e}")
            result["workflow_status"] = "failed"
            result["error"] = str(e)
            result["steps_failed"].append(str(e))
        
        return result
    
    async def _generate_planning_output(
        self,
        project: Project,
        analysis,
        ceo_manager: CeoAgentManager,
    ) -> Dict[str, Any]:
        """Generate planning output using CEO LLM."""
        
        # Use CEO to generate workforce estimate and architecture
        workforce_decision = await ceo_manager.decide_work_allocation(
            project=project,
            workforce_estimate={"complexity": analysis.complexity_estimate},
            available_agents=[],  # Not needed for planning
        )
        
        # Create architecture based on project type
        architecture = {
            "style": workforce_decision.strategy,
            "components": [],
            "description": f"{workforce_decision.strategy.capitalize()} architecture for {project.title}",
        }
        
        # Generate modules based on requirements
        modules = []
        requirements_lower = (project.client_requirements or "").lower()
        
        if "react" in requirements_lower or "frontend" in requirements_lower:
            modules.append({
                "name": "Frontend System",
                "technology": "React",
                "complexity": 6,
                "description": "React-based user interface",
            })
        
        if "fastapi" in requirements_lower or "backend" in requirements_lower or "api" in requirements_lower:
            modules.append({
                "name": "Backend APIs",
                "technology": "FastAPI",
                "complexity": 7,
                "description": "RESTful API services",
            })
        
        if "database" in requirements_lower or "postgresql" in requirements_lower or "db" in requirements_lower:
            modules.append({
                "name": "Database Layer",
                "technology": "PostgreSQL",
                "complexity": 5,
                "description": "Database schema and queries",
            })
        
        # Default modules if none detected
        if not modules:
            modules = [
                {"name": "Core System", "technology": "General", "complexity": 5},
                {"name": "Integration Layer", "technology": "APIs", "complexity": 6},
            ]
        
        # Tech stack
        tech_stack = {
            "frontend": ["React", "TypeScript", "TailwindCSS"],
            "backend": ["FastAPI", "Python", "PostgreSQL"],
            "infrastructure": ["Docker", "Kubernetes"],
        }
        
        return {
            "architecture": architecture,
            "modules": modules,
            "tech_stack": tech_stack,
            "workforce": workforce_decision.role_counts,
            "execution_plan": {
                "phases": [
                    {"name": "Planning", "duration_days": 2},
                    {"name": "Development", "duration_days": 10},
                    {"name": "Testing", "duration_days": 3},
                    {"name": "Deployment", "duration_days": 1},
                ],
                "strategy": workforce_decision.strategy,
                "priority": workforce_decision.priority,
            },
        }
    
    async def _assign_roles_intelligently(
        self,
        project: Project,
        ceo_agent: Agent,
        workforce_estimate: Dict[str, int],
    ) -> List[Dict[str, Any]]:
        """
        Intelligently assign roles to agents with multi-role support.
        
        Strategy:
        1. Find agents that can fulfill required roles
        2. Support multi-role (one agent can have multiple roles)
        3. Balance workload across agents
        4. Prioritize agents with appropriate capabilities
        """
        assignments = []
        
        # Get all available agents
        available_result = await self.db.execute(
            select(Agent).where(
                Agent.is_active == True,
                Agent.operational_status == OperationalStatus.ACTIVE,
                Agent.infrastructure_status == InfrastructureStatus.ONLINE,
                Agent.state.in_([AgentState.IDLE, AgentState.COMPLETED]),
            ).options(selectinload(Agent.role_assignments))
        )
        available_agents = list(result.scalars().all())
        
        logger.info(f"Found {len(available_agents)} available agents for role assignment")
        
        # For each required role, find best agent
        for role_str, needed_count in workforce_estimate.items():
            try:
                required_role = AgentRole(role_str.lower())
            except ValueError:
                logger.warning(f"Invalid role in workforce estimate: {role_str}")
                continue
            
            # Find agents with this role (primary or secondary)
            matching_agents = []
            for agent in available_agents:
                # Check primary role
                if agent.role == required_role:
                    matching_agents.append((agent, "primary", 0))
                # Check secondary roles
                elif agent.secondary_roles:
                    if role_str.lower() in [r.lower() for r in agent.secondary_roles]:
                        # Count current assignments for load balancing
                        current_load = len([
                            ra for ra in agent.role_assignments
                            if ra.status in ["pending", "accepted", "in_progress"]
                        ])
                        matching_agents.append((agent, "secondary", current_load))
            
            if not matching_agents:
                logger.warning(f"No available agents for role: {required_role.value}")
                continue
            
            # Sort by role type (primary first) then by load
            matching_agents.sort(key=lambda x: (0 if x[1] == "primary" else 1, x[2]))
            
            # Assign up to needed_count agents
            for i, (agent, role_type, load) in enumerate(matching_agents[:needed_count]):
                try:
                    assignment = await self.allocator.allocate_work(
                        agent_id=agent.id,
                        role=required_role,
                        project_id=project.id,
                        priority="normal",
                        instructions=f"Assigned to {project.title} as {role_type} {required_role.value}",
                        assigned_by=ceo_agent.id,
                    )
                    
                    assignments.append({
                        "assignment_id": assignment.id,
                        "agent_id": agent.id,
                        "agent_name": agent.name,
                        "assigned_role": required_role.value,
                        "role_type": role_type,
                        "current_load": load,
                        "priority": assignment.priority,
                    })
                    
                    logger.info(
                        f"Assigned agent {agent.name} (ID: {agent.id}) to role {required_role.value} "
                        f"as {role_type} role (load: {load})"
                    )
                    
                except Exception as e:
                    logger.error(f"Failed to assign agent {agent.id} to role {required_role.value}: {e}")
        
        return assignments
    
    async def get_agent_multi_role_capabilities(self, agent_id: int) -> Dict[str, Any]:
        """Get all roles an agent can fulfill (primary + secondary)."""
        agent = await self.db.get(Agent, agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")
        
        all_roles = [agent.role.value]
        if agent.secondary_roles:
            all_roles.extend(agent.secondary_roles)
        
        # Get current workload
        workload = await self.allocator.get_agent_workload(agent_id)
        
        return {
            "agent_id": agent_id,
            "agent_name": agent.name,
            "primary_role": agent.role.value,
            "secondary_roles": agent.secondary_roles or [],
            "all_roles": all_roles,
            "can_take_more_work": workload.available_capacity,
            "current_load_percentage": workload.current_load_percentage,
            "active_assignments": workload.active_tasks,
        }
    
    async def rebalance_multi_role_assignments(
        self,
        project_id: int,
        max_load_threshold: float = 80.0,
    ) -> Dict[str, Any]:
        """
        Rebalance assignments considering multi-role capabilities.
        
        If an agent is overloaded, find another agent who:
        1. Has the required role (primary or secondary)
        2. Has capacity (< max_load_threshold)
        """
        result = {
            "project_id": project_id,
            "rebalanced_count": 0,
            "actions": [],
        }
        
        # Get all assignments for this project
        assignments_result = await self.db.execute(
            select(RoleAssignment).where(
                RoleAssignment.project_id == project_id,
                RoleAssignment.status.in_(["pending", "accepted", "in_progress"]),
            )
        )
        active_assignments = list(assignments_result.scalars().all())
        
        # Check each agent's workload
        overloaded_agents = set()
        for assignment in active_assignments:
            workload = await self.allocator.get_agent_workload(assignment.agent_id)
            if workload.current_load_percentage > max_load_threshold:
                overloaded_agents.add(assignment.agent_id)
        
        # Reassign tasks from overloaded agents
        for agent_id in overloaded_agents:
            agent = await self.db.get(Agent, agent_id)
            if not agent:
                continue
            
            # Find assignments for this agent
            agent_assignments = [a for a in active_assignments if a.agent_id == agent_id]
            
            for assignment in agent_assignments:
                # Find alternative agent with same role capability
                alternative_agents = await self._find_agents_with_role(
                    required_role=assignment.assigned_role,
                    exclude_agent_ids=[agent_id],
                    max_load=max_load_threshold,
                )
                
                if alternative_agents:
                    # Select agent with lowest load
                    alternative_agents.sort(
                        key=lambda x: x.get("current_load_percentage", 100)
                    )
                    best_alternative = alternative_agents[0]
                    
                    # Reassign
                    assignment.agent_id = best_alternative["agent_id"]
                    assignment.status = "pending"  # Reset for new agent to accept
                    assignment.instructions = (
                        f"[Reassigned from Agent {agent_id} due to workload balance]\n\n"
                        f"{assignment.instructions or ''}"
                    )
                    
                    result["rebalanced_count"] += 1
                    result["actions"].append({
                        "assignment_id": assignment.id,
                        "from_agent": agent_id,
                        "to_agent": best_alternative["agent_id"],
                        "to_agent_name": best_alternative["agent_name"],
                        "role": assignment.assigned_role.value,
                        "reason": "workload_balance",
                    })
                    
                    logger.info(
                        f"Rebalanced assignment {assignment.id} from agent {agent_id} "
                        f"to agent {best_alternative['agent_id']} ({best_alternative['agent_name']})"
                    )
        
        if result["actions"]:
            await self.db.commit()
        
        return result
    
    async def _find_agents_with_role(
        self,
        required_role: AgentRole,
        exclude_agent_ids: List[int],
        max_load: float = 80.0,
    ) -> List[Dict[str, Any]]:
        """Find agents who can fulfill a role (primary or secondary) with capacity."""
        result = await self.db.execute(
            select(Agent).where(
                Agent.is_active == True,
                Agent.operational_status == OperationalStatus.ACTIVE,
                Agent.infrastructure_status == InfrastructureStatus.ONLINE,
                Agent.state.in_([AgentState.IDLE, AgentState.COMPLETED]),
                ~Agent.id.in_(exclude_agent_ids),
            )
        )
        agents = list(result.scalars().all())
        
        matching = []
        for agent in agents:
            can_fulfill = False
            role_type = "none"
            
            if agent.role == required_role:
                can_fulfill = True
                role_type = "primary"
            elif agent.secondary_roles:
                if required_role.value.lower() in [r.lower() for r in agent.secondary_roles]:
                    can_fulfill = True
                    role_type = "secondary"
            
            if can_fulfill:
                workload = await self.allocator.get_agent_workload(agent.id)
                if workload.current_load_percentage < max_load:
                    matching.append({
                        "agent_id": agent.id,
                        "agent_name": agent.name,
                        "role_type": role_type,
                        "current_load_percentage": workload.current_load_percentage,
                        "available_capacity": workload.available_capacity,
                    })
        
        return matching


def get_ceo_workflow_manager(db_session: AsyncSession) -> CeoWorkflowManager:
    """Get CEO workflow manager instance."""
    return CeoWorkflowManager(db_session)
