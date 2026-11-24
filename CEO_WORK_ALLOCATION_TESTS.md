# CEO Work Allocation System - Integration Test Suite

## Test Plan

This document outlines comprehensive tests to verify the CEO work allocation system works correctly with parallel agent execution.

---

## Test 1: Create CEO Agent

```bash
# Create CEO agent
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "CEO-Agent-1",
    "endpoint": "http://192.168.73.41:9002",
    "role": "ceo",
    "is_orchestrator": true,
    "temperature": 0.7,
    "max_tokens": 2048,
    "context_window_tokens": 8192
  }'
```

**Expected:** CEO agent created with ID (e.g., 1)

---

## Test 2: Create CTO Agent

```bash
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "CTO-Agent-1",
    "endpoint": "http://192.168.73.41:9003",
    "role": "cto",
    "temperature": 0.5,
    "max_tokens": 2048
  }'
```

**Expected:** CTO agent created

---

## Test 3: Create Manager Agent

```bash
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Manager-Agent-1",
    "endpoint": "http://192.168.73.41:9004",
    "role": "manager",
    "temperature": 0.6,
    "max_tokens": 1536
  }'
```

**Expected:** Manager agent created

---

## Test 4: Create Employee Agents (Multiple for Parallel Testing)

```bash
# Employee 1
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Employee-Agent-1",
    "endpoint": "http://192.168.73.41:9005",
    "role": "employee",
    "temperature": 0.7,
    "max_tokens": 1024
  }'

# Employee 2
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Employee-Agent-2",
    "endpoint": "http://192.168.73.41:9006",
    "role": "employee",
    "temperature": 0.7,
    "max_tokens": 1024
  }'

# Employee 3
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Employee-Agent-3",
    "endpoint": "http://192.168.73.41:9007",
    "role": "employee",
    "temperature": 0.7,
    "max_tokens": 1024
  }'
```

**Expected:** 3 employee agents created

---

## Test 5: Verify All Agents Created

```bash
curl http://localhost:8000/api/agents
```

**Expected:** List of all agents with different roles

---

## Test 6: Check Agent Health (Parallel Health Check)

```bash
curl http://localhost:8000/api/agents/health
```

**Expected:** All agents checked in parallel, infrastructure status updated

---

## Test 7: Create a Project

```bash
curl -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "E-commerce Platform Development",
    "client_requirements": "Build a full-stack e-commerce platform with React frontend, FastAPI backend, PostgreSQL database. Include user authentication, product catalog, shopping cart, payment integration, and admin dashboard. Must be scalable and secure.",
    "deadline": "2026-04-18T00:00:00Z"
  }'
```

**Expected:** Project created with ID (e.g., 1), status: "intake"

---

## Test 8: Get Fleet Status (CEO Awareness)

```bash
curl http://localhost:8000/api/agents/fleet-status
```

**Expected Response:**
```json
{
  "total_agents": 6,
  "ready_count": 6,
  "under_review_count": 0,
  "offline_count": 0,
  "by_role": [
    {"role": "ceo", "ready": 1, "total": 1},
    {"role": "cto", "ready": 1, "total": 1},
    {"role": "manager", "ready": 1, "total": 1},
    {"role": "employee", "ready": 3, "total": 3}
  ]
}
```

---

## Test 9: Get Fleet Summary (Deep CEO Awareness)

```bash
curl http://localhost:8000/api/agents/fleet-summary
```

**Expected:** Detailed breakdown with individual agent details, workload, token stats

---

## Test 10: Manual Role Assignment

```bash
# Assign CTO to project
curl -X POST http://localhost:8000/api/roles/assign \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": 2,
    "role": "cto",
    "project_id": 1,
    "priority": "high",
    "instructions": "Design scalable microservices architecture for e-commerce platform"
  }'
```

**Expected:** Assignment created, status: "pending"

---

## Test 11: Bulk Work Allocation

```bash
curl -X POST http://localhost:8000/api/roles/allocate \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": 1,
    "allocations": [
      {
        "agent_id": 3,
        "role": "manager",
        "priority": "normal",
        "instructions": "Manage frontend development team"
      },
      {
        "agent_id": 4,
        "role": "employee",
        "priority": "normal",
        "instructions": "Develop React components"
      }
    ],
    "strategy": "hierarchical",
    "auto_accept": false
  }'
```

**Expected:** Multiple assignments created

---

## Test 12: LLM-Based Auto-Allocation ⭐ (Key Test)

```bash
curl -X POST http://localhost:8000/api/roles/auto-allocate \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": 1,
    "requirements": "Build e-commerce platform with React and FastAPI",
    "preferred_strategy": "hierarchical",
    "auto_assign_roles": true,
    "min_agents": 3,
    "max_agents": 6,
    "required_roles": ["cto", "manager", "employee"],
    "priority": "high"
  }'
```

**Expected:**
- LLM analyzes requirements
- Determines optimal allocation strategy
- Selects best agents based on role, workload, capabilities
- Creates assignments automatically
- Returns allocation results with reasoning

---

## Test 13: Get Workload Summary

```bash
curl http://localhost:8000/api/roles/workload
```

**Expected:** Workload for all agents showing:
- active_tasks, pending_tasks, completed_tasks
- current_load_percentage (0-100%)
- available_capacity (boolean)

---

## Test 14: Get Project Role Summary

```bash
curl http://localhost:8000/api/roles/project/1/summary
```

**Expected:**
```json
{
  "project_id": 1,
  "project_title": "E-commerce Platform Development",
  "total_assignments": 5,
  "by_role": {"cto": 1, "manager": 1, "employee": 3},
  "by_status": {"pending": 3, "accepted": 2},
  "assignments": [...]
}
```

---

## Test 15: Accept Assignment (Agent Action)

```bash
curl -X PUT http://localhost:8000/api/roles/1/accept
```

**Expected:** Assignment status changes to "accepted", agent state: "ASSIGNED"

---

## Test 16: Trigger Role Allocation from Project

```bash
curl -X POST http://localhost:8000/api/projects/1/trigger-role-allocation?auto_assign=true
```

**Expected:**
- Retrieves planning session
- LLM decides allocation strategy
- Auto-assigns agents to roles
- Updates project status to "technical_strategy"

---

## Test 17: Parallel Task Execution

```bash
# Create a parallel task
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Review the codebase for security vulnerabilities",
    "strategy": "parallel",
    "agent_ids": [4, 5, 6]
  }'
```

**Expected:**
- Task created with strategy: "parallel"
- All 3 agents execute simultaneously
- Results aggregated

---

## Test 18: Check Assignment Statistics

```bash
curl http://localhost:8000/api/roles/stats/overview
```

**Expected:**
```json
{
  "total_assignments": 5,
  "by_status": {"pending": 2, "accepted": 2, "completed": 1},
  "by_role": {"cto": 1, "manager": 1, "employee": 3},
  "by_priority": {"high": 2, "normal": 3},
  "recent_24h": 5,
  "completion_rate": 20.0
}
```

---

## Test 19: Rebalance Workload

```bash
curl -X POST http://localhost:8000/api/projects/1/rebalance-workload?max_load_threshold=80.0
```

**Expected:** Identifies overloaded agents, redistributes tasks if needed

---

## Test 20: Complete Assignment

```bash
curl -X PUT http://localhost:8000/api/roles/1/complete
```

**Expected:** Assignment status: "completed", agent state: "COMPLETED"

---

## Test 21: Query Assignments with Filters

```bash
# Filter by project
curl "http://localhost:8000/api/roles/assignments?project_id=1"

# Filter by status
curl "http://localhost:8000/api/roles/assignments?status=pending"

# Filter by role
curl "http://localhost:8000/api/roles/assignments?role=employee"

# Filter by agent
curl "http://localhost:8000/api/roles/assignments?agent_id=4"
```

**Expected:** Filtered results based on query parameters

---

## Test 22: Fail Assignment with Reason

```bash
curl -X PUT "http://localhost:8000/api/roles/1/fail?reason=Technical+blocker+requires+escalation"
```

**Expected:** Assignment status: "failed", reason recorded

---

## Test 23: Delete Pending Assignment

```bash
curl -X DELETE http://localhost:8000/api/roles/5
```

**Expected:** Assignment removed (only works for pending status)

---

## Test 24: Accept All Pending Assignments

```bash
curl -X POST http://localhost:8000/api/projects/1/accept-all-assignments
```

**Expected:** All pending assignments for project accepted at once

---

## Test 25: Verify Parallel Agent Execution

```bash
# Create task with COUNCIL strategy (parallel deliberation)
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "What is the best architecture for a scalable e-commerce platform?",
    "strategy": "council",
    "agent_ids": [1, 2, 3, 4]
  }'
```

**Expected:**
- Stage 1: All 4 agents answer in parallel
- Stage 2: Anonymous peer review in parallel
- Stage 3: Chairman synthesis
- Full deliberation results

---

## Test 26: Monitor Real-time Logs (WebSocket)

Connect to: `ws://localhost:3010/api/ws/logs`

**Expected:** Real-time log stream showing:
- Agent assignments
- Task execution
- Parallel execution events
- Completion notifications

---

## Test 27: Hierarchical Task Execution

```bash
# Create hierarchical task
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Build the complete e-commerce platform",
    "strategy": "hierarchical",
    "agent_ids": [1, 2, 3, 4, 5, 6]
  }'
```

**Expected:**
- CEO analyzes and delegates
- CTO creates technical strategy
- Manager breaks into tasks
- Employees execute in parallel
- Roll-up completion

---

## Test 28: Check Agent Token Usage

```bash
curl http://localhost:8000/api/agents/fleet-token-summary
```

**Expected:** Token usage stats for all agents

---

## Test 29: Verify Database State

```bash
# Check role assignments in database
docker compose exec db psql -U lucy -d lucy_db -c \
  "SELECT id, agent_id, assigned_role, status, project_id, created_at FROM role_assignments ORDER BY created_at DESC LIMIT 10;"
```

**Expected:** Role assignments properly stored

---

## Test 30: End-to-End Project Workflow

```bash
# 1. Create project
PROJECT_ID=$(curl -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Test Project E2E",
    "client_requirements": "Complete testing system"
  }' | jq -r '.id')

# 2. Trigger role allocation
curl -X POST "http://localhost:8000/api/projects/${PROJECT_ID}/trigger-role-allocation?auto_assign=true"

# 3. Accept all assignments
curl -X POST "http://localhost:8000/api/projects/${PROJECT_ID}/accept-all-assignments"

# 4. Monitor progress
curl "http://localhost:8000/api/roles/project/${PROJECT_ID}/summary"

# 5. Check workload
curl http://localhost:8000/api/roles/workload
```

**Expected:** Complete workflow executes successfully

---

## Parallel Execution Verification

### Key Points to Verify:

1. **Multiple LLM Calls in Parallel:**
   - Check `role_allocator.py` uses `asyncio.gather()` for parallel agent queries
   - Verify CEO agent can query multiple agents simultaneously
   - Confirm workload checks don't block each other

2. **Agent Independence:**
   - Each agent has its own vLLM endpoint
   - Agents can execute tasks concurrently
   - No shared state between agent executions

3. **Database Concurrency:**
   - Async sessions allow parallel database operations
   - Role assignments don't lock each other
   - Workload calculations are non-blocking

4. **WebSocket Broadcasting:**
   - Real-time updates for all parallel operations
   - Logs streamed as events happen
   - No blocking on broadcast

---

## Success Criteria

✅ **All 30 tests pass**
✅ **Agents execute in parallel** (verified via timestamps and logs)
✅ **LLM-based allocation works** (CEO can intelligently assign roles)
✅ **Workload balancing functions** (agents don't get overloaded)
✅ **Hierarchy maintained** (CEO → CTO → Manager → Employee)
✅ **Real-time monitoring works** (WebSocket logs stream properly)
✅ **Database persistence correct** (all assignments stored)
✅ **Frontend can access all endpoints** (no CORS or proxy issues)

---

## Performance Benchmarks

- **Role Allocation:** < 5 seconds for 10 agents
- **Workload Check:** < 1 second per agent (parallel)
- **Health Check:** < 3 seconds for all agents (parallel)
- **Task Execution:** Varies by task, but parallel execution should be faster than sequential

---

## Troubleshooting

### If LLM allocation fails:
- Check CEO agent endpoint is accessible
- Verify vLLM models are loaded
- Check timeout settings (120s default)

### If parallel execution is slow:
- Verify all agents have different endpoints
- Check network connectivity to vLLM servers
- Monitor GPU utilization on vLLM hosts

### If WebSocket doesn't connect:
- Verify Nginx proxy configuration
- Check WebSocket upgrade headers
- Ensure backend is running

---

## Next Steps After Testing

1. Review test results
2. Fix any failing tests
3. Optimize parallel execution
4. Add more test scenarios
5. Document edge cases
6. Create automated CI/CD tests
