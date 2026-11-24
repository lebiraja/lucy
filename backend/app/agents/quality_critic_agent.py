"""
Quality Critic Agent (Devil's Advocate) for Quality-Gated Development Platform.

Provides critical analysis and challenges designs/ implementations:
- Identifies edge cases and failure modes
- Security vulnerability analysis
- Performance bottleneck detection
- Requirements coverage validation
"""

import json
import logging
from typing import List, Dict, Any
from pydantic import BaseModel, Field

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.models import Agent, Task

logger = logging.getLogger(__name__)


# --- Structured Output Schema ---

class RiskAssessment(BaseModel):
    """Identified risk with severity and mitigation."""
    risk_id: str = Field(description="Unique identifier (e.g., RISK-001)")
    category: str = Field(description="security, performance, usability, maintainability")
    severity: str = Field(description="critical, high, medium, low")
    description: str = Field(description="What could go wrong")
    likelihood: str = Field(description="likely, possible, unlikely")
    impact: str = Field(description="Severity of impact if risk materializes")
    mitigation: str = Field(description="How to prevent or reduce risk")
    detection: str = Field(description="How to detect if risk materializes")


class EdgeCase(BaseModel):
    """Edge case that needs handling."""
    scenario: str = Field(description="Description of the edge case")
    trigger: str = Field(description="What causes this edge case")
    expected_behavior: str = Field(description="How system should respond")
    current_handling: str = Field(default="", description="How it's currently handled (if at all)")
    priority: str = Field(description="critical, high, medium, low")


class SecurityConcern(BaseModel):
    """Security vulnerability or concern."""
    concern_id: str = Field(description="Unique identifier (e.g., SEC-001)")
    vulnerability_type: str = Field(description="OWASP category or custom type")
    affected_component: str = Field(description="Which part of the system is affected")
    attack_vector: str = Field(description="How an attacker could exploit this")
    cvss_estimate: str = Field(default="", description="Estimated CVSS score")
    remediation: str = Field(description="How to fix this vulnerability")
    references: List[str] = Field(default=[], description="Links to relevant security resources")


class PerformanceBottleneck(BaseModel):
    """Potential performance issue."""
    bottleneck_id: str = Field(description="Unique identifier (e.g., PERF-001)")
    location: str = Field(description="Where in the system")
    symptom: str = Field(description="What performance issue manifests")
    root_cause: str = Field(description="Why this is a bottleneck")
    impact: str = Field(description="Effect on users/system")
    optimization: str = Field(description="How to improve performance")
    estimated_improvement: str = Field(default="", description="Expected improvement after fix")


class RequirementsGap(BaseModel):
    """Missing or incomplete requirement coverage."""
    gap_id: str = Field(description="Unique identifier (e.g., GAP-001)")
    requirement: str = Field(description="What requirement is not fully addressed")
    current_coverage: str = Field(description="How much is currently covered")
    missing_coverage: str = Field(description="What's still missing")
    severity: str = Field(description="critical, high, medium, low")
    recommendation: str = Field(description="How to address the gap")


class CritiqueOutput(BaseModel):
    """Complete critical analysis output."""
    # Overall assessment
    approval_status: bool = Field(description="True if design/code is sound")
    overall_confidence: int = Field(ge=1, le=10, description="Confidence in this critique 1-10")
    
    # Risk Analysis
    risks: List[RiskAssessment] = Field(default=[], description="Identified risks")
    
    # Edge Cases
    edge_cases: List[EdgeCase] = Field(default=[], description="Edge cases to handle")
    
    # Security
    security_concerns: List[SecurityConcern] = Field(default=[], description="Security issues")
    
    # Performance
    performance_bottlenecks: List[PerformanceBottleneck] = Field(default=[], description="Performance issues")
    
    # Requirements
    requirements_gaps: List[RequirementsGap] = Field(default=[], description="Missing requirements")
    
    # General
    improvement_suggestions: List[str] = Field(default=[], description="General improvements")
    
    # Summary
    executive_summary: str = Field(description="Brief summary for stakeholders")
    
    # Detailed analysis
    detailed_analysis: str = Field(description="Comprehensive analysis with reasoning")


# --- Quality Critic Services ---

class QualityCriticAgentManager:
    """Manages critical analysis using LangChain structured outputs."""

    def __init__(self, db_agent: Agent):
        self.agent = db_agent
        # Calculate safe max_tokens for critique (needs thorough analysis)
        context_window = db_agent.context_window_tokens or 8192
        critic_max_tokens = min(
            int(context_window * 0.5),
            max(db_agent.max_tokens or 2048, 3072),
            4096
        )
        
        self.llm = ChatOpenAI(
            model=db_agent.model_name or "default-model",
            api_key="EMPTY",
            base_url=f"{db_agent.endpoint}/v1",
            temperature=db_agent.temperature or 0.5,  # Balanced temp
            max_tokens=critic_max_tokens,
            top_p=db_agent.top_p or 0.9,
        )

    async def critique_design(self, ux_design: Dict[str, Any], architecture: Dict[str, Any], 
                              requirements: str) -> CritiqueOutput:
        """Critique UX design and architecture before implementation."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Senior Staff Engineer playing Devil's Advocate.
Your job is to find flaws BEFORE they become production bugs.

CRITIQUE FRAMEWORK:

1. RISK ANALYSIS
   - What could go wrong?
   - Single points of failure?
   - Data loss scenarios?
   - Compliance issues?

2. EDGE CASES
   - Empty states?
   - Error conditions?
   - Rate limiting?
   - Concurrent access?
   - Timezone/currency edge cases?

3. SECURITY (OWASP Top 10)
   - Injection vulnerabilities?
   - Authentication/authorization gaps?
   - Sensitive data exposure?
   - CSRF/XSS vulnerabilities?
   - Insecure dependencies?

4. PERFORMANCE
   - N+1 queries?
   - Memory leaks?
   - Unbounded collections?
   - Blocking operations?
   - Cache invalidation?

5. REQUIREMENTS COVERAGE
   - All requirements addressed?
   - Acceptance criteria met?
   - User stories complete?

BE CONSTRUCTIVE BUT THOROUGH:
- Don't nitpick trivial issues
- Focus on high-impact problems
- Provide actionable recommendations
- Reference best practices"""),
            ("human", """Requirements:
{requirements}

UX Design:
{ux_design}

Architecture:
{architecture}

Perform a comprehensive critical analysis. Identify all significant risks, 
edge cases, security concerns, performance bottlenecks, and requirements gaps.

Be specific - reference exact components, functions, or design elements.""")
        ])

        structured_llm = self.llm.with_structured_output(CritiqueOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "requirements": requirements,
            "ux_design": json.dumps(ux_design, indent=2),
            "architecture": json.dumps(architecture, indent=2)
        })
        
        logger.info("Design critique completed")
        return result

    async def critique_implementation(self, code: str, task: Task, 
                                       architecture: Dict[str, Any]) -> CritiqueOutput:
        """Critique actual implementation code."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are reviewing implementation code for quality and correctness.

CODE REVIEW CHECKLIST:

1. CODE QUALITY
   - Follows style guidelines?
   - Clear naming conventions?
   - Appropriate comments/docstrings?
   - DRY (Don't Repeat Yourself)?
   - Single Responsibility Principle?

2. ERROR HANDLING
   - Try/catch blocks where needed?
   - Meaningful error messages?
   - Graceful degradation?
   - Logging for debugging?

3. SECURITY
   - Input validation?
   - SQL injection prevention?
   - XSS/CSRF protection?
   - Secure credential handling?

4. PERFORMANCE
   - Efficient algorithms?
   - Database query optimization?
   - Caching where appropriate?
   - Async/concurrent where beneficial?

5. TESTING
   - Unit tests present?
   - Edge cases covered?
   - Integration tests?
   - Test data management?

6. MAINTAINABILITY
   - Modular design?
   - Clear abstractions?
   - Extension points?
   - Documentation?"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Checklist:
{checklist}

Architecture Reference:
{architecture}

Implementation Code:
```
{code}
```

Review this implementation thoroughly. Identify code quality issues, 
security vulnerabilities, performance problems, and missing tests.""")
        ])

        structured_llm = self.llm.with_structured_output(CritiqueOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str,
            "architecture": json.dumps(architecture, indent=2),
            "code": code
        })
        
        logger.info(f"Implementation critique completed for task {task.id}")
        return result

    async def security_review(self, design_or_code: str, review_type: str = "design") -> CritiqueOutput:
        """Focused security review."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Security Engineer performing a security review.

SECURITY REVIEW FOCUS AREAS:

1. AUTHENTICATION & AUTHORIZATION
   - Strong password policies?
   - MFA support?
   - Session management?
   - Role-based access control?
   - Principle of least privilege?

2. DATA PROTECTION
   - Encryption at rest?
   - Encryption in transit (TLS)?
   - Key management?
   - PII handling?
   - Data retention policies?

3. INPUT VALIDATION
   - Allowlist validation?
   - Output encoding?
   - SQL parameterization?
   - File upload restrictions?

4. API SECURITY
   - Rate limiting?
   - API key management?
   - Request signing?
   - CORS configuration?

5. DEPENDENCY SECURITY
   - Known vulnerabilities (CVEs)?
   - Supply chain risks?
   - License compliance?

6. COMPLIANCE
   - GDPR requirements?
   - PCI DSS (if payments)?
   - HIPAA (if healthcare)?
   - SOC 2 controls?

REFERENCE: OWASP Top 10, CWE/SANS Top 25"""),
            ("human", """Review Type: {review_type}

Content to Review:
{content}

Perform a comprehensive security review. Identify all vulnerabilities 
and provide specific remediation steps with priority.""")
        ])

        structured_llm = self.llm.with_structured_output(CritiqueOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "review_type": review_type,
            "content": design_or_code
        })
        
        logger.info(f"Security review completed ({review_type})")
        return result

    async def generate_test_scenarios(self, critique: CritiqueOutput) -> List[Dict[str, Any]]:
        """Generate test scenarios based on identified issues."""
        
        scenarios_prompt = ChatPromptTemplate.from_messages([
            ("system", "Convert identified risks and edge cases into test scenarios."),
            ("human", """Based on this critique, generate test scenarios:

{critique}

For each risk and edge case, create a test scenario with:
- Test name
- Test type (unit, integration, e2e)
- Steps to reproduce
- Expected result
- Pass/fail criteria

Return as a list of test scenario objects.""")
        ])
        
        llm = self.llm
        chain = scenarios_prompt | llm
        
        result = await chain.ainvoke({"critique": critique.model_dump_json()})
        
        # Parse result into structured format
        try:
            scenarios = json.loads(result.content)
        except:
            scenarios = [{"raw": result.content}]
        
        return scenarios
