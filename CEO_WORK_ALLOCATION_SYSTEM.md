# CEO Work Allocation & Role Assignment System

## Overview

This system enables the CEO to allocate work based on LLMs and assign roles to tasks/projects dynamically. The CEO can use intelligent LLM-based auto-allocation or manually assign specific agents to roles.

## Key Features

### 1. **LLM-Based Intelligent Allocation**
- CEO provides project requirements
- LLM analyzes requirements and determines optimal allocation strategy
- Automatically matches agents to roles based on:
  - Role compatibility
  - Current workload
  - Model capabilities
  - Fair distribution

### 2. **Dynamic Role Assignment**
- Assign agents to specific roles (CEO, CTO, Manager, Employee, etc.)
- Support for specialized roles (UX_DESIGNER, ARCHITECT, TEST_ENGINEER, etc.)
- Custom role creation capability
- No hardcoded limits on roles

### 3. **Workload Balancing**
- Real-time workload monitoring
- Automatic rebalancing when agents overloaded (>80% capacity)
- Fair distribution across available agents
- Load percentage tracking per agent

### 4. **Hierarchical Enforcement**
- Maintains chain of command (CEO → CTO → Manager → Employee)
- Role-based communication constraints
- Proper escalation paths

### 5. **Priority System**
- Critical, High, Normal, Low priority levels
- Priority-based task assignment
- Deadline tracking

---

## Database Schema

### RoleAssignment Model

```python
class RoleAssignment(Base):
    id: int
    agent_id: int  # Agent being assigned
    task_id: int | None  # Optional specific task
    project_id: int | None  # Project context
    assigned_role: AgentRole  # Role for this assignment
    priority: str  # low, normal, high, critical
    instructions: str | None  # CEO's instructions
    deadline: datetime | None
    status: str  # pending, accepted, in_progress, completed, failed
    assigned_by: int | None  # CEO who assigned
    created_at: datetime
    accepted_at: datetime | None
    completed_at: datetime | None
```

---

## API Endpoints

### Role Assignment Endpoints (`/api/roles`)

#### 1. **Manual Role Assignment**
```http
POST /api/roles/assign
Content-Type: application/json

{
  "agent_id": 1,
  "role": "cto",
  "task_id": null,
  "project_id": 5,
  "priority": "high",
  "instructions": "Lead the technical architecture design",
  "deadline": "2026-03-25T00:00:00Z"
}
```

**Response:**
```json
{
  "id": 1,
  "agent_id": 1,
  "agent_name": "Agent-CTO-1",
  "agent_role": "cto",
  "task_id": null,
  "project_id": 5,
  "assigned_role": "cto",
  "priority": "high",
  "deadline": "2026-03-25T00:00:00Z",
  "instructions": "Lead the technical architecture design",
  "status": "pending",
  "created_at": "2026-03-18T10:00:00Z",
  "accepted_at": null,
  "completed_at": null
}
```

---

#### 2. **Bulk Work Allocation**
```http
POST /api/roles/allocate
Content-Type: application/json

{
  "project_id": 5,
  "allocations": [
    {
      "agent_id": 1,
      "role": "cto",
      "task_id": null,
      "priority": "high",
      "instructions": "Design system architecture"
    },
    {
      "agent_id": 2,
      "role": "manager",
      "task_id": 10,
      "priority": "normal",
      "instructions": "Manage frontend development"
    }
  ],
  "strategy": "hierarchical",
  "auto_accept": true
}
```

---

#### 3. **LLM Auto-Allocation** ⭐
```http
POST /api/roles/auto-allocate
Content-Type: application/json

{
  "project_id": 5,
  "requirements": "Build a scalable e-commerce platform with React frontend and FastAPI backend",
  "preferred_strategy": "hierarchical",
  "auto_assign_roles": true,
  "min_agents": 3,
  "max_agents": 10,
  "required_roles": ["cto", "manager", "employee"],
  "priority": "high"
}
```

**What happens:**
1. LLM analyzes project requirements
2. Determines optimal allocation strategy
3. Finds available agents
4. Intelligently matches agents to roles
5. Creates assignments automatically

**Response:**
```json
{
  "project_id": 5,
  "total_allocations": 3,
  "successful_allocations": 3,
  "failed_allocations": 0,
  "assignments": [
    {
      "id": 1,
      "agent_id": 1,
      "agent_name": "Agent-CTO-1",
      "assigned_role": "cto",
      "priority": "high",
      "status": "pending",
      "instructions": "Selected for architecture expertise..."
    }
  ],
  "warnings": []
}
```

---

#### 4. **Query Assignments**
```http
GET /api/roles/assignments?project_id=5&status=pending&role=cto&limit=50
```

**Filters:**
- `project_id` - Filter by project
- `task_id` - Filter by task
- `agent_id` - Filter by agent
- `role` - Filter by assigned role
- `status` - pending, accepted, in_progress, completed, failed
- `limit` - Max results (default 50, max 500)

---

#### 5. **Get Workload Summary**
```http
GET /api/roles/workload?agent_id=1
```

**Response:**
```json
[
  {
    "agent_id": 1,
    "agent_name": "Agent-CTO-1",
    "agent_role": "cto",
    "active_tasks": 3,
    "pending_tasks": 1,
    "completed_tasks": 15,
    "total_assignments": 19,
    "current_load_percentage": 45.5,
    "available_capacity": true
  }
]
```

---

#### 6. **Get Project Role Summary**
```http
GET /api/roles/project/5/summary
```

**Response:**
```json
{
  "project_id": 5,
  "project_title": "E-commerce Platform",
  "total_assignments": 8,
  "by_role": {
    "cto": 1,
    "manager": 2,
    "employee": 5
  },
  "by_status": {
    "pending": 2,
    "accepted": 3,
    "in_progress": 2,
    "completed": 1
  },
  "assignments": [...]
}
```

---

#### 7. **Accept Assignment**
```http
PUT /api/roles/1/accept
```

Agent accepts the assignment (transitions status from `pending` to `accepted`).

---

#### 8. **Complete Assignment**
```http
PUT /api/roles/1/complete
```

Agent completes the assignment (transitions status to `completed`).

---

#### 9. **Fail Assignment**
```http
PUT /api/roles/1/fail?reason=Technical+blocker+requires+escalation
```

Mark assignment as failed with reason.

---

#### 10. **Rebalance Assignment**
```http
POST /api/roles/1/rebalance
```

Reassign to agent with lower workload if current agent is overloaded.

---

#### 11. **Get Assignment Statistics**
```http
GET /api/roles/stats/overview
```

**Response:**
```json
{
  "total_assignments": 50,
  "by_status": {
    "pending": 10,
    "accepted": 15,
    "in_progress": 15,
    "completed": 8,
    "failed": 2
  },
  "by_role": {
    "ceo": 2,
    "cto": 5,
    "manager": 10,
    "employee": 33
  },
  "by_priority": {
    "critical": 3,
    "high": 10,
    "normal": 30,
    "low": 7
  },
  "recent_24h": 12,
  "completion_rate": 16.0
}
```

---

### Project Workflow Triggers (`/api/projects/{project_id}`)

#### 1. **Trigger Role Allocation**
```http
POST /api/projects/5/trigger-role-allocation?auto_assign=true
```

**When to use:**
- CEO approves project plan
- Project moves from `PLANNING_REVIEW` → `TECHNICAL_STRATEGY`
- Manual trigger from CEO dashboard

**What happens:**
1. Retrieves workforce estimate from planning session
2. LLM decides allocation strategy
3. If `auto_assign=true`: LLM selects best agents for each role
4. If `auto_assign=false`: Creates pending assignments for CEO review
5. Updates project status to `TECHNICAL_STRATEGY`

---

#### 2. **Get Project Role Assignments**
```http
GET /api/projects/5/role-assignments
```

Get all role assignments for a project with full details.

---

#### 3. **Rebalance Project Workload**
```http
POST /api/projects/5/rebalance-workload?max_load_threshold=80.0
```

Identifies overloaded agents and redistributes their tasks.

---

#### 4. **Accept All Pending Assignments**
```http
POST /api/projects/5/accept-all-assignments
```

Convenience endpoint to accept all pending assignments at once.

---

## CEO Agent Capabilities

### LLM-Based Decision Making

The CEO agent now includes these methods:

#### `decide_work_allocation()`
```python
async def decide_work_allocation(
    project: Project,
    workforce_estimate: dict,
    available_agents: list[dict],
) -> WorkAllocationDecision:
    """
    LLM decides optimal allocation strategy.
    
    Returns:
    - strategy: hierarchical, parallel, or sequential
    - required_roles: List of roles needed
    - role_counts: How many agents per role
    - priority: Project priority
    - allocation_reasoning: Explanation
    - special_instructions: Per-role instructions
    """
```

#### `select_agent_for_role()`
```python
async def select_agent_for_role(
    role: AgentRole,
    task_description: str,
    available_agents: list[Agent],
    project_context: Optional[str] = None,
) -> Optional[RoleAssignmentDecision]:
    """
    LLM selects best agent for a specific role.
    
    Considers:
    - Role match
    - Model capabilities
    - Current availability
    - Past performance
    - Fair distribution
    
    Returns:
    - agent_id, agent_name, assigned_role
    - task_description, priority
    - confidence (0-100)
    - reasoning
    """
```

#### `evaluate_workload_balance()`
```python
async def evaluate_workload_balance(
    project: Project,
    current_assignments: list[dict],
) -> dict:
    """
    Evaluate if workload is fairly distributed.
    
    Returns:
    - is_balanced: bool
    - overloaded_agents: List[int]
    - underutilized_agents: List[int]
    - rebalancing_needed: bool
    - recommendations: str
    """
```

---

## Role Allocator Service

### Key Methods

#### `allocate_work()`
```python
async def allocate_work(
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
```

#### `auto_allocate_work()`
```python
async def auto_allocate_work(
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
    """
    Intelligently allocate work to best available agent using LLM.
    """
```

#### `get_agent_workload()`
```python
async def get_agent_workload(agent_id: int) -> AgentWorkloadResponse:
    """
    Calculate current workload for an agent.
    
    Returns:
    - active_tasks, pending_tasks, completed_tasks
    - total_assignments
    - current_load_percentage (0-100)
    - available_capacity (bool)
    """
```

#### `find_available_agents_by_role()`
```python
async def find_available_agents_by_role(
    role: AgentRole,
    exclude_agent_ids: Optional[list[int]] = None,
    min_capacity: float = 20.0,
) -> list[Agent]:
    """Find available agents for a specific role with sufficient capacity."""
```

#### `rebalance_workload()`
```python
async def rebalance_workload(
    project_id: Optional[int] = None,
    max_load_threshold: float = 80.0,
) -> list[dict]:
    """
    Rebalance workload by reassigning tasks from overloaded agents.
    """
```

---

## Workflow Example

### Complete CEO Work Allocation Flow

```
1. User creates project
   ↓
2. CEO agent analyzes requirements (LLM)
   POST /api/projects
   ↓
3. Planning agents propose architecture + workforce needs
   POST /api/projects/{id}/start-planning
   ↓
4. CEO reviews and approves plan
   POST /api/projects/{id}/ceo-approve
   ↓
5. Trigger role allocation
   POST /api/projects/{id}/trigger-role-allocation?auto_assign=true
   ↓
6. LLM decides allocation strategy
   - Determines required roles
   - Matches agents to roles
   - Creates assignments
   ↓
7. Agents notified via WebSocket
   ↓
8. Agents accept assignments
   PUT /api/roles/{assignment_id}/accept
   ↓
9. Agents start work
   ↓
10. CEO monitors progress
    GET /api/roles/project/{id}/summary
    GET /api/roles/workload
    ↓
11. Rebalance if needed
    POST /api/projects/{id}/rebalance-workload
    ↓
12. Agents complete assignments
    PUT /api/roles/{assignment_id}/complete
    ↓
13. Project completed
```

---

## Usage Examples

### Example 1: Manual Role Assignment

```python
import httpx

async with httpx.AsyncClient() as client:
    # CEO manually assigns CTO to project
    response = await client.post(
        "http://localhost:8000/api/roles/assign",
        json={
            "agent_id": 1,
            "role": "cto",
            "project_id": 5,
            "priority": "high",
            "instructions": "Design scalable microservices architecture",
        }
    )
    print(response.json())
```

### Example 2: LLM Auto-Allocation

```python
async with httpx.AsyncClient() as client:
    # CEO uses LLM to automatically allocate work
    response = await client.post(
        "http://localhost:8000/api/roles/auto-allocate",
        json={
            "project_id": 5,
            "requirements": "Build e-commerce platform with React and FastAPI",
            "preferred_strategy": "hierarchical",
            "auto_assign_roles": True,
            "min_agents": 3,
            "max_agents": 10,
            "required_roles": ["cto", "manager", "employee"],
            "priority": "high",
        }
    )
    print(response.json())
```

### Example 3: Check Workload

```python
async with httpx.AsyncClient() as client:
    # Get workload for all agents
    response = await client.get(
        "http://localhost:8000/api/roles/workload"
    )
    workloads = response.json()
    
    for agent in workloads:
        print(f"{agent['agent_name']}: {agent['current_load_percentage']}% loaded")
        print(f"  Active tasks: {agent['active_tasks']}")
        print(f"  Available: {agent['available_capacity']}")
```

### Example 4: Rebalance Overloaded Agents

```python
async with httpx.AsyncClient() as client:
    # Rebalance if any agent > 80% loaded
    response = await client.post(
        "http://localhost:8000/api/projects/5/rebalance-workload",
        params={"max_load_threshold": 80.0}
    )
    result = response.json()
    print(f"Rebalanced {result['rebalanced_count']} assignments")
```

---

## Frontend Integration (Coming Soon)

### CEO Dashboard Components

1. **Fleet Overview Panel**
   - Real-time agent status
   - Role breakdown
   - Workload visualization

2. **Work Allocation Panel**
   - LLM auto-allocate button
   - Manual assignment interface
   - Priority and deadline settings

3. **Role Assignment Modal**
   - Select agents
   - Assign roles
   - Set instructions
   - LLM recommendations

4. **Project Role View**
   - Visual hierarchy
   - Progress per role
   - Assignment status

5. **Workload Monitoring**
   - Load percentage charts
   - Overload alerts
   - Rebalance suggestions

---

## Best Practices

### 1. **Use LLM Auto-Allocation for Complex Projects**
- Let LLM analyze requirements and match agents intelligently
- Better than manual for projects with 5+ agents

### 2. **Monitor Workload Regularly**
- Check `/api/roles/workload` every 5-10 minutes
- Rebalance when agents exceed 80% load

### 3. **Set Clear Instructions**
- Provide detailed instructions in assignments
- LLM can generate instructions from requirements

### 4. **Use Priority System**
- Mark critical tasks appropriately
- Agents should prioritize by priority level

### 5. **Accept Assignments Promptly**
- Agents should accept assignments quickly
- Pending assignments block workflow

### 6. **Fail Fast**
- If blocked, fail the assignment with clear reason
- Allows CEO to reassign quickly

---

## Error Handling

### Common Errors

**400 Bad Request:**
- Invalid role name
- Missing required fields
- Insufficient available agents

**404 Not Found:**
- Agent not found
- Project not found
- Assignment not found

**500 Internal Error:**
- LLM service unavailable
- Database error
- Rebalancing failure

### Fallback Behavior

If LLM fails:
- Falls back to random selection from available agents
- Logs warning for manual review
- Continues workflow without blocking

---

## Configuration

### Environment Variables

No new environment variables required.

### Agent Requirements

For LLM-based allocation, ensure:
- At least one CEO agent is active and online
- CEO agent has valid vLLM endpoint
- CEO agent has sufficient context window (4096+ tokens)

---

## Future Enhancements

- [ ] Frontend dashboard implementation
- [ ] Real-time WebSocket notifications for assignments
- [ ] Assignment templates for common project types
- [ ] Historical performance tracking per agent
- [ ] Predictive workload forecasting
- [ ] Auto-scaling recommendations
- [ ] Integration with external project management tools

---

## Summary

This system provides the CEO with powerful tools to allocate work intelligently:

✅ **LLM-based auto-allocation** - Intelligent matching
✅ **Manual assignment** - Full control when needed
✅ **Workload balancing** - Prevents agent overload
✅ **Priority system** - Critical tasks get attention
✅ **Real-time monitoring** - Full visibility
✅ **Hierarchical enforcement** - Maintains chain of command
✅ **Flexible roles** - Support for specialized and custom roles

The CEO can now efficiently manage multiple projects with multiple agents, ensuring optimal work distribution and timely completion.
