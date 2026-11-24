"""
Validator Agent for Quality-Gated Development Platform.

Provides final quality validation and scoring:
- Rates output quality on 1-10 scale
- Checks requirements completeness
- Validates code correctness
- Triggers rework if quality < threshold
"""

import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List
from pydantic import BaseModel, Field

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.models import Agent, Task

logger = logging.getLogger(__name__)


# --- Structured Output Schema ---

class QualityDimension(BaseModel):
    """Score for a specific quality dimension."""
    dimension: str = Field(description="Quality dimension name")
    score: float = Field(ge=0, le=10, description="Score 0-10")
    weight: float = Field(description="Importance weight (0-1)")
    rationale: str = Field(description="Why this score was given")


class ValidationReport(BaseModel):
    """Complete validation report with scores and feedback."""
    # Overall assessment
    overall_score: float = Field(ge=0, le=10, description="Weighted overall score")
    approval_status: bool = Field(description="True if output meets quality threshold")
    
    # Dimension scores
    quality_score: float = Field(ge=0, le=10, description="Craftsmanship score")
    completeness_score: float = Field(ge=0, le=10, description="Requirements coverage")
    code_correctness_score: float = Field(ge=0, le=10, description="Technical accuracy")
    test_coverage_score: float | None = Field(default=None, ge=0, le=10, description="Test coverage")
    accessibility_score: float | None = Field(default=None, ge=0, le=10, description="A11y score")
    performance_score: float | None = Field(default=None, ge=0, le=10, description="Performance score")
    
    # Rework decision
    rework_required: bool = Field(description="True if rework needed")
    rework_reasons: List[str] = Field(default=[], description="Why rework is needed")
    rework_priority: str = Field(default="normal", description="critical, high, normal, low")
    
    # Thresholds
    quality_threshold: float = Field(default=7.0, description="Minimum acceptable score")
    critical_requirements_met: bool = Field(description="All critical requirements met")
    
    # Detailed feedback
    detailed_feedback: str = Field(description="Comprehensive feedback")
    strengths: List[str] = Field(default=[], description="What was done well")
    areas_for_improvement: List[str] = Field(default=[], description="What needs improvement")
    
    # Specific issues
    critical_issues: List[str] = Field(default=[], description="Blocker issues")
    major_issues: List[str] = Field(default=[], description="Significant issues")
    minor_issues: List[str] = Field(default=[], description="Nitpicks/observations")
    
    # Metadata
    evaluated_artifacts: List[str] = Field(default=[], description="What was evaluated")
    evaluation_timestamp: str = Field(default="", description="When evaluation occurred")


# --- Validator Services ---

class ValidatorAgentManager:
    """Manages quality validation using LangChain structured outputs."""

    def __init__(self, db_agent: Agent):
        self.agent = db_agent
        # Calculate max_tokens for validation
        context_window = db_agent.context_window_tokens or 8192
        validator_max_tokens = min(
            int(context_window * 0.4),
            max(db_agent.max_tokens or 2048, 3072),
            4096
        )
        
        self.llm = ChatOpenAI(
            model=db_agent.model_name or "default-model",
            api_key="EMPTY",
            base_url=f"{db_agent.endpoint}/v1",
            temperature=db_agent.temperature or 0.2,  # Low temp for consistent scoring
            max_tokens=validator_max_tokens,
            top_p=db_agent.top_p or 0.9,
        )
        
        # Default quality thresholds
        self.quality_threshold = 7.0
        self.critical_threshold = 5.0  # Below this = critical rework

    async def validate_output(self, task: Task, output: Dict[str, Any],
                               test_results: Dict[str, Any] | None = None) -> ValidationReport:
        """Validate task output against requirements and quality standards."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        test_results_str = json.dumps(test_results) if test_results else "No test results available"
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Quality Assurance Lead with final approval authority.
Your role is to objectively evaluate output quality and decide if rework is needed.

EVALUATION CRITERIA:

1. QUALITY SCORE (Craftsmanship)
   - Attention to detail
   - Professional presentation
   - Code style and consistency
   - Documentation quality
   - Error handling
   
2. COMPLETENESS SCORE (Requirements Coverage)
   - All checklist items addressed
   - Acceptance criteria met
   - Edge cases handled
   - No missing components
   
3. CODE CORRECTNESS SCORE (Technical Accuracy)
   - Functionally correct
   - Follows best practices
   - No obvious bugs
   - Proper architecture
   - Security considerations
   
4. TEST COVERAGE SCORE (if tests provided)
   - Critical paths tested
   - Edge cases covered
   - Test quality
   - Pass rate
   
5. ACCESSIBILITY SCORE (if UI/UX)
   - WCAG 2.1 AA compliance
   - Keyboard navigation
   - Screen reader support
   - Color contrast
   
6. PERFORMANCE SCORE (if applicable)
   - Response times
   - Resource efficiency
   - Scalability considerations

SCORING GUIDELINES:
- 9-10: Exceptional, exceeds expectations
- 7-8: Good, meets all requirements
- 5-6: Adequate, minor issues
- 3-4: Poor, significant issues
- 1-2: Unacceptable, critical failures

REWORK DECISION:
- Overall score < 7.0 → Rework required
- Any critical issue → Rework required
- Completeness < 6.0 → Rework required
- Code correctness < 5.0 → Rework required"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

Output to Evaluate:
{output}

Test Results:
{test_results}

Evaluate this output against the requirements. Provide scores for each dimension,
identify issues, and decide if rework is needed. Be objective and specific.""")
        ])

        structured_llm = self.llm.with_structured_output(ValidationReport)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str,
            "output": json.dumps(output, indent=2),
            "test_results": test_results_str
        })
        
        # Ensure evaluation timestamp is set
        result.evaluation_timestamp = datetime.now(timezone.utc).isoformat()
        result.evaluated_artifacts = list(output.keys()) if isinstance(output, dict) else ["output"]
        
        logger.info(f"Validation completed for task {task.id}: Score={result.overall_score}, Rework={result.rework_required}")
        return result

    async def validate_design(self, ux_design: Dict[str, Any], 
                               architecture: Dict[str, Any],
                               requirements: str) -> ValidationReport:
        """Validate design artifacts before implementation."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are evaluating design quality before implementation.

DESIGN EVALUATION CRITERIA:

UX DESIGN:
- User-centered approach
- Accessibility compliance (WCAG 2.1 AA)
- Consistency with platform conventions
- Responsive design considerations
- Clear visual hierarchy
- Intuitive user flows

ARCHITECTURE:
- Appropriate patterns selected
- Separation of concerns
- Scalability considerations
- Security best practices
- Clear component boundaries
- Well-defined interfaces
- Extension points

REQUIREMENTS COVERAGE:
- All requirements addressed
- No scope creep
- Clear mapping from requirements to design"""),
            ("human", """Requirements:
{requirements}

UX Design:
{ux_design}

Architecture:
{architecture}

Evaluate these designs. Are they ready for implementation?
Score quality, completeness, and correctness. Identify gaps.""")
        ])

        structured_llm = self.llm.with_structured_output(ValidationReport)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "requirements": requirements,
            "ux_design": json.dumps(ux_design, indent=2),
            "architecture": json.dumps(architecture, indent=2)
        })
        
        result.evaluation_timestamp = datetime.now(timezone.utc).isoformat()
        result.evaluated_artifacts = ["ux_design", "architecture"]
        
        logger.info(f"Design validation completed: Score={result.overall_score}")
        return result

    async def validate_code(self, code: str, task: Task,
                             architecture: Dict[str, Any]) -> ValidationReport:
        """Validate implementation code."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are performing code review and validation.

CODE REVIEW CRITERIA:

1. FUNCTIONAL CORRECTNESS
   - Implements required functionality
   - No syntax errors
   - Logic is sound
   - Edge cases handled
   
2. CODE QUALITY
   - Clean, readable code
   - Consistent style
   - Appropriate naming
   - DRY (no duplication)
   - Single responsibility
   
3. ARCHITECTURE ALIGNMENT
   - Follows designed architecture
   - Proper layering
   - Dependency injection
   - Separation of concerns
   
4. ERROR HANDLING
   - Try/catch where needed
   - Meaningful error messages
   - Graceful degradation
   - Logging
   
5. SECURITY
   - Input validation
   - No injection vulnerabilities
   - Secure credential handling
   - Proper authentication/authorization
   
6. TESTING
   - Unit tests present
   - Test coverage adequate
   - Edge cases tested"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Checklist:
{checklist}

Architecture Reference:
{architecture}

Code to Review:
```
{code}
```

Review this code thoroughly. Score quality, correctness, and completeness.
Identify all issues and decide if rework is needed.""")
        ])

        structured_llm = self.llm.with_structured_output(ValidationReport)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str,
            "architecture": json.dumps(architecture, indent=2),
            "code": code
        })
        
        result.evaluation_timestamp = datetime.now(timezone.utc).isoformat()
        result.evaluated_artifacts = ["code", "architecture"]
        
        logger.info(f"Code validation completed for task {task.id}: Score={result.overall_score}")
        return result

    async def calculate_weighted_score(self, dimensions: List[QualityDimension]) -> float:
        """Calculate weighted overall score from dimensions."""
        total_weight = sum(d.weight for d in dimensions)
        if total_weight == 0:
            return 0.0
        
        weighted_sum = sum(d.score * d.weight for d in dimensions)
        return round(weighted_sum / total_weight, 2)

    def should_approve(self, report: ValidationReport) -> bool:
        """Determine if output should be approved."""
        # Auto-reject if critical issues
        if report.critical_issues:
            return False
        
        # Auto-reject if below threshold
        if report.overall_score < report.quality_threshold:
            return False
        
        # Auto-reject if critical requirements not met
        if not report.critical_requirements_met:
            return False
        
        return True

    async def generate_rework_ticket(self, report: ValidationReport, 
                                      task: Task) -> Dict[str, Any]:
        """Generate structured rework ticket."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Generate a clear, actionable rework ticket."),
            ("human", """Validation Report:
{report}

Task: {task_title}

Generate a rework ticket with:
1. Summary of issues
2. Specific action items
3. Priority level
4. Estimated effort
5. Acceptance criteria for rework""")
        ])

        llm = self.llm
        chain = prompt | llm
        
        result = await chain.ainvoke({
            "report": report.model_dump_json(indent=2),
            "task_title": task.title
        })
        
        return {
            "task_id": task.id,
            "task_title": task.title,
            "rework_summary": result.content,
            "priority": report.rework_priority,
            "issues": report.critical_issues + report.major_issues,
            "validation_score": report.overall_score
        }

    async def compare_with_baseline(self, output: Dict[str, Any],
                                     baseline: Dict[str, Any]) -> Dict[str, Any]:
        """Compare output with baseline/previous version."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Compare current output with baseline and identify improvements/regressions."),
            ("human", """Current Output:
{current}

Baseline:
{baseline}

Compare and identify:
1. Improvements made
2. Regressions introduced
3. New issues
4. Resolved issues""")
        ])

        llm = self.llm
        chain = prompt | llm
        
        result = await chain.ainvoke({
            "current": json.dumps(output, indent=2),
            "baseline": json.dumps(baseline, indent=2)
        })
        
        return {
            "comparison": result.content,
            "improvements": [],
            "regressions": [],
            "score_delta": 0  # Would need numeric scores to calculate
        }
