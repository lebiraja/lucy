# Lab Report — Lucy: A Hierarchical Multi-Agent Orchestration Platform

| | |
|---|---|
| **Project** | Lucy — Multi-Agent Orchestration Platform |
| **Course / Lab** | *(fill in)* |
| **Student Name** | *(fill in)* |
| **Roll No.** | *(fill in)* |
| **Date** | August 2026 |

---

## Table of Contents

1. [Abstract](#1-abstract)
2. [Introduction](#2-introduction)
3. [Objectives](#3-objectives)
4. [Background Study](#4-background-study)
5. [System Architecture](#5-system-architecture)
6. [Implementation](#6-implementation)
7. [Testing and Results](#7-testing-and-results)
8. [Challenges Faced and Solutions](#8-challenges-faced-and-solutions)
9. [Limitations and Future Work](#9-limitations-and-future-work)
10. [Conclusion](#10-conclusion)
11. [References](#11-references)

---

## 1. Abstract

This report documents the design, implementation, and testing of **Lucy**, a hierarchical multi-agent orchestration platform that coordinates multiple Large Language Models (LLMs) served via **vLLM** across laboratory systems. The platform models an artificial organization — CEO, CTO, Manager, and Employee agents — that collaboratively converts raw client requirements into executed software tasks. A central orchestrator ingests requirements, spins up temporary planning agents to draft a high-level architecture, delegates modules through a strict management hierarchy, and monitors execution in real time. The system is built on a **FastAPI** backend with **PostgreSQL 16** for persistent state, **Redis** for short-term agent memory, a **React** admin dashboard for observability and control, and **Docker Compose** for reproducible deployment. Communication boundaries are enforced topologically (workers talk only to managers, managers only to the CTO, etc.), and all discourse is logged to the database for full auditability. Experimental validation confirmed all four task strategies (Sequential, Parallel, Council, Hierarchical) operational, with 7/7 Docker integration tests passing and live end-to-end project execution demonstrated through the admin panel.

---

## 2. Introduction

Modern LLM applications increasingly rely on *agentic* patterns: instead of a single model answering a prompt, multiple specialized model instances collaborate, critique, and refine each other's output. However, most existing tools treat agents as flat collections of peers. Real organizations succeed because of **hierarchy** — clear roles, scoped communication, escalation paths, and accountability.

In this lab, we built Lucy, a platform that applies organizational structure to LLM agents:

- Agents are registered against real **vLLM endpoints** running on lab GPU machines (e.g., `http://192.168.73.41:9002`).
- A **CEO agent** acts as the entry point: it triages client requirements, accepts or rejects technical plans, and holds global override authority.
- Temporary **Level 0.5 planning agents** draft a High-Level Architecture (HLA) and estimate workforce needs (e.g., "2 Managers, 5 Employees").
- A **CTO agent** translates the approved architecture into assignable technical modules.
- **Manager agents** decompose modules into granular tasks with step-by-step checklists.
- **Employee (Worker) agents** execute tasks using tools, escalating blockers upward.

The deliverables of this lab are: (i) a working full-stack system, (ii) a documented hierarchical workflow engine, and (iii) empirical test results validating the platform.

---

## 3. Objectives

1. **Design** a hierarchical role-based multi-agent architecture (CEO → CTO → Manager → Employee) with dynamic, scalable role counts.
2. **Implement** a FastAPI backend exposing agent registration, project lifecycle, task delegation, and streaming APIs.
3. **Model** the macroscopic project pipeline (Intake → Planning → Review → Delegation → Execution) as a state graph.
4. **Enforce** controlled communication topology between hierarchy levels, with all messages persisted.
5. **Provide** four execution strategies: Sequential, Parallel, Council (blind peer review + chairman synthesis), and Hierarchical.
6. **Build** a React admin panel for agent management, live monitoring, task chat, and log inspection.
7. **Containerize** the entire stack with Docker Compose (PostgreSQL, Redis, backend, frontend) for reproducible deployment.
8. **Validate** the system through integration tests and live demonstration runs.

---

## 4. Background Study

### 4.1 Multi-Agent Systems (MAS)

A multi-agent system consists of autonomous entities that perceive their environment and act toward goals. Key MAS concepts applied here:

- **Role specialization** — each agent has a narrow responsibility, improving output quality per token spent.
- **Communication protocols** — structured message types (`task_assignment`, `escalation`, `status_report`, `completion`) rather than free-form chat.
- **Blackboard architecture** — PostgreSQL acts as the shared blackboard where all agents read/write state.

### 4.2 LLM Orchestration Frameworks

We surveyed LangChain, AutoGen, CrewAI, and LangGraph:

| Framework | Strength | Why not sole choice |
|---|---|---|
| AutoGen | Group-chat conversations between LLMs | No native persistence/hierarchy |
| LangGraph | Explicit state machines for workflows | Low-level for conversation management |
| CrewAI | Role-based crews | Limited control over escalation logic |

**Decision:** combine them — **LangGraph** for the macro workflow state machine, **pyautogen** wrapped behind our own `autogen_comm.py` service for group-chat execution, with custom persistence layered on top.

### 4.3 vLLM Serving

vLLM serves open-weight models with high throughput (PagedAttention, continuous batching). Each lab machine exposes one or more models as OpenAI-compatible HTTP endpoints. Lucy treats these endpoints as **persistent infrastructure**: models stay loaded in GPU memory; Lucy never shuts them down, only marks idle agents `INACTIVE` to avoid cold-start latency.

### 4.4 The Council Pattern

Inspired by academic peer review, the Council strategy has three stages: (1) independent answers from all models, (2) anonymous blind peer-ranking, (3) chairman synthesis into a final superior answer. This mitigates single-model hallucination.

---

## 5. System Architecture

### 5.1 High-Level View

```
┌────────────────────────────────────────────────────────────┐
│                     React Admin Panel (:3000)              │
│   Dashboard · AgentManager · ProjectManager · TaskChat     │
│         SSE/WebSocket hooks for live updates               │
└──────────────────────────┬─────────────────────────────────┘
                           │ REST / SSE / WS
┌──────────────────────────▼─────────────────────────────────┐
│                   FastAPI Backend (:8000)                  │
│  ┌──────────┐ ┌───────────────┐ ┌───────────────────────┐  │
│  │ Routers  │ │ WorkflowEngine│ │    Orchestrator       │  │
│  │(agents,  │ │  (LangGraph)  │ │ (seq/par/dyn/council/ │  │
│  │projects, │ │               │ │      hierarchical)    │  │
│  │tasks…)   │ │               │ │                       │  │
│  └──────────┘ └───────────────┘ └───────────────────────┘  │
│  Services: RoleAllocator · MemoryManager · AgentMonitor    │
│            PlaywrightService · CrashRecovery · Streaming   │
└───────┬───────────────────────────────────┬────────────────┘
        │                                   │
┌───────▼─────────┐               ┌─────────▼─────────────────┐
│ PostgreSQL 16   │               │  vLLM Endpoints (lab GPUs)│
│ (agents, tasks, │               │  CEO · CTO · Managers ·   │
│  messages,      │               │  Employees — persistent   │
│  audit logs)    │               │  OpenAI-compatible APIs   │
└─────────────────┘               └───────────────────────────┘
┌─────────────────┐
│ Redis 7         │  short-term memory, project context
└─────────────────┘
```

### 5.2 Hierarchical Agent Model

Each agent record stores: `role`, `parent_id` (self-referencing FK forming the org tree), `operational_status` (ACTIVE/INACTIVE/PAUSED/STOPPED/FAILED), `infrastructure_status` (ONLINE/OFFLINE), `state` (10-state machine: IDLE → ASSIGNED → PLANNING → DELEGATING → EXECUTING → WAITING → REPORTING → COMPLETED/FAILED/STOPPED), plus heartbeat, crash count, average response time, and warm/cold flag.

### 5.3 Project Lifecycle State Machine

Implemented in `workflow_engine.py` as a LangGraph `StateGraph` with conditional routing:

```
INTAKE → PLANNING → CEO_REVIEW ──approve──▶ CTO_STRATEGY → MANAGER_DELEGATION → EXECUTION_MONITORING
                        │                                        │
                        ├─reject──▶ PLANNING (re-plan loop)      └─insufficient agents──▶ ADMIN_ALERT
```

Key nodes (all async): `intake_node`, `planning_node`, `ceo_review_node`, `cto_strategy_node`, `manager_delegation_node`, `execution_monitoring_node`, `admin_alert_node`.

### 5.4 Controlled Communication Topology

| Level | May communicate with |
|---|---|
| CEO | All |
| CTO | CEO + Managers |
| Manager | CTO + Employees |
| Employee | Manager only |

Every message (`sender_id`, `receiver_id`, `task_id`, `message_type`, JSONB payload, priority, timestamp) is persisted, giving complete replayable audit trails.

### 5.5 Database Schema (Principal Tables)

- `agents` — registry + hierarchy + health metrics
- `projects` — lifecycle status (INTAKE … COMPLETED/FAILED/ON_HOLD)
- `planning_sessions` — Level 0.5 sessions (ACTIVE/COMPLETED/REJECTED/DEACTIVATED)
- `modules` — CTO-level work packages
- `tasks` — tree-structured (parent_task_id), strategy, iteration limits, stop_reason
- `task_steps` — granular checklist items
- `messages` — inter-agent communication log
- `role_assignments` — allocator decisions
- `audit_logs` — every administrative action

---

## 6. Implementation

### 6.1 Technology Stack

| Layer | Technology |
|---|---|
| Backend API | Python 3.12, FastAPI (async), Pydantic schemas |
| ORM / DB | SQLAlchemy 2.0 (async), PostgreSQL 16 |
| Cache/Memory | Redis 7 |
| Workflow | LangGraph StateGraph |
| Group chat | pyautogen (wrapped by `autogen_comm.py`) |
| LLM serving | vLLM (OpenAI-compatible endpoints) |
| Browser QA | Playwright (headless Chromium inside backend container) |
| Frontend | React (Vite), SSE + WebSocket hooks, Nginx |
| Deployment | Docker Compose (db, redis, backend, frontend) |

### 6.2 Backend Structure

```
backend/app/
├── main.py                 # FastAPI app, lifespan, router mounting
├── config.py               # env-driven settings (quality threshold, rework cycles…)
├── database.py             # async engine + session factory
├── models.py               # 634 lines of ORM models & enums
├── schemas.py              # Pydantic request/response contracts
├── agents/
│   ├── ceo_agent.py        # requirement triage, plan accept/reject
│   ├── planning_agents.py  # Level 0.5 HLA + workforce estimation
│   ├── cto_agent.py        # HLA → technical modules
│   ├── manager_agent.py    # modules → task checklists, escalation handling
│   ├── worker_agent.py     # atomic task execution
│   └── …specialized: architect, ux_designer, quality_critic,
│       test_engineer, validator (quality-gated development)
├── services/
│   ├── workflow_engine.py  # LangGraph project pipeline
│   ├── orchestrator.py     # 4 execution strategies (~900 lines)
│   ├── autogen_comm.py     # topology-constrained group chats
│   ├── role_allocator.py   # workload-aware + LLM-matched assignment
│   ├── memory.py           # Redis-backed context store
│   ├── model_monitor.py    # heartbeats, token policy, perf tracking
│   ├── crash_recovery.py   # checkpoint restore on failure
│   ├── streaming_service.py# SSE event fan-out
│   └── playwright_service.py # automated browser test scenarios
└── routers/
    ├── agents.py  projects.py  tasks.py  roles.py
    ├── quality.py  streaming.py  ws.py
```

### 6.3 Execution Strategies (orchestrator.py)

1. **Sequential** — agents run one after another, each seeing prior output.
2. **Parallel** — `asyncio.gather()` fans the task out to all agents concurrently.
3. **Dynamic** — routing by role order with back-and-forth AutoGen conversations.
4. **Council** — Stage 1 independent answers → Stage 2 anonymized peer ranking (rankings parsed from free text with `parse_ranking_from_text`, aggregated via Borda-style scoring) → Stage 3 chairman synthesis.
5. **Hierarchical** — full CEO-led pipeline described in §5.3.

### 6.4 Quality-Gated Development Loop

Specialized agents form a review gauntlet: Architect validates design, UX Designer reviews interfaces, Quality Critic scores output (threshold configurable, default **7.0**), Test Engineer runs Playwright scenarios (accessibility, performance, visual regression), Validator gives final sign-off. Failed gates trigger rework cycles capped at **MAX_REWORK_CYCLES = 3** before escalation.

### 6.5 Frontend

Components: `Dashboard`, `AgentManager` (register vLLM endpoints, toggle orchestrator brain), `AgentMonitor` (heartbeat/status grid), `ProjectManager`, `TaskCreator`, `TaskChat` (live agent conversation view), `LogViewer`, `Progress`, `OutputPanel`. Hooks: `useApi`, `useSSE`, `useWebSocket` provide resilient live-update plumbing.

### 6.6 Reliability Mechanisms

- **Breaker conditions** — automatic stop on max iterations, timeout, circular delegation, error threshold, or explicit CEO stop signal; reason stored on the task row.
- **Crash recovery** — reload last checkpoint, restore memory, resume; escalate if `crash_count` exceeds threshold.
- **No-auto-shutdown policy** — unused agents are marked INACTIVE, never deleted, guaranteeing warm endpoints.

### 6.7 Deployment

Single-command reproducible environment:

```bash
docker compose up --build      # db + redis + backend + frontend
docker compose down -v         # teardown incl. volume
```

Healthchecks gate startup order (`pg_isready`, `redis-cli ping`). Playwright artifacts (screenshots/videos/traces) are mounted as named volumes for persistence.

---

## 7. Testing and Results

### 7.1 Docker Integration Tests

| Test | Result |
|---|---|
| ux_designer agent module | ✅ PASS |
| architect agent module | ✅ PASS |
| quality_critic agent module | ✅ PASS |
| validator agent module | ✅ PASS |
| playwright service | ✅ PASS |
| database models | ✅ PASS |
| schemas | ✅ PASS |
| **Total** | **7/7 (100%)** |

### 7.2 Functional Verification (Live Run)

Final system status at conclusion of the lab:

```
✅ Backend Health:        OPERATIONAL
✅ Registered Agents:     7
✅ Task Strategies:       4/4 working (Sequential, Parallel, Council, Hierarchical)
✅ Role Assignment:       OPERATIONAL
✅ CEO Workflow:          OPERATIONAL
✅ Streaming Service:     DEPLOYED
✅ CEO Monitoring:        DEPLOYED
✅ Database:              PostgreSQL connected
✅ Frontend:              Accessible (admin panel)
```

The end-to-end flow was exercised via `POST /api/projects/{id}/execute-workflow` with `auto_approve: true`: the CEO analyzed requirements, a planning session produced an architecture + workforce plan, roles were auto-assigned, and execution streamed live to the dashboard.

### 7.3 Observations

- **Council vs single model:** anonymous peer review surfaced weaknesses in individual answers before synthesis; final chairman output was consistently more complete.
- **Hierarchy enforcement:** workers attempting direct contact with the CTO were blocked by the topology layer, and violations appeared in the message log — confirming auditability.
- **Warm-agent policy:** repeated task assignments showed no cold-start penalty since vLLM models remained resident in GPU memory.

*(Insert screenshots here: Dashboard, Agent Monitor, TaskChat during a run, Docker test summary.)*

---

## 8. Challenges Faced and Solutions

| Challenge | Solution Implemented |
|---|---|
| LLMs returning malformed JSON despite prompts | `_extract_json()` sanitizer + Pydantic validation + deterministic fallback plans (`_fallback_planning_output`) so the pipeline never dead-locks |
| Free-for-all agent chatter producing noise | Hard-coded communication topology in `autogen_comm.py`; every message persisted for auditing |
| Anonymous rankings arriving as prose, not lists | Robust `parse_ranking_from_text()` tolerant parser + aggregate Borda scoring |
| Cold-start latency when models unload | Persistent-vLLM policy: never stop/delete agents; mark INACTIVE only |
| Agent crashes mid-task losing context | Checkpointing + `crash_recovery.py` restore-and-resume with crash-count escalation |
| Uneven agent utilization | `RoleAllocator` combining workload queries with LLM-based capability matching, plus rebalancing routine |
| Reproducing the stack across lab machines | Full Docker Compose with healthcheck-gated dependencies and `.env` configuration |

---

## 9. Limitations and Future Work

**Limitations**
- Message bus is currently in-process (FastAPI background tasks); very large fleets will need RabbitMQ/Kafka.
- Long-term memory is JSONB-based; semantic retrieval (vector search) is not yet wired into agent prompting.
- Council stage cost scales linearly with number of participating models.

**Future Work**
1. Vector database integration (pgvector/Qdrant) for long-term experiential memory.
2. Redis Streams or RabbitMQ for durable inter-service messaging.
3. Human-in-the-loop approval gates at CEO review via the dashboard.
4. Automatic horizontal scaling of worker pools based on queue depth.
5. Quantitative benchmarking suite comparing strategies on fixed task suites (latency, token spend, answer quality).

---

## 10. Conclusion

This lab successfully designed and delivered Lucy, a production-shaped hierarchical multi-agent orchestration platform. The principal learning outcomes were: (i) translating organizational theory (roles, escalation, reporting lines) into enforceable software constraints; (ii) composing LangGraph state machines with AutoGen group chats under a single persistence layer; (iii) operating vLLM endpoints as persistent agent infrastructure; and (iv) containerizing a five-service stack with health-gated orchestration. All stated objectives were met, verified by a 100% pass rate on integration tests and a successful live end-to-end hierarchical project execution.

---

## 11. References

1. vLLM Project — https://github.com/vllm-project/vllm
2. LangGraph Documentation — https://langchain-ai.github.io/langgraph/
3. AutoGen (Microsoft) — https://microsoft.github.io/autogen/
4. FastAPI Documentation — https://fastapi.tiangolo.com/
5. React Documentation — https://react.dev/
6. Playwright Documentation — https://playwright.dev/
7. Wooldridge, M. *An Introduction to MultiAgent Systems*, Wiley.

---

*End of Report*
