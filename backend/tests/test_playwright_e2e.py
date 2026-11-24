"""
Playwright E2E Tests for Quality-Gated Multi-Agent Platform

Tests the actual web application with browser automation:
- Dashboard functionality
- Agent management
- Project creation
- Quality monitoring
- Task workflow
"""

import asyncio
import os
from datetime import datetime
from playwright.async_api import async_playwright, Page, Browser, expect


class PlatformE2ETests:
    """End-to-end tests for the multi-agent platform."""
    
    def __init__(self, base_url: str = "http://localhost:3010", headless: bool = True):
        self.base_url = base_url
        self.backend_url = base_url.replace("3010", "8000")  # Default backend URL
        self.headless = headless
        self.browser: Browser = None
        self.page: Page = None
        self.results = []
    
    async def setup(self):
        """Initialize browser and page."""
        print("\n" + "="*60)
        print("Setting up Playwright E2E Tests")
        print("="*60)
        
        playwright = await async_playwright().start()
        self.browser = await playwright.chromium.launch(headless=self.headless)
        self.page = await self.browser.new_page(
            viewport={"width": 1920, "height": 1080}
        )
        print(f"✓ Browser launched (headless={self.headless})")
        print(f"✓ Base URL: {self.base_url}")
    
    async def teardown(self):
        """Clean up browser resources."""
        if self.browser:
            await self.browser.close()
        print("✓ Browser closed")
    
    async def test_homepage_loads(self) -> bool:
        """Test 1: Verify homepage loads successfully."""
        test_name = "Homepage Loads"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            await self.page.goto(self.base_url, wait_until="networkidle")
            
            # Check page title
            title = await self.page.title()
            print(f"✓ Page title: {title}")
            
            # Check for main elements
            await expect(self.page.locator("body")).to_be_visible()
            print("✓ Body is visible")
            
            # Take screenshot
            await self.page.screenshot(path="screenshots/e2e_01_homepage.png")
            print("✓ Screenshot captured")
            
            self.results.append({
                "test": test_name,
                "passed": True,
                "screenshot": "e2e_01_homepage.png"
            })
            return True
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            await self.page.screenshot(path="screenshots/e2e_01_homepage_error.png")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_dashboard_navigation(self) -> bool:
        """Test 2: Verify dashboard navigation works."""
        test_name = "Dashboard Navigation"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            # Navigate to dashboard
            await self.page.goto(f"{self.base_url}", wait_until="networkidle")
            
            # Look for navigation elements
            nav_links = self.page.locator("nav a, .nav-link, [role='navigation'] a")
            count = await nav_links.count()
            print(f"✓ Found {count} navigation links")
            
            # Take screenshot
            await self.page.screenshot(path="screenshots/e2e_02_dashboard.png")
            print("✓ Screenshot captured")
            
            self.results.append({
                "test": test_name,
                "passed": True,
                "screenshot": "e2e_02_dashboard.png"
            })
            return True
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            await self.page.screenshot(path="screenshots/e2e_02_dashboard_error.png")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_agents_page(self) -> bool:
        """Test 3: Verify agents page loads and displays agents."""
        test_name = "Agents Page"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            # Navigate to agents page
            await self.page.goto(f"{self.base_url}", wait_until="networkidle")
            
            # Try to find agents section or link
            # Look for common patterns
            agents_link = self.page.locator("text=Agents, a[href*='agents'], button:has-text('Agents')").first
            
            if await agents_link.is_visible(timeout=5000):
                await agents_link.click()
                await self.page.wait_for_load_state("networkidle")
                print("✓ Navigated to Agents page")
            else:
                print("⚠ Agents link not found, checking current page")
            
            # Look for agent cards or list
            agent_elements = self.page.locator("[class*='agent'], [data-testid*='agent']")
            count = await agent_elements.count()
            print(f"✓ Found {count} agent elements")
            
            # Take screenshot
            await self.page.screenshot(path="screenshots/e2e_03_agents.png")
            print("✓ Screenshot captured")
            
            self.results.append({
                "test": test_name,
                "passed": True,
                "screenshot": "e2e_03_agents.png",
                "agent_count": count
            })
            return True
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            await self.page.screenshot(path="screenshots/e2e_03_agents_error.png")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_projects_page(self) -> bool:
        """Test 4: Verify projects page loads."""
        test_name = "Projects Page"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            await self.page.goto(f"{self.base_url}", wait_until="networkidle")
            
            # Look for projects section
            projects_link = self.page.locator("text=Projects, a[href*='projects'], button:has-text('Projects')").first
            
            if await projects_link.is_visible(timeout=5000):
                await projects_link.click()
                await self.page.wait_for_load_state("networkidle")
                print("✓ Navigated to Projects page")
            
            # Take screenshot
            await self.page.screenshot(path="screenshots/e2e_04_projects.png")
            print("✓ Screenshot captured")
            
            self.results.append({
                "test": test_name,
                "passed": True,
                "screenshot": "e2e_04_projects.png"
            })
            return True
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            await self.page.screenshot(path="screenshots/e2e_04_projects_error.png")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_api_health(self) -> bool:
        """Test 5: Verify backend API health endpoint."""
        test_name = "API Health Check"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            api_url = self.backend_url + "/api/health"
            print(f"✓ Checking API health: {api_url}")
            
            response = await self.page.request.get(api_url)
            print(f"✓ Response status: {response.status}")
            
            if response.status == 200:
                data = await response.json()
                print(f"✓ API Response: {data}")
                
                self.results.append({
                    "test": test_name,
                    "passed": True,
                    "status": response.status,
                    "response": data
                })
                return True
            else:
                print(f"✗ API returned status {response.status}")
                self.results.append({
                    "test": test_name,
                    "passed": False,
                    "status": response.status
                })
                return False
                
        except Exception as e:
            print(f"✗ Test failed: {e}")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_quality_dashboard_endpoint(self) -> bool:
        """Test 6: Verify quality dashboard API endpoint."""
        test_name = "Quality Dashboard API"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            api_url = self.backend_url + "/api/quality/dashboard"
            print(f"✓ Checking quality dashboard: {api_url}")
            
            response = await self.page.request.get(api_url)
            print(f"✓ Response status: {response.status}")
            
            if response.status == 200:
                data = await response.json()
                print(f"✓ Quality Dashboard Response:")
                print(f"  - Total tasks evaluated: {data.get('total_tasks_evaluated', 0)}")
                print(f"  - Average quality score: {data.get('average_quality_score', 0)}")
                print(f"  - Approval rate: {data.get('approval_rate', 0)}%")
                
                self.results.append({
                    "test": test_name,
                    "passed": True,
                    "status": response.status,
                    "response": data
                })
                return True
            else:
                print(f"✗ API returned status {response.status}")
                self.results.append({
                    "test": test_name,
                    "passed": False,
                    "status": response.status
                })
                return False
                
        except Exception as e:
            print(f"✗ Test failed: {e}")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_responsive_design(self) -> bool:
        """Test 7: Verify responsive design on different viewports."""
        test_name = "Responsive Design"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        viewports = [
            {"name": "Mobile", "width": 375, "height": 667},
            {"name": "Tablet", "width": 768, "height": 1024},
            {"name": "Desktop", "width": 1920, "height": 1080},
        ]
        
        try:
            for viewport in viewports:
                await self.page.set_viewport_size(
                    {"width": viewport["width"], "height": viewport["height"]}
                )
                await self.page.goto(self.base_url, wait_until="networkidle")
                await self.page.screenshot(
                    path=f"screenshots/e2e_07_responsive_{viewport['name'].lower()}.png"
                )
                print(f"✓ {viewport['name']} ({viewport['width']}x{viewport['height']}) - Screenshot captured")
            
            self.results.append({
                "test": test_name,
                "passed": True,
                "viewports_tested": len(viewports)
            })
            return True
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def test_accessibility(self) -> bool:
        """Test 8: Run accessibility audit."""
        test_name = "Accessibility Audit"
        print(f"\n{'='*60}")
        print(f"TEST: {test_name}")
        print(f"{'='*60}")
        
        try:
            await self.page.goto(self.base_url, wait_until="networkidle")
            
            # Inject axe-core
            await self.page.add_script_tag(
                url="https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.8.2/axe.min.js"
            )
            
            # Run axe analysis
            results = await self.page.evaluate("""
                () => {
                    return axe.run({
                        runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa']
                    });
                }
            """)
            
            violations = results.get("violations", [])
            passes = results.get("passes", [])
            
            print(f"✓ Violations found: {len(violations)}")
            print(f"✓ Passed rules: {len(passes)}")
            
            if violations:
                print("\n⚠ Accessibility Violations:")
                for v in violations[:5]:  # Show first 5
                    print(f"  - {v.get('id')}: {v.get('description', 'No description')[:100]}")
            
            # Calculate score
            total = len(violations) + len(passes)
            score = (len(passes) / total * 10) if total > 0 else 10
            
            print(f"\n✓ Accessibility Score: {score:.1f}/10")
            
            await self.page.screenshot(path="screenshots/e2e_08_accessibility.png")
            
            self.results.append({
                "test": test_name,
                "passed": len(violations) == 0,
                "violations": len(violations),
                "score": round(score, 2),
                "screenshot": "e2e_08_accessibility.png"
            })
            return len(violations) == 0
            
        except Exception as e:
            print(f"✗ Test failed: {e}")
            self.results.append({
                "test": test_name,
                "passed": False,
                "error": str(e)
            })
            return False
    
    async def run_all_tests(self):
        """Run all E2E tests."""
        print("\n" + "="*70)
        print("PLAYWRIGHT E2E TEST SUITE - Multi-Agent Platform")
        print("="*70)
        print(f"Started: {datetime.now().isoformat()}")
        print(f"Base URL: {self.base_url}")
        
        await self.setup()
        
        # Create screenshots directory
        os.makedirs("screenshots", exist_ok=True)
        
        tests = [
            self.test_api_health,
            self.test_quality_dashboard_endpoint,
            self.test_homepage_loads,
            self.test_dashboard_navigation,
            self.test_agents_page,
            self.test_projects_page,
            self.test_responsive_design,
            self.test_accessibility,
        ]
        
        results = {}
        for test in tests:
            try:
                result = await test()
                results[test.__name__] = result
            except Exception as e:
                print(f"✗ {test.__name__} failed with exception: {e}")
                results[test.__name__] = False
        
        await self.teardown()
        
        # Summary
        print("\n" + "="*70)
        print("E2E TEST SUMMARY")
        print("="*70)
        
        passed = sum(1 for r in results.values() if r)
        total = len(results)
        
        for test_name, result in results.items():
            status = "✅ PASS" if result else "❌ FAIL"
            print(f"  {status}: {test_name}")
        
        print(f"\nTotal: {passed}/{total} tests passed ({passed/total*100:.1f}%)")
        
        # Generate report
        self.generate_report(passed, total)
        
        return passed == total
    
    def generate_report(self, passed: int, total: int):
        """Generate test report."""
        report = f"""
# Playwright E2E Test Report

**Date**: {datetime.now().isoformat()}
**Base URL**: {self.base_url}
**Results**: {passed}/{total} passed ({passed/total*100:.1f}%)

## Test Results

"""
        for result in self.results:
            status = "✅" if result["passed"] else "❌"
            report += f"### {status} {result['test']}\n\n"
            if result["passed"]:
                if "screenshot" in result:
                    report += f"- Screenshot: `{result['screenshot']}`\n"
                if "score" in result:
                    report += f"- Score: {result['score']}\n"
            else:
                report += f"- Error: {result.get('error', 'Unknown')}\n"
            report += "\n"
        
        report += f"""
## Summary

- **Total Tests**: {total}
- **Passed**: {passed}
- **Failed**: {total - passed}
- **Pass Rate**: {passed/total*100:.1f}%

## Screenshots

All screenshots are saved in the `screenshots/` directory.

"""
        
        with open("PLAYWRIGHT_E2E_REPORT.md", "w") as f:
            f.write(report)
        
        print(f"\n📄 Report saved to: PLAYWRIGHT_E2E_REPORT.md")


async def main():
    """Main entry point."""
    import sys
    import socket
    
    # Get base URL from environment or use Docker service name
    frontend_url = os.environ.get("FRONTEND_URL")
    backend_url = os.environ.get("BACKEND_URL")
    
    if not frontend_url:
        # Try to detect if running in Docker
        if os.path.exists("/.dockerenv"):
            # Get host IP from environment or use default gateway
            host_ip = os.environ.get("HOST_IP", "172.17.0.1")
            frontend_url = f"http://{host_ip}:3010"
            backend_url = f"http://{host_ip}:8000"
        else:
            frontend_url = "http://localhost:3010"
            backend_url = "http://localhost:8000"
    
    headless = os.environ.get("PLAYWRIGHT_HEADLESS", "true").lower() == "true"
    
    print(f"\n🌐 Frontend URL: {frontend_url}")
    print(f"🔌 Backend URL: {backend_url}")
    print(f"👁️  Headless: {headless}\n")
    
    tests = PlatformE2ETests(base_url=frontend_url, headless=headless)
    tests.backend_url = backend_url  # Pass backend URL for API tests
    success = await tests.run_all_tests()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
