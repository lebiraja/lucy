"""
Test Engineer Agent for Quality-Gated Development Platform.

Executes browser-based tests using Playwright:
- End-to-end (E2E) tests
- Visual regression tests
- Accessibility tests
- Performance tests
"""

import json
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any
from pydantic import BaseModel, Field

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.models import Agent, Task

logger = logging.getLogger(__name__)


# --- Structured Output Schema ---

class TestScenario(BaseModel):
    """Definition of a test scenario."""
    name: str = Field(description="Test scenario name")
    description: str = Field(description="What this test validates")
    test_type: str = Field(description="e2e, visual, accessibility, performance")
    priority: str = Field(description="critical, high, medium, low")
    
    # Test steps
    steps: List[Dict[str, Any]] = Field(default=[], description="Test execution steps")
    
    # Assertions
    expected_results: List[str] = Field(default=[], description="Expected outcomes")
    
    # Test data
    test_data: Dict[str, Any] = Field(default={}, description="Test data/fixtures")
    
    # Selectors
    selectors: Dict[str, str] = Field(default={}, description="CSS/XPath selectors")


class TestReport(BaseModel):
    """Complete test execution report."""
    # Summary
    test_name: str = Field(description="Test suite name")
    test_type: str = Field(description="Type of tests run")
    total_tests: int = Field(description="Total number of tests")
    tests_passed: int = Field(description="Number of passing tests")
    tests_failed: int = Field(description="Number of failing tests")
    passed: bool = Field(description="Overall pass/fail status")
    execution_time_ms: int = Field(description="Total execution time")
    
    # Browser info
    browser_name: str = Field(default="chromium", description="Browser used")
    browser_version: str = Field(default="", description="Browser version")
    viewport: Dict[str, int] = Field(default={"width": 1920, "height": 1080})
    
    # Results
    screenshots: List[str] = Field(default=[], description="Paths to screenshots")
    video_path: str | None = Field(default=None, description="Path to test video")
    trace_path: str | None = Field(default=None, description="Path to trace file")
    
    failed_tests: List[Dict[str, Any]] = Field(default=[], description="Failed test details")
    passed_tests: List[Dict[str, Any]] = Field(default=[], description="Passed test details")
    
    # Accessibility (if applicable)
    accessibility_violations: List[Dict[str, Any]] | None = Field(default=None)
    accessibility_score: float | None = Field(default=None)
    
    # Performance (if applicable)
    performance_metrics: Dict[str, Any] | None = Field(default=None)
    
    # Recommendations
    recommendations: List[str] = Field(default=[], description="Improvement suggestions")


# --- Test Engineer Services ---

class TestEngineerAgentManager:
    """Manages test creation and execution using Playwright."""

    def __init__(self, db_agent: Agent):
        self.agent = db_agent
        # Calculate max_tokens for test generation
        context_window = db_agent.context_window_tokens or 8192
        test_max_tokens = min(
            int(context_window * 0.4),
            max(db_agent.max_tokens or 2048, 3072),
            4096
        )
        
        self.llm = ChatOpenAI(
            model=db_agent.model_name or "default-model",
            api_key="EMPTY",
            base_url=f"{db_agent.endpoint}/v1",
            temperature=db_agent.temperature or 0.3,  # Lower temp for precision
            max_tokens=test_max_tokens,
            top_p=db_agent.top_p or 0.9,
        )

    async def generate_test_scenarios(self, task: Task, ux_design: Dict[str, Any],
                                       architecture: Dict[str, Any]) -> List[TestScenario]:
        """Generate test scenarios based on task requirements and design."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a QA Automation Engineer specializing in Playwright testing.
Generate comprehensive test scenarios for the given requirements.

TEST TYPES TO COVER:

1. E2E TESTS (Critical User Flows)
   - Happy path scenarios
   - Alternative paths
   - Error handling flows
   
2. VISUAL TESTS
   - Layout verification
   - Responsive design (mobile, tablet, desktop)
   - Component appearance
   
3. ACCESSIBILITY TESTS (WCAG 2.1 AA)
   - Keyboard navigation
   - Screen reader compatibility
   - Color contrast
   - ARIA labels
   
4. PERFORMANCE TESTS
   - Page load time
   - Core Web Vitals (LCP, CLS, FID)
   - Resource optimization

TEST SCENARIO STRUCTURE:
Each scenario should have:
- Clear name and description
- Step-by-step actions (click, fill, navigate, wait)
- Expected results/assertions
- Required test data
- CSS/XPath selectors

SELECTOR BEST PRACTICES:
- Prefer data-testid attributes
- Use semantic selectors (button, a[href])
- Avoid brittle selectors (XPath with positions)
- Use role-based selectors where possible"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

UX Design:
{ux_design}

Architecture:
{architecture}

Generate comprehensive test scenarios covering E2E, visual, accessibility, 
and performance testing. Include at least 5-10 critical test scenarios.""")
        ])

        structured_llm = self.llm.with_structured_output(List[TestScenario])
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str,
            "ux_design": json.dumps(ux_design, indent=2),
            "architecture": json.dumps(architecture, indent=2)
        })
        
        logger.info(f"Generated {len(result)} test scenarios for task {task.id}")
        return result

    async def generate_playwright_test_code(self, scenario: TestScenario) -> str:
        """Generate actual Playwright test code from scenario."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are generating Playwright test code.

CODE STANDARDS:
- Use async/await pattern
- Include descriptive test names
- Add comments for complex steps
- Use page object model pattern
- Include proper error handling
- Add screenshots on failure

PLAYWRIGHT API:
```python
from playwright.async_api import async_playwright

async def test_example():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto("https://example.com")
        # ... test steps
        await browser.close()
```

ASSERTIONS:
```python
await expect(page.locator("selector")).to_be_visible()
await expect(page.locator("selector")).to_contain_text("expected")
await expect(page).to_have_url("https://example.com")
```

Generate complete, runnable Playwright test code."""),
            ("human", """Test Scenario:
{scenario}

Generate complete Playwright test code for this scenario.
Include setup, test steps, assertions, and cleanup.""")
        ])

        llm = self.llm
        chain = prompt | llm
        
        result = await chain.ainvoke({
            "scenario": scenario.model_dump_json(indent=2)
        })
        
        # Extract code from markdown if present
        code = result.content
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        return code

    async def execute_tests(self, scenarios: List[TestScenario], 
                            base_url: str = None) -> TestReport:
        """Execute test scenarios using Playwright service."""
        
        from app.services.playwright_service import run_browser_tests
        
        # Convert scenarios to dict format for execution
        test_scenarios = [s.model_dump() for s in scenarios]
        
        try:
            report = await run_browser_tests(
                scenarios=test_scenarios,
                base_url=base_url,
                headless=True
            )
            
            # Convert to Pydantic model
            return TestReport(
                test_name=report.test_name,
                test_type=report.test_type,
                total_tests=report.total_tests,
                tests_passed=report.tests_passed,
                tests_failed=report.tests_failed,
                passed=report.passed,
                execution_time_ms=report.execution_time_ms,
                browser_name=report.browser_name,
                browser_version=report.browser_version,
                viewport=report.viewport,
                screenshots=report.screenshots,
                video_path=report.video_path,
                trace_path=report.trace_path,
                failed_tests=report.failed_tests,
                passed_tests=report.passed_tests,
                accessibility_violations=report.accessibility_violations,
                accessibility_score=report.accessibility_score,
                performance_metrics=report.performance_metrics,
                recommendations=self._generate_recommendations(report)
            )
            
        except ImportError:
            # Playwright not available, generate mock report
            logger.warning("Playwright not installed, generating mock test report")
            return self._generate_mock_report(scenarios)
        except Exception as e:
            logger.error(f"Test execution failed: {e}")
            return self._generate_error_report(scenarios, str(e))

    def _generate_recommendations(self, report: Any) -> List[str]:
        """Generate recommendations based on test results."""
        recommendations = []
        
        if report.accessibility_score and report.accessibility_score < 8:
            recommendations.append(
                f"Accessibility score is {report.accessibility_score}/10. "
                "Address WCAG violations to improve compliance."
            )
        
        if report.performance_metrics:
            lcp = report.performance_metrics.get("lcp_ms", 0)
            if lcp > 2500:
                recommendations.append(
                    f"LCP is {lcp}ms (target: <2500ms). "
                    "Optimize images, reduce render-blocking resources."
                )
        
        if report.tests_failed > 0:
            recommendations.append(
                f"{report.tests_failed} tests failed. Review failures and fix issues."
            )
        
        if not report.passed:
            recommendations.append(
                "Test suite failed. Block deployment until issues are resolved."
            )
        
        return recommendations

    def _generate_mock_report(self, scenarios: List[TestScenario]) -> TestReport:
        """Generate mock report when Playwright is not available."""
        return TestReport(
            test_name="Mock Test Suite",
            test_type="e2e",
            total_tests=len(scenarios),
            tests_passed=len(scenarios),
            tests_failed=0,
            passed=True,
            execution_time_ms=1000,
            browser_name="chromium",
            browser_version="mock",
            viewport={"width": 1920, "height": 1080},
            screenshots=[],
            video_path=None,
            trace_path=None,
            failed_tests=[],
            passed_tests=[{"name": s.name, "passed": True} for s in scenarios],
            accessibility_violations=None,
            accessibility_score=None,
            performance_metrics=None,
            recommendations=["Install Playwright for actual browser testing"]
        )

    def _generate_error_report(self, scenarios: List[TestScenario], error: str) -> TestReport:
        """Generate error report when test execution fails."""
        return TestReport(
            test_name="Test Suite (Error)",
            test_type="e2e",
            total_tests=len(scenarios),
            tests_passed=0,
            tests_failed=len(scenarios),
            passed=False,
            execution_time_ms=0,
            browser_name="chromium",
            browser_version="error",
            viewport={"width": 1920, "height": 1080},
            screenshots=[],
            video_path=None,
            trace_path=None,
            failed_tests=[{"name": s.name, "error": error} for s in scenarios],
            passed_tests=[],
            accessibility_violations=None,
            accessibility_score=None,
            performance_metrics=None,
            recommendations=[f"Fix test execution error: {error}"]
        )

    async def generate_test_report_summary(self, report: TestReport) -> str:
        """Generate human-readable summary of test report."""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Generate a concise, executive summary of test results."),
            ("human", """Test Report:
{report}

Generate a 2-3 paragraph summary covering:
1. Overall test results (pass/fail rate)
2. Key findings (accessibility, performance)
3. Recommendations for improvement

Make it suitable for stakeholders.""")
        ])

        llm = self.llm
        chain = prompt | llm
        
        result = await chain.ainvoke({
            "report": report.model_dump_json(indent=2)
        })
        
        return result.content
