"""
CEO Agent for Lucy Hierarchical Platform.

Uses LangChain with structured output to analyze project requirements,
determine if clarification is needed, and make high-level decisions.
"""

import json
import logging
from typing import Optional, List
from pydantic import BaseModel, Field

from langchain_core.prompts import ChatPromptTemplate
# We use standard langchain chat models; for vLLM we can use ChatOpenAI connected to our local endpoint
from langchain_openai import ChatOpenAI

from app.models import Agent, Project, AgentRole
from app.services.agent_registry import get_fleet_status, check_workforce_sufficiency

logger = logging.getLogger(__name__)

# --- Structured Output Schema ---

class CeoAnalysisOutput(BaseModel):
    is_clear: bool = Field(description="Whether the project requirements are clear enough to proceed to planning.")
    clarification_questions: List[str] = Field(description="If not clear, a minimum list of questions to ask the user.")
    project_scope: str = Field(description="A synthesized summary of the project scope if clear.")
    complexity_estimate: int = Field(description="Estimated complexity from 1-10.")

class CeoReviewOutput(BaseModel):
    approved: bool = Field(description="Whether the architecture proposed by planning agents is sound.")
    feedback: str = Field(description="Constructive feedback if rejected.")

class WorkAllocationDecision(BaseModel):
    """CEO's decision on work allocation across agents."""
    strategy: str = Field(description="Chosen allocation strategy: hierarchical, parallel, or sequential")
    required_roles: List[str] = Field(description="List of roles needed for this project")
    role_counts: dict = Field(description="Number of agents needed per role, e.g., {'cto': 1, 'manager': 2, 'employee': 5}")
    priority: str = Field(description="Project priority: low, normal, high, critical")
    allocation_reasoning: str = Field(description="Explanation of the allocation strategy")
    special_instructions: dict = Field(description="Special instructions per role, e.g., {'cto': 'Focus on scalability', 'manager': 'Agile methodology'}")

class RoleAssignmentDecision(BaseModel):
    """CEO's decision for assigning a specific role to an agent."""
    agent_id: int = Field(description="ID of the agent to assign")
    agent_name: str = Field(description="Name of the agent")
    assigned_role: str = Field(description="Role being assigned")
    task_description: str = Field(description="Brief description of the task")
    priority: str = Field(description="Task priority")
    confidence: float = Field(description="Confidence score 0-100 for this assignment")
    reasoning: str = Field(description="Why this agent was chosen for this role")

# --- CEO Services ---

class CeoAgentManager:
    """Manages CEO decision-making using LangChain structured outputs."""

    def __init__(self, db_agent: Agent):
        self.agent = db_agent
        # Keep CEO response budget within configured limits and safe context fraction.
        context_window = db_agent.context_window_tokens or 4096
        configured_max = db_agent.max_tokens or 1024
        ceo_max_tokens = min(configured_max, max(int(context_window * 0.35), 512))

        # Connect ChatOpenAI to vLLM endpoint
        self.llm = ChatOpenAI(
            model=db_agent.model_name or "default-model",
            api_key="EMPTY",
            base_url=f"{db_agent.endpoint}/v1",
            temperature=db_agent.temperature,
            max_tokens=ceo_max_tokens,
            top_p=db_agent.top_p or 0.9,
        )

    async def analyze_requirements(self, project: Project) -> CeoAnalysisOutput:
        """Analyze client requirements and decide if clarification is needed."""
        requirements = (project.client_requirements or "")[:4000]

        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are the CEO of an elite software development multi-agent organization. "
                       "Your job is to analyze client requirements and decide if they are actionable, "
                       "or if you must ask clarifying questions. Be concise and decisive. Keep project_scope under 120 words."),
            ("human", "Project Title: {title}\nRequirements: {requirements}")
        ])

        # We use with_structured_output if the model supports it. Many vLLM models support tool calling now.
        # Alternatively, we can prompt for JSON and parse. Assuming the model supports structured outputs (OpenAI-compatible).
        structured_llm = self.llm.with_structured_output(CeoAnalysisOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "title": project.title,
            "requirements": requirements
        })
        return result

    async def review_plan(self, project: Project, planning_output: dict) -> CeoReviewOutput:
        """Review the Level 0.5 planning output."""
        compact_plan = json.dumps(planning_output, ensure_ascii=True)[:6000]
        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are the CEO. Review the proposed architecture and workforce estimate for the project. "
                       "Approve it if it makes sense. If fundamentally flawed, reject and provide feedback. "
                       "If rejected, keep feedback concise (<= 120 words)."),
            ("human", "Project: {title}\nPlan: {plan}")
        ])

        structured_llm = self.llm.with_structured_output(CeoReviewOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "title": project.title,
            "plan": compact_plan
        })
        return result

    async def decide_work_allocation(
        self,
        project: Project,
        workforce_estimate: dict,
        available_agents: list[dict],
    ) -> WorkAllocationDecision:
        """Decide how to allocate work across available agents based on project needs."""
        requirements = (project.client_requirements or "")[:3000]
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are the CEO making strategic work allocation decisions.
Your task is to determine the optimal allocation strategy for a project.

Consider:
1. Project complexity and requirements
2. Available workforce (agents and their roles)
3. Workload balancing across agents
4. Priority and deadlines

Choose a strategy:
- **hierarchical**: For complex projects needing clear chain of command (CEO → CTO → Manager → Employee)
- **parallel**: For independent tasks that can run simultaneously
- **sequential**: For tasks with dependencies requiring ordered execution"""),
            ("human", """Project Title: {title}
Requirements: {requirements}
Complexity: {complexity}/10

Workforce Estimate: {workforce_estimate}

Available Agents: {available_agents}

Determine:
1. Best allocation strategy for this project
2. Required roles and how many agents per role
3. Priority level based on requirements
4. Special instructions for each role""")
        ])

        structured_llm = self.llm.with_structured_output(WorkAllocationDecision)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "title": project.title,
            "requirements": requirements,
            "complexity": project.estimated_complexity or 5,
            "workforce_estimate": json.dumps(workforce_estimate),
            "available_agents": json.dumps(available_agents),
        })
        
        logger.info(f"CEO decided work allocation strategy: {result.strategy}")
        return result

    async def select_agent_for_role(
        self,
        role: AgentRole,
        task_description: str,
        available_agents: list[Agent],
        project_context: Optional[str] = None,
    ) -> Optional[RoleAssignmentDecision]:
        """Use LLM to select the best agent for a specific role."""
        if not available_agents:
            return None

        # Prepare agent info
        agent_info = []
        for agent in available_agents:
            agent_info.append({
                "id": agent.id,
                "name": agent.name,
                "role": agent.role.value,
                "model": agent.model_name,
                "temperature": agent.temperature,
                "max_tokens": agent.max_tokens,
                "description": agent.description or "",
            })

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are assigning agents to roles for a project.
Select the BEST agent for the given role based on:
1. Role match (agent's role must match or be adaptable)
2. Model capabilities (match task complexity to model strength)
3. Current availability (prefer agents with lower workload)
4. Past performance (if description indicates specialization)

Be fair and balanced. Don't overload single agents."""),
            ("human", """Role Needed: {role}
Task Description: {task_description}
Project Context: {project_context}

Available Agents:
{agent_info}

Select the single best agent for this role. Provide:
- Agent ID and name
- Assigned role
- Task description (summarized)
- Priority (based on task urgency)
- Confidence score (0-100)
- Reasoning for this selection""")
        ])

        structured_llm = self.llm.with_structured_output(RoleAssignmentDecision)
        chain = prompt | structured_llm

        try:
            result = await chain.ainvoke({
                "role": role.value,
                "task_description": task_description[:1500],
                "project_context": project_context[:500] if project_context else "General project work",
                "agent_info": json.dumps(agent_info),
            })
            
            logger.info(f"CEO selected agent {result.agent_name} (ID: {result.agent_id}) for role {result.assigned_role}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to select agent for role: {e}")
            # Fallback: return first available agent
            if available_agents:
                agent = available_agents[0]
                return RoleAssignmentDecision(
                    agent_id=agent.id,
                    agent_name=agent.name,
                    assigned_role=role.value,
                    task_description=task_description[:200],
                    priority="normal",
                    confidence=50.0,
                    reasoning="Fallback selection due to LLM error",
                )
            return None

    async def evaluate_workload_balance(
        self,
        project: Project,
        current_assignments: list[dict],
    ) -> dict:
        """Evaluate if current workload distribution is balanced."""
        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are the CEO evaluating workload balance. Determine if work is fairly distributed."),
            ("human", """Project: {title}
Current Assignments: {assignments}

Evaluate:
1. Is workload balanced across agents?
2. Are any agents overloaded (>80% capacity)?
3. Are any agents underutilized (<20% capacity)?
4. Recommend rebalancing if needed.""")
        ])

        # Use generic structured output
        from pydantic import create_model
        BalanceOutput = create_model(
            "BalanceOutput",
            is_balanced=(bool, Field()),
            overloaded_agents=(List[int], Field()),
            underutilized_agents=(List[int], Field()),
            rebalancing_needed=(bool, Field()),
            recommendations=(str, Field()),
        )

        structured_llm = self.llm.with_structured_output(BalanceOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "title": project.title,
            "assignments": json.dumps(current_assignments),
        })
        
        return result.model_dump()
