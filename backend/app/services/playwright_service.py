"""
Playwright Service for Browser-Based Testing.

Provides:
- Browser automation with Playwright
- Visual regression testing
- Accessibility testing
- Performance metrics collection
- Screenshot and video capture
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)

# Try to import playwright, handle if not installed
try:
    from playwright.async_api import async_playwright, Page, Browser, BrowserContext
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not installed. Install with: pip install playwright && playwright install")


@dataclass
class TestResult:
    """Result of a single test."""
    name: str
    passed: bool
    duration_ms: int
    error: Optional[str] = None
    screenshot: Optional[str] = None
    trace: Optional[str] = None


@dataclass
class TestReport:
    """Complete test execution report."""
    test_name: str
    test_type: str  # e2e, visual, accessibility, performance
    total_tests: int
    tests_passed: int
    tests_failed: int
    passed: bool
    execution_time_ms: int
    browser_name: str
    browser_version: str
    viewport: Dict[str, int]
    screenshots: List[str]
    video_path: Optional[str]
    trace_path: Optional[str]
    failed_tests: List[Dict[str, Any]]
    passed_tests: List[Dict[str, Any]]
    accessibility_violations: Optional[List[Dict[str, Any]]]
    accessibility_score: Optional[float]
    performance_metrics: Optional[Dict[str, Any]]


class PlaywrightService:
    """Service for running browser tests with Playwright."""
    
    def __init__(self, headless: bool = True, browser_name: str = "chromium"):
        self.headless = headless
        self.browser_name = browser_name
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._screenshots: List[str] = []
        self._video_path: Optional[str] = None
        self._trace_path: Optional[str] = None
    
    async def start(self):
        """Initialize Playwright and launch browser."""
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError("Playwright is not installed. Install with: pip install playwright && playwright install")
        
        self.playwright = await async_playwright().start()
        
        # Launch browser
        browser_args = {
            "headless": self.headless,
            "args": [
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-accelerated-2d-canvas",
                "--disable-gpu",
            ]
        }
        
        if self.browser_name == "chromium":
            self.browser = await self.playwright.chromium.launch(**browser_args)
        elif self.browser_name == "firefox":
            self.browser = await self.playwright.firefox.launch(**browser_args)
        elif self.browser_name == "webkit":
            self.browser = await self.playwright.webkit.launch(**browser_args)
        else:
            self.browser = await self.playwright.chromium.launch(**browser_args)
        
        logger.info(f"Browser launched: {self.browser_name}")
    
    async def create_context(self, viewport: Dict[str, int] = None, 
                             record_video: bool = False, record_trace: bool = False,
                             video_path: str = None):
        """Create browser context with optional recording."""
        context_options = {
            "viewport": viewport or {"width": 1920, "height": 1080},
            "device_scale_factor": 1,
        }
        
        if record_video and video_path:
            context_options["record_video_dir"] = video_path
            context_options["record_video_size"] = viewport or {"width": 1920, "height": 1080}
        
        self.context = await self.browser.new_context(**context_options)
        
        # Enable trace if requested
        if record_trace:
            await self.context.tracing.start(screenshots=True, snapshots=True)
        
        self.page = await self.context.new_page()
        logger.info("Browser context created")
    
    async def navigate(self, url: str, wait_until: str = "networkidle"):
        """Navigate to URL."""
        if not self.page:
            raise RuntimeError("Page not created. Call create_context() first.")
        
        response = await self.page.goto(url, wait_until=wait_until)
        logger.info(f"Navigated to: {url}")
        return response
    
    async def take_screenshot(self, name: str, full_page: bool = True) -> str:
        """Take screenshot and save to file."""
        if not self.page:
            raise RuntimeError("Page not created.")
        
        screenshot_dir = Path("screenshots")
        screenshot_dir.mkdir(exist_ok=True)
        
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"{screenshot_dir}/{timestamp}_{name}.png"
        
        await self.page.screenshot(
            path=str(filename),
            full_page=full_page,
            type="png"
        )
        
        self._screenshots.append(str(filename))
        logger.info(f"Screenshot saved: {filename}")
        return str(filename)
    
    async def run_accessibility_test(self) -> Dict[str, Any]:
        """Run accessibility audit using axe-core."""
        if not self.page:
            raise RuntimeError("Page not created.")
        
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
        
        # Calculate accessibility score
        total_rules = len(violations) + len(passes)
        if total_rules > 0:
            score = (len(passes) / total_rules) * 10
        else:
            score = 10.0
        
        return {
            "violations": violations,
            "passes": passes,
            "score": round(score, 2),
            "violation_count": len(violations)
        }
    
    async def run_performance_test(self) -> Dict[str, Any]:
        """Collect Core Web Vitals and performance metrics."""
        if not self.page:
            raise RuntimeError("Page not created.")
        
        # Get performance metrics
        metrics = await self.page.evaluate("""
            () => {
                const perf = performance.getEntriesByType('navigation')[0];
                const paint = performance.getEntriesByType('paint');
                
                // Get LCP (Largest Contentful Paint)
                const lcp = performance.getEntriesByType('largest-contentful-paint').pop();
                
                // Get CLS (Cumulative Layout Shift)
                let cls = 0;
                const clsEntries = performance.getEntriesByType('layout-shift');
                for (const entry of clsEntries) {
                    if (!entry.hadRecentInput) {
                        cls += entry.value;
                    }
                }
                
                return {
                    // Timing metrics
                    dom_content_loaded: perf.domContentLoadedEventEnd - perf.startTime,
                    load_complete: perf.loadEventEnd - perf.startTime,
                    first_paint: paint.find(p => p.name === 'first-paint')?.startTime || 0,
                    first_contentful_paint: paint.find(p => p.name === 'first-contentful-paint')?.startTime || 0,
                    
                    // Core Web Vitals
                    largest_contentful_paint: lcp?.startTime || 0,
                    cumulative_layout_shift: cls,
                    
                    // Resource timing
                    resource_count: performance.getEntriesByType('resource').length,
                    total_transfer_size: performance.getEntriesByType('resource')
                        .reduce((sum, r) => sum + (r.transferSize || 0), 0)
                };
            }
        """)
        
        # Rate performance
        lcp = metrics.get("largest_contentful_paint", 0)
        cls = metrics.get("cumulative_layout_shift", 0)
        
        # LCP scoring: <2.5s good, <4s needs improvement, >4s poor
        if lcp < 2500:
            lcp_score = 10
        elif lcp < 4000:
            lcp_score = 6
        else:
            lcp_score = 3
        
        # CLS scoring: <0.1 good, <0.25 needs improvement, >0.25 poor
        if cls < 0.1:
            cls_score = 10
        elif cls < 0.25:
            cls_score = 6
        else:
            cls_score = 3
        
        overall_score = (lcp_score + cls_score) / 2
        
        return {
            "metrics": metrics,
            "overall_score": round(overall_score, 2),
            "lcp_score": lcp_score,
            "cls_score": cls_score,
            "lcp_ms": lcp,
            "cls_value": cls
        }
    
    async def run_visual_regression_test(self, baseline_path: str) -> Dict[str, Any]:
        """Compare current page with baseline screenshot."""
        if not self.page:
            raise RuntimeError("Page not created.")
        
        current_screenshot = await self.take_screenshot("current")
        
        # Compare with baseline
        baseline = Path(baseline_path)
        if not baseline.exists():
            return {
                "passed": False,
                "error": "Baseline screenshot not found",
                "current": current_screenshot
            }
        
        # Simple pixel comparison (in production, use pixelmatch or similar)
        from PIL import Image, ImageChops
        import numpy as np
        
        baseline_img = Image.open(baseline_path)
        current_img = Image.open(current_screenshot)
        
        if baseline_img.size != current_img.size:
            return {
                "passed": False,
                "error": "Image size mismatch",
                "baseline_size": baseline_img.size,
                "current_size": current_img.size
            }
        
        # Calculate difference
        diff = ImageChops.difference(baseline_img, current_img)
        diff_array = np.array(diff)
        diff_pixels = np.sum(diff_array > 0)
        total_pixels = diff_array.size
        
        diff_percentage = (diff_pixels / total_pixels) * 100 if total_pixels > 0 else 0
        
        # Threshold: <1% difference is acceptable
        passed = diff_percentage < 1.0
        
        return {
            "passed": passed,
            "diff_percentage": round(diff_percentage, 4),
            "diff_pixels": int(diff_pixels),
            "total_pixels": total_pixels,
            "current": current_screenshot,
            "baseline": baseline_path
        }
    
    async def execute_test_scenario(self, scenario: Dict[str, Any]) -> TestResult:
        """Execute a single test scenario."""
        start_time = datetime.now(timezone.utc)
        
        try:
            steps = scenario.get("steps", [])
            
            for step in steps:
                action = step.get("action")
                selector = step.get("selector")
                value = step.get("value")
                
                if action == "click" and selector:
                    await self.page.click(selector)
                elif action == "fill" and selector and value:
                    await self.page.fill(selector, value)
                elif action == "navigate" and value:
                    await self.navigate(value)
                elif action == "wait_for" and selector:
                    await self.page.wait_for_selector(selector)
                elif action == "assert_visible" and selector:
                    await self.page.wait_for_selector(selector, state="visible")
                elif action == "assert_text" and selector and value:
                    element = await self.page.wait_for_selector(selector)
                    text = await element.text_content()
                    if value not in text:
                        raise AssertionError(f"Expected '{value}' in text, got: {text}")
            
            end_time = datetime.now(timezone.utc)
            duration_ms = int((end_time - start_time).total_seconds() * 1000)
            
            return TestResult(
                name=scenario.get("name", "unnamed"),
                passed=True,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            end_time = datetime.now(timezone.utc)
            duration_ms = int((end_time - start_time).total_seconds() * 1000)
            
            # Take screenshot on failure
            screenshot = await self.take_screenshot(f"failure_{scenario.get('name', 'unknown')}")
            
            return TestResult(
                name=scenario.get("name", "unnamed"),
                passed=False,
                duration_ms=duration_ms,
                error=str(e),
                screenshot=screenshot
            )
    
    async def close(self):
        """Clean up browser resources."""
        if self.context:
            # Save trace if enabled
            if self._trace_path:
                await self.context.tracing.stop(path=self._trace_path)
            await self.context.close()
        
        if self.browser:
            await self.browser.close()
        
        if self.playwright:
            await self.playwright.stop()
        
        logger.info("Browser resources cleaned up")
    
    def get_screenshots(self) -> List[str]:
        """Get list of screenshot paths."""
        return self._screenshots.copy()
    
    def set_video_path(self, path: str):
        """Set video recording path."""
        self._video_path = path
    
    def set_trace_path(self, path: str):
        """Set trace recording path."""
        self._trace_path = path


# Convenience function for running tests
async def run_browser_tests(scenarios: List[Dict[str, Any]], 
                           base_url: str = None,
                           headless: bool = True) -> TestReport:
    """
    Run a suite of browser tests.
    
    Args:
        scenarios: List of test scenarios to execute
        base_url: Base URL for navigation
        headless: Run browser in headless mode
    
    Returns:
        TestReport with complete results
    """
    service = PlaywrightService(headless=headless)
    start_time = datetime.now(timezone.utc)
    
    try:
        await service.start()
        await service.create_context(
            viewport={"width": 1920, "height": 1080},
            record_video=True,
            video_path="videos"
        )
        
        if base_url:
            await service.navigate(base_url)
        
        results = []
        for scenario in scenarios:
            result = await service.execute_test_scenario(scenario)
            results.append(result)
        
        # Run accessibility test
        accessibility = await service.run_accessibility_test()
        
        # Run performance test
        performance = await service.run_performance_test()
        
        end_time = datetime.now(timezone.utc)
        execution_time_ms = int((end_time - start_time).total_seconds() * 1000)
        
        # Compile report
        passed_tests = [asdict(r) for r in results if r.passed]
        failed_tests = [asdict(r) for r in results if not r.passed]
        
        browser_version = service.browser.version if service.browser else "unknown"
        
        return TestReport(
            test_name="Browser Test Suite",
            test_type="e2e",
            total_tests=len(results),
            tests_passed=len(passed_tests),
            tests_failed=len(failed_tests),
            passed=len(failed_tests) == 0,
            execution_time_ms=execution_time_ms,
            browser_name=service.browser_name,
            browser_version=browser_version,
            viewport={"width": 1920, "height": 1080},
            screenshots=service.get_screenshots(),
            video_path=service._video_path,
            trace_path=service._trace_path,
            failed_tests=failed_tests,
            passed_tests=passed_tests,
            accessibility_violations=accessibility.get("violations"),
            accessibility_score=accessibility.get("score"),
            performance_metrics=performance
        )
        
    finally:
        await service.close()
