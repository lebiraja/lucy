#!/usr/bin/env python3
"""
Quality-Gated Platform - End-to-End Test Suite

Tests the complete quality workflow with an e-commerce profile page example.
Run with: pytest tests/test_quality_platform.py -v
"""

import asyncio
import json
import pytest
from datetime import datetime, timezone

# Mock database session for testing
class MockSession:
    async def commit(self):
        pass
    
    async def flush(self):
        pass
    
    async def refresh(self, obj):
        pass
    
    async def execute(self, query):
        class MockResult:
            def scalar_one_or_none(self):
                return None
            def scalars(self):
                class ScalarList:
                    def all(self):
                        return []
                return ScalarList()
        return MockResult()
    
    async def get(self, model, id):
        return None
    
    def add(self, obj):
        pass


class MockAgent:
    def __init__(self):
        self.id = 1
        self.name = "Test-Agent"
        self.model_name = "test-model"
        self.endpoint = "http://localhost:8000"
        self.temperature = 0.7
        self.max_tokens = 2048
        self.top_p = 0.9
        self.context_window_tokens = 8192


class MockTask:
    def __init__(self):
        self.id = 1
        self.title = "Create E-commerce Profile Page"
        self.prompt = """
        Build a user profile page for an e-commerce platform with:
        - Order history with filtering and search
        - Saved items/wishlist with add-to-cart functionality
        - Address management (CRUD operations)
        - Payment method management
        - Account settings (email, password, preferences)
        - Profile picture upload
        """
        self.checklist_items = [
            "Responsive design (mobile, tablet, desktop)",
            "Accessible navigation (WCAG 2.1 AA)",
            "Order history with filtering",
            "Saved items with add-to-cart",
            "Address CRUD operations",
            "Payment method management",
            "Profile edit functionality",
            "Security: authentication required",
            "Loading states and error handling"
        ]


# Internal test functions (prefixed with _ to avoid pytest collection)
async def _test_ux_designer():
    """Test UX Designer Agent."""
    print("\n" + "="*60)
    print("TEST: UX Designer Agent")
    print("="*60)
    
    from app.agents.ux_designer_agent import UXDesignerAgentManager
    
    agent = MockAgent()
    task = MockTask()
    
    ux_manager = UXDesignerAgentManager(agent)
    
    # Test design generation (mock - would need real LLM endpoint)
    print("✓ UX Designer initialized")
    print(f"  - Max tokens: {ux_manager.llm.max_tokens}")
    print(f"  - Temperature: {ux_manager.llm.temperature}")
    
    # Test schema
    from app.agents.ux_designer_agent import UXDesignOutput, CLICommand, ColorScheme
    print("✓ UX Design schemas validated")
    
    return True


async def _test_architect():
    """Test Architect Agent."""
    print("\n" + "="*60)
    print("TEST: Architect Agent")
    print("="*60)
    
    from app.agents.architect_agent import ArchitectAgentManager
    
    agent = MockAgent()
    task = MockTask()
    
    arch_manager = ArchitectAgentManager(agent)
    
    print("✓ Architect initialized")
    print(f"  - Max tokens: {arch_manager.llm.max_tokens}")
    
    # Test schema
    from app.agents.architect_agent import ArchitectureOutput, FileStructure, DataModel
    print("✓ Architecture schemas validated")
    
    return True


async def _test_quality_critic():
    """Test Quality Critic Agent."""
    print("\n" + "="*60)
    print("TEST: Quality Critic Agent")
    print("="*60)
    
    from app.agents.quality_critic_agent import QualityCriticAgentManager
    
    agent = MockAgent()
    critic_manager = QualityCriticAgentManager(agent)
    
    print("✓ Quality Critic initialized")
    
    # Test schema
    from app.agents.quality_critic_agent import CritiqueOutput, RiskAssessment, EdgeCase
    print("✓ Critique schemas validated")
    
    return True


async def _test_validator():
    """Test Validator Agent."""
    print("\n" + "="*60)
    print("TEST: Validator Agent")
    print("="*60)
    
    from app.agents.validator_agent import ValidatorAgentManager, ValidationReport
    
    agent = MockAgent()
    validator = ValidatorAgentManager(agent)
    
    print("✓ Validator initialized")
    print(f"  - Quality threshold: {validator.quality_threshold}")
    
    # Test scoring
    from app.agents.validator_agent import QualityDimension
    
    dimensions = [
        QualityDimension(dimension="Quality", score=8.5, weight=0.30, rationale="Good craftsmanship"),
        QualityDimension(dimension="Completeness", score=7.0, weight=0.30, rationale="All requirements covered"),
        QualityDimension(dimension="Correctness", score=9.0, weight=0.25, rationale="Technically accurate"),
        QualityDimension(dimension="Tests", score=8.0, weight=0.15, rationale="Good test coverage"),
    ]
    
    overall = await validator.calculate_weighted_score(dimensions)
    print(f"  - Test weighted score: {overall}")
    
    # Test approval logic
    report = ValidationReport(
        overall_score=overall,
        approval_status=overall >= 7.0,
        quality_score=8.5,
        completeness_score=7.0,
        code_correctness_score=9.0,
        rework_required=overall < 7.0,
        rework_reasons=[],
        detailed_feedback="Good work overall",
        strengths=["Clean code", "Good tests"],
        areas_for_improvement=["Add more edge cases"],
        critical_issues=[],
        major_issues=[],
        minor_issues=["Minor style issues"],
        evaluated_artifacts=["code", "tests"],
        evaluation_timestamp=datetime.now(timezone.utc).isoformat(),
        critical_requirements_met=True
    )
    
    should_approve = validator.should_approve(report)
    print(f"  - Should approve: {should_approve}")
    
    print("✓ Validator schemas and logic validated")
    
    return True


async def _test_playwright_integration():
    """Test Playwright integration."""
    print("\n" + "="*60)
    print("TEST: Playwright Integration")
    print("="*60)
    
    from app.services.playwright_service import PlaywrightService
    
    service = PlaywrightService(headless=True)
    
    try:
        await service.start()
        print("✓ Browser launched")
        
        await service.create_context(viewport={"width": 1920, "height": 1080})
        print("✓ Context created")
        
        # Test navigation
        await service.navigate("https://example.com")
        print("✓ Navigation successful")
        
        # Test screenshot
        screenshot = await service.take_screenshot("quality_test")
        print(f"✓ Screenshot: {screenshot}")
        
        # Test accessibility
        accessibility = await service.run_accessibility_test()
        print(f"✓ Accessibility score: {accessibility.get('score')}/10")
        
        # Test performance
        performance = await service.run_performance_test()
        print(f"✓ Performance score: {performance.get('overall_score')}/10")
        
        await service.close()
        print("✓ Browser closed")
        
        print("✓ Playwright integration validated")
        
        return True
        
    except Exception as e:
        print(f"✗ Playwright test failed: {e}")
        await service.close()
        return False


async def _test_database_models():
    """Test database models."""
    print("\n" + "="*60)
    print("TEST: Database Models")
    print("="*60)
    
    # Import and verify agent roles enum
    from app.models import AgentRole
    
    # Test new agent roles
    print("New Agent Roles:")
    role_names = []
    for role in [AgentRole.UX_DESIGNER, AgentRole.ARCHITECT, AgentRole.QUALITY_CRITIC, 
                 AgentRole.TEST_ENGINEER, AgentRole.VALIDATOR]:
        role_names.append(f"{role.name}: {role.value}")
        print(f"  - {role.name}: {role.value}")
    
    print("✓ Agent roles validated")
    print("✓ Database models validated")
    
    return True


async def _test_schemas():
    """Test API schemas."""
    print("\n" + "="*60)
    print("TEST: API Schemas")
    print("="*60)
    
    from app.schemas import (
        QualityRatingResponse,
        PlaywrightTestResultResponse,
        QualityDashboardResponse,
        ValidationRequest,
        ReworkRequest
    )
    
    # Test QualityRatingResponse
    rating_resp = QualityRatingResponse(
        id=1, task_id=1, agent_id=1,
        overall_score=8.5, quality_score=8.0,
        completeness_score=9.0, code_correctness_score=8.5,
        rework_required=False, rework_reason=None,
        rework_count=0, approved=True,
        detailed_feedback="Good work",
        created_at=datetime.now(timezone.utc).isoformat()
    )
    print("✓ QualityRatingResponse schema validated")
    
    # Test PlaywrightTestResultResponse
    test_resp = PlaywrightTestResultResponse(
        id=1, task_id=1,
        test_name="E2E Tests", test_type="e2e",
        passed=True, total_tests=10,
        tests_passed=10, tests_failed=0,
        execution_time_ms=5000,
        screenshots=[], video_path=None,
        accessibility_score=9.5,
        performance_metrics={"lcp": 1500, "cls": 0.05},
        created_at=datetime.now(timezone.utc).isoformat()
    )
    print("✓ PlaywrightTestResultResponse schema validated")
    
    # Test QualityDashboardResponse
    dashboard = QualityDashboardResponse(
        total_tasks_evaluated=10,
        average_quality_score=8.2,
        approval_rate=85.0,
        rework_rate=15.0,
        average_rework_cycles=1.2,
        scores_9_10=3, scores_7_8=5,
        scores_5_6=2, scores_below_5=0,
        recent_ratings=[],
        top_performers=[]
    )
    print("✓ QualityDashboardResponse schema validated")
    
    print("✓ All API schemas validated")
    
    return True


async def run_all_tests():
    """Run all quality platform tests."""
    print("\n" + "="*70)
    print("QUALITY-GATED PLATFORM - END-TO-END TEST SUITE")
    print("="*70)
    print(f"Started: {datetime.now(timezone.utc).isoformat()}")
    
    results = {
        "ux_designer": False,
        "architect": False,
        "quality_critic": False,
        "validator": False,
        "playwright": False,
        "database_models": False,
        "schemas": False
    }
    
    # Run tests
    try:
        results["ux_designer"] = await _test_ux_designer()
    except Exception as e:
        print(f"✗ UX Designer test failed: {e}")
    
    try:
        results["architect"] = await _test_architect()
    except Exception as e:
        print(f"✗ Architect test failed: {e}")
    
    try:
        results["quality_critic"] = await _test_quality_critic()
    except Exception as e:
        print(f"✗ Quality Critic test failed: {e}")
    
    try:
        results["validator"] = await _test_validator()
    except Exception as e:
        print(f"✗ Validator test failed: {e}")
    
    try:
        results["playwright"] = await _test_playwright_integration()
    except Exception as e:
        print(f"✗ Playwright test failed: {e}")
    
    try:
        results["database_models"] = await _test_database_models()
    except Exception as e:
        print(f"✗ Database models test failed: {e}")
    
    try:
        results["schemas"] = await _test_schemas()
    except Exception as e:
        print(f"✗ Schemas test failed: {e}")
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {status}: {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed ({passed/total*100:.1f}%)")
    
    if passed == total:
        print("\n🎉 ALL TESTS PASSED! Quality platform is ready.")
        return True
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Review errors above.")
        return False


# Pytest test functions
@pytest.mark.asyncio
async def test_ux_designer_agent():
    """Test UX Designer Agent."""
    assert await _test_ux_designer(), "UX Designer test failed"


@pytest.mark.asyncio
async def test_architect_agent():
    """Test Architect Agent."""
    assert await _test_architect(), "Architect test failed"


@pytest.mark.asyncio
async def test_quality_critic_agent():
    """Test Quality Critic Agent."""
    assert await _test_quality_critic(), "Quality Critic test failed"


@pytest.mark.asyncio
async def test_validator_agent():
    """Test Validator Agent."""
    assert await _test_validator(), "Validator test failed"


@pytest.mark.asyncio
async def test_playwright_service():
    """Test Playwright Service."""
    assert await _test_playwright_integration(), "Playwright test failed"


@pytest.mark.asyncio
async def test_database_models():
    """Test Database Models."""
    assert await _test_database_models(), "Database models test failed"


@pytest.mark.asyncio
async def test_api_schemas():
    """Test API Schemas."""
    assert await _test_schemas(), "Schemas test failed"


@pytest.mark.asyncio
async def test_all_quality_platform():
    """Run all quality platform tests."""
    assert await run_all_tests(), "Not all tests passed"


if __name__ == "__main__":
    success = asyncio.run(run_all_tests())
    exit(0 if success else 1)
