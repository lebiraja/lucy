# Quality-Gated Multi-Agent Development Platform

## Overview

Enhanced the Lucy multi-agent orchestration platform with a **quality-gated development system** featuring specialized agent roles, Playwright browser testing, and automated quality validation with rework cycles.

---

## New Agent Roles

### 1. UX Designer Agent (`ux_designer_agent.py`)
**Purpose**: Design intuitive user experiences for CLI and web applications.

**Capabilities**:
- CLI command structure design
- Visual output templates (ASCII mockups)
- Color scheme specification
- User flow diagrams
- Accessibility compliance (WCAG 2.1 AA)
- Responsive design breakpoints

**Output Schema**: `UXDesignOutput`
```python
- cli_commands: List[CLICommand]
- output_templates: List[OutputTemplate]
- color_scheme: ColorScheme
- user_flows: List[List[UserFlowStep]]
- accessibility_score: int (1-10)
- wireframes: Dict[str, str]  # ASCII wireframes
```

**Methods**:
- `design_cli_experience(task)` - Design CLI UX
- `design_web_experience(task)` - Design web UI
- `critique_own_design(design)` - Self-review for iteration

---

### 2. Architect Agent (`architect_agent.py`)
**Purpose**: Design scalable, maintainable technical architectures.

**Capabilities**:
- File/folder structure design
- Dependency management
- Data modeling
- API specification
- Component architecture
- Security planning
- Scalability strategy

**Output Schema**: `ArchitectureOutput`
```python
- architecture_pattern: str
- architecture_diagram: str  # ASCII diagram
- file_structure: List[FileStructure]
- dependencies: List[Dependency]
- data_models: List[DataModel]
- api_specification: List[APISpecification]
- components: List[ComponentDefinition]
- scalability_notes: str
- security_considerations: List[str]
```

**Methods**:
- `design_architecture(task, ux_design)` - General architecture
- `design_cli_architecture(task)` - CLI-specific
- `design_ecommerce_architecture(task)` - E-commerce specific
- `review_architecture(architecture)` - Self-review

---

### 3. Quality Critic Agent (`quality_critic_agent.py`)
**Purpose**: Devil's advocate - find flaws before they become bugs.

**Capabilities**:
- Risk assessment
- Edge case identification
- Security vulnerability analysis (OWASP Top 10)
- Performance bottleneck detection
- Requirements gap analysis

**Output Schema**: `CritiqueOutput`
```python
- approval_status: bool
- overall_confidence: int (1-10)
- risks: List[RiskAssessment]
- edge_cases: List[EdgeCase]
- security_concerns: List[SecurityConcern]
- performance_bottlenecks: List[PerformanceBottleneck]
- requirements_gaps: List[RequirementsGap]
- improvement_suggestions: List[str]
```

**Methods**:
- `critique_design(ux_design, architecture, requirements)` - Design review
- `critique_implementation(code, task, architecture)` - Code review
- `security_review(design_or_code)` - Focused security audit
- `generate_test_scenarios(critique)` - Convert issues to tests

---

### 4. Test Engineer Agent (`test_engineer_agent.py`)
**Purpose**: Execute browser-based tests using Playwright.

**Capabilities**:
- Test scenario generation
- Playwright test code generation
- E2E test execution
- Visual regression testing
- Accessibility testing (axe-core)
- Performance testing (Core Web Vitals)
- Screenshot/video capture

**Output Schema**: `TestReport`
```python
- test_name: str
- test_type: str  # e2e, visual, accessibility, performance
- total_tests: int
- tests_passed: int
- tests_failed: int
- passed: bool
- execution_time_ms: int
- screenshots: List[str]
- video_path: str | None
- accessibility_score: float | None
- performance_metrics: dict | None
```

**Methods**:
- `generate_test_scenarios(task, ux_design, architecture)` - Create tests
- `generate_playwright_test_code(scenario)` - Generate test code
- `execute_tests(scenarios, base_url)` - Run Playwright tests
- `generate_test_report_summary(report)` - Human-readable summary

---

### 5. Validator Agent (`validator_agent.py`)
**Purpose**: Final quality gate - rate output and trigger rework if needed.

**Capabilities**:
- Quality scoring (1-10 scale)
- Requirements completeness check
- Code correctness validation
- Rework decision making
- Rework ticket generation

**Output Schema**: `ValidationReport`
```python
- overall_score: float (1-10)
- approval_status: bool
- quality_score: float
- completeness_score: float
- code_correctness_score: float
- rework_required: bool
- rework_reasons: List[str]
- critical_issues: List[str]
- major_issues: List[str]
- minor_issues: List[str]
- strengths: List[str]
- areas_for_improvement: List[str]
```

**Methods**:
- `validate_output(task, output, test_results)` - General validation
- `validate_design(ux_design, architecture, requirements)` - Design validation
- `validate_code(code, task, architecture)` - Code validation
- `should_approve(report)` - Approval decision
- `generate_rework_ticket(report, task)` - Create rework ticket

---

## Database Models

### QualityRating (`models.py`)
Tracks quality ratings and rework cycles for tasks.

```python
class QualityRating(Base):
    id: int
    task_id: int
    agent_id: int
    
    # Scores (1-10)
    quality_score: float
    completeness_score: float
    code_correctness_score: float
    overall_score: float
    
    # Rework tracking
    rework_required: bool
    rework_reason: str
    rework_count: int
    max_rework_cycles: int = 3
    
    # Approval
    approved: bool
    detailed_feedback: str
```

### PlaywrightTestResult (`models.py`)
Stores browser test execution results.

```python
class PlaywrightTestResult(Base):
    id: int
    task_id: int
    
    # Test metadata
    test_name: str
    test_type: str  # e2e, visual, accessibility, performance
    
    # Results
    passed: bool
    total_tests: int
    tests_passed: int
    tests_failed: int
    
    # Artifacts
    screenshots: JSON
    video_path: str
    trace_path: str
    
    # Metrics
    execution_time_ms: int
    accessibility_score: float
    performance_metrics: JSON
```

---

## Playwright Service

### `playwright_service.py`

Provides browser automation for testing:

**Features**:
- Headless browser automation
- Visual regression testing (pixel comparison)
- Accessibility testing (axe-core integration)
- Performance metrics (Core Web Vitals: LCP, CLS, FID)
- Screenshot and video capture
- Trace recording for debugging

**Key Methods**:
```python
async def start()  # Launch browser
async def create_context(viewport, record_video, record_trace)
async def navigate(url)
async def take_screenshot(name, full_page)
async def run_accessibility_test() -> Dict  # axe-core audit
async def run_performance_test() -> Dict  # Core Web Vitals
async def run_visual_regression_test(baseline_path) -> Dict
async def execute_test_scenario(scenario) -> TestResult
```

**Installation**:
```bash
pip install playwright
playwright install  # Install browsers
```

---

## Quality Scoring Algorithm

### Weighted Scoring

```python
def calculate_overall_score(quality, completeness, correctness, test_pass_rate):
    weights = {
        "quality": 0.30,      # Craftsmanship
        "completeness": 0.30, # Requirements coverage
        "correctness": 0.25,  # Technical accuracy
        "test_pass_rate": 0.15 # Playwright pass %
    }
    
    overall = (
        quality * 0.30 +
        completeness * 0.30 +
        correctness * 0.25 +
        test_pass_rate * 0.15
    )
    
    return round(overall, 2)
```

### Quality Thresholds

| Score Range | Rating | Action |
|-------------|--------|--------|
| 9-10 | Exceptional | Approve, celebrate |
| 7-8 | Good | Approve, minor improvements optional |
| 5-6 | Adequate | Rework recommended |
| 3-4 | Poor | Rework required |
| 1-2 | Unacceptable | Critical rework, escalate |

**Default threshold for approval**: 7.0/10

---

## Quality-Gated Workflow

### Workflow States

```
┌─────────────┐
│   Design    │
│  (UX + Arch)│
└──────┬──────┘
       │
       ▼
┌─────────────┐
│   Critique  │
│ (Devil's    │
│  Advocate)  │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Implement  │
│   (Code)    │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│   Validate  │◄───────┐
│ (Validator) │  No    │
└──────┬──────┘        │
       │               │
       │ Score >= 7?   │
       │               │
      Yes              │
       │               │
       ▼               │
┌─────────────┐        │
│ Playwright  │        │
│   Tests     │        │
└──────┬──────┘        │
       │               │
       │ All Pass?     │
       │               │
      Yes              │
       │               │
       ▼               │
┌─────────────┐        │
│   Approve   │        │
│  (Complete) │        │
└─────────────┘        │
                       │
                       │ Rework Required
                       │
                       ▼
              ┌─────────────────┐
              │  Rework Cycle   │
              │  (Back to step) │
              │  Max 3 cycles   │
              └─────────────────┘
```

### Rework Logic

```python
def should_trigger_rework(validation_report):
    # Auto-rework if critical issues
    if validation_report.critical_issues:
        return True, "Critical issues found"
    
    # Auto-rework if below threshold
    if validation_report.overall_score < 7.0:
        return True, f"Score {validation_report.overall_score} < 7.0"
    
    # Auto-rework if completeness low
    if validation_report.completeness_score < 6.0:
        return True, "Requirements not fully covered"
    
    # Auto-rework if code correctness poor
    if validation_report.code_correctness_score < 5.0:
        return True, "Code has significant issues"
    
    return False, "Approved"
```

---

## API Endpoints

### Quality Management (`/api/quality`)

```
GET  /api/quality/dashboard
  → Quality dashboard with metrics across all tasks
  
GET  /api/quality/tasks/{task_id}/metrics
  → Quality metrics for specific task
  
GET  /api/quality/tasks/{task_id}/ratings
  → All quality ratings for task
  
GET  /api/quality/tasks/{task_id}/playwright-results
  → Playwright test results for task
  
POST /api/quality/tasks/{task_id}/request-rework
  → Manually request rework (admin override)
  
POST /api/quality/validate
  → Trigger validation for task output
  
GET  /api/quality/agents/{agent_id}/performance
  → Agent quality performance metrics
```

---

## Example Usage: E-commerce Profile Page

### 1. Create Task

```json
{
  "title": "Create E-commerce Profile Page",
  "prompt": "Build a user profile page for an e-commerce platform with: order history, saved items, address management, payment methods, account settings",
  "checklist_items": [
    "Responsive design (mobile, tablet, desktop)",
    "Accessible navigation (WCAG 2.1 AA)",
    "Order history with filtering",
    "Saved items with add-to-cart",
    "Address CRUD operations",
    "Payment method management",
    "Profile edit functionality"
  ],
  "quality_threshold": 7.5,
  "require_playwright": true
}
```

### 2. Agent Workflow Execution

```python
# Step 1: UX Design
ux_agent = UXDesignerAgentManager(ux_db_agent)
ux_design = await ux_agent.design_web_experience(task)

# Step 2: Architecture
architect = ArchitectAgentManager(arch_db_agent)
architecture = await architect.design_ecommerce_architecture(task)

# Step 3: Quality Critique
critic = QualityCriticAgentManager(critic_db_agent)
critique = await critic.critique_design(
    ux_design.model_dump(),
    architecture.model_dump(),
    task.prompt
)

# Step 4: Implementation (Worker Agent)
# ... implementation code ...

# Step 5: Validation
validator = ValidatorAgentManager(val_db_agent)
validation = await validator.validate_output(
    task,
    {"code": implementation, "design": ux_design.model_dump()},
    None
)

if validation.rework_required:
    # Trigger rework
    rework_ticket = await validator.generate_rework_ticket(validation, task)
    # ... assign rework ...
else:
    # Step 6: Playwright Tests
    test_engineer = TestEngineerAgentManager(test_db_agent)
    scenarios = await test_engineer.generate_test_scenarios(
        task, ux_design.model_dump(), architecture.model_dump()
    )
    test_report = await test_engineer.execute_tests(
        scenarios, base_url="http://localhost:3000/profile"
    )
    
    # Final approval
    if test_report.passed:
        task.status = TaskStatus.COMPLETED
```

### 3. View Results

```bash
# Quality dashboard
curl http://localhost:8000/api/quality/dashboard

# Task metrics
curl http://localhost:8000/api/quality/tasks/1/metrics

# Playwright results
curl http://localhost:8000/api/quality/tasks/1/playwright-results
```

---

## Frontend Components (To Implement)

### QualityDashboard.jsx
```jsx
function QualityDashboard() {
    const [metrics, setMetrics] = useState(null);
    
    useEffect(() => {
        apiGet('/quality/dashboard').then(setMetrics);
    }, []);
    
    return (
        <div>
            <ScoreChart average={metrics.average_quality_score} />
            <ApprovalRate rate={metrics.approval_rate} />
            <ReworkRate rate={metrics.rework_rate} />
            <ScoreDistribution 
                exceptional={metrics.scores_9_10}
                good={metrics.scores_7_8}
                adequate={metrics.scores_5_6}
                poor={metrics.scores_below_5}
            />
            <RecentRatings ratings={metrics.recent_ratings} />
        </div>
    );
}
```

### TestReportViewer.jsx
```jsx
function TestReportViewer({ taskId }) {
    const [report, setReport] = useState(null);
    
    useEffect(() => {
        apiGet(`/quality/tasks/${taskId}/playwright-results`)
            .then(setReport);
    }, [taskId]);
    
    return (
        <div>
            <TestSummary passed={report?.passed} />
            <ScreenshotGallery screenshots={report?.screenshots} />
            <VideoPlayback video={report?.video_path} />
            <AccessibilityScore score={report?.accessibility_score} />
            <PerformanceMetrics metrics={report?.performance_metrics} />
        </div>
    );
}
```

### ReworkHistory.jsx
```jsx
function ReworkHistory({ taskId }) {
    const [metrics, setMetrics] = useState(null);
    
    useEffect(() => {
        apiGet(`/quality/tasks/${taskId}/metrics`).then(setMetrics);
    }, [taskId]);
    
    return (
        <div>
            <ReworkTimeline history={metrics.rework_history} />
            <QualityImprovementChart history={metrics.rating_history} />
            <FeedbackList history={metrics.rating_history} />
        </div>
    );
}
```

---

## Files Created/Modified

### New Files
- `backend/app/agents/ux_designer_agent.py`
- `backend/app/agents/architect_agent.py`
- `backend/app/agents/quality_critic_agent.py`
- `backend/app/agents/test_engineer_agent.py`
- `backend/app/agents/validator_agent.py`
- `backend/app/services/playwright_service.py`
- `backend/app/routers/quality.py`

### Modified Files
- `backend/app/models.py` - Added QualityRating, PlaywrightTestResult
- `backend/app/schemas.py` - Added quality management schemas
- `backend/app/main.py` - Registered quality router
- `backend/requirements.txt` - Added playwright, pytest-playwright, Pillow, numpy

---

## Installation & Setup

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
playwright install  # Install browsers
```

### 2. Create Database Tables

```bash
docker compose up -d db
# Tables auto-created on startup (QualityRating, PlaywrightTestResult)
```

### 3. Register New Agent Roles

Use the admin panel or API to register agents with new roles:

```bash
# Register UX Designer
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "UX-Designer-1",
    "endpoint": "http://vllm-server:9000",
    "role": "ux_designer",
    "temperature": 0.7
  }'

# Register Architect
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Architect-1",
    "endpoint": "http://vllm-server:9000",
    "role": "architect",
    "temperature": 0.3
  }'

# Register Quality Critic
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Critic-1",
    "endpoint": "http://vllm-server:9000",
    "role": "quality_critic",
    "temperature": 0.5
  }'

# Register Test Engineer
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Test-Engineer-1",
    "endpoint": "http://vllm-server:9000",
    "role": "test_engineer",
    "temperature": 0.3
  }'

# Register Validator
curl -X POST http://localhost:8000/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Validator-1",
    "endpoint": "http://vllm-server:9000",
    "role": "validator",
    "temperature": 0.2
  }'
```

---

## Next Steps

1. **Workflow Engine Integration** - Update `workflow_engine.py` with quality-gated nodes
2. **Frontend Components** - Build QualityDashboard, TestReportViewer, ReworkHistory
3. **System Prompts** - Add quality-focused prompts to all existing agents
4. **Example Task** - Run e-commerce profile page end-to-end test
5. **Documentation** - Add API docs, usage examples

---

## Success Metrics

- **Quality Score**: Average output rating ≥ 7.5/10
- **Approval Rate**: ≥ 80% approved on first try
- **Rework Efficiency**: ≤ 2 cycles average
- **Test Coverage**: ≥ 90% Playwright pass rate
- **Accessibility**: ≥ 8/10 accessibility score
- **Performance**: LCP < 2.5s, CLS < 0.1
