"""
Quality Management API Routes.

Provides endpoints for:
- Quality rating management
- Playwright test results
- Quality dashboard
- Rework requests
"""

import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    Task, TaskStatus, QualityRating, PlaywrightTestResult, Agent, AgentRole,
    InfrastructureStatus,
)
from app.schemas import (
    QualityRatingResponse, PlaywrightTestResultResponse,
    QualityDashboardResponse, ReworkRequest, ValidationRequest,
    QualityMetricsResponse
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/quality", tags=["quality"])


@router.get("/dashboard", response_model=QualityDashboardResponse)
async def get_quality_dashboard(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """Get quality dashboard with metrics across all tasks."""
    
    # Get all quality ratings
    result = await db.execute(
        select(QualityRating)
        .options(selectinload(QualityRating.task))
        .order_by(desc(QualityRating.created_at))
        .limit(limit * 2)  # Get more for filtering
    )
    all_ratings = result.scalars().all()
    
    # Filter to latest rating per task
    latest_ratings = {}
    for rating in all_ratings:
        if rating.task_id not in latest_ratings:
            latest_ratings[rating.task_id] = rating
    
    ratings = list(latest_ratings.values())[:limit]
    
    if not ratings:
        return QualityDashboardResponse(
            total_tasks_evaluated=0,
            average_quality_score=0.0,
            approval_rate=0.0,
            rework_rate=0.0,
            average_rework_cycles=0.0,
            scores_9_10=0,
            scores_7_8=0,
            scores_5_6=0,
            scores_below_5=0,
            recent_ratings=[],
            top_performers=[]
        )
    
    # Calculate metrics
    total = len(ratings)
    avg_score = sum(r.overall_score or 0 for r in ratings) / total
    approved_count = sum(1 for r in ratings if r.approved)
    rework_count = sum(1 for r in ratings if r.rework_required)
    
    # Score distribution
    scores_9_10 = sum(1 for r in ratings if (r.overall_score or 0) >= 9)
    scores_7_8 = sum(1 for r in ratings if 7 <= (r.overall_score or 0) < 9)
    scores_5_6 = sum(1 for r in ratings if 5 <= (r.overall_score or 0) < 7)
    scores_below_5 = sum(1 for r in ratings if (r.overall_score or 0) < 5)
    
    # Average rework cycles
    avg_rework = sum(r.rework_count or 0 for r in ratings) / total
    
    # Convert ratings to response format
    recent_ratings = [
        QualityRatingResponse(
            id=r.id,
            task_id=r.task_id,
            agent_id=r.agent_id,
            overall_score=r.overall_score,
            quality_score=r.quality_score,
            completeness_score=r.completeness_score,
            code_correctness_score=r.code_correctness_score,
            rework_required=r.rework_required,
            rework_reason=r.rework_reason,
            rework_count=r.rework_count,
            approved=r.approved,
            detailed_feedback=r.detailed_feedback,
            created_at=r.created_at.isoformat() if r.created_at else ""
        )
        for r in ratings
    ]
    
    # Calculate agent performance (top performers)
    agent_result = await db.execute(
        select(
            Agent.id,
            Agent.name,
            func.avg(QualityRating.overall_score).label("avg_score"),
            func.count(QualityRating.id).label("rating_count")
        )
        .join(QualityRating, Agent.id == QualityRating.agent_id)
        .group_by(Agent.id, Agent.name)
        .order_by(desc("avg_score"))
        .limit(5)
    )
    
    top_performers = [
        {"agent_id": row.id, "agent_name": row.name, "avg_score": float(row.avg_score) if row.avg_score else 0, "tasks": row.rating_count}
        for row in agent_result.scalars().all()
    ]
    
    return QualityDashboardResponse(
        total_tasks_evaluated=total,
        average_quality_score=round(avg_score, 2),
        approval_rate=round((approved_count / total) * 100, 2),
        rework_rate=round((rework_count / total) * 100, 2),
        average_rework_cycles=round(avg_rework, 2),
        scores_9_10=scores_9_10,
        scores_7_8=scores_7_8,
        scores_5_6=scores_5_6,
        scores_below_5=scores_below_5,
        recent_ratings=recent_ratings,
        top_performers=top_performers
    )


@router.get("/tasks/{task_id}/metrics", response_model=QualityMetricsResponse)
async def get_task_quality_metrics(task_id: int, db: AsyncSession = Depends(get_db)):
    """Get quality metrics for a specific task."""
    
    # Verify task exists
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Get quality ratings for this task
    rating_result = await db.execute(
        select(QualityRating)
        .where(QualityRating.task_id == task_id)
        .order_by(desc(QualityRating.created_at))
    )
    ratings = rating_result.scalars().all()
    
    # Get test results for this task
    test_result = await db.execute(
        select(PlaywrightTestResult)
        .where(PlaywrightTestResult.task_id == task_id)
        .order_by(desc(PlaywrightTestResult.created_at))
    )
    test_results = test_result.scalars().all()
    
    # Get latest rating
    latest_rating = ratings[0] if ratings else None
    
    # Determine overall status
    if latest_rating:
        if latest_rating.approved:
            status = "approved"
        elif latest_rating.rework_required:
            status = "rework_required"
        else:
            status = "pending"
    else:
        status = "pending"
    
    # Convert ratings
    rating_history = [
        QualityRatingResponse(
            id=r.id,
            task_id=r.task_id,
            agent_id=r.agent_id,
            overall_score=r.overall_score,
            quality_score=r.quality_score,
            completeness_score=r.completeness_score,
            code_correctness_score=r.code_correctness_score,
            rework_required=r.rework_required,
            rework_reason=r.rework_reason,
            rework_count=r.rework_count,
            approved=r.approved,
            detailed_feedback=r.detailed_feedback,
            created_at=r.created_at.isoformat() if r.created_at else ""
        )
        for r in ratings
    ]
    
    # Convert test results
    test_results_response = [
        PlaywrightTestResultResponse(
            id=t.id,
            task_id=t.task_id,
            test_name=t.test_name,
            test_type=t.test_type,
            passed=t.passed,
            total_tests=t.total_tests,
            tests_passed=t.tests_passed,
            tests_failed=t.tests_failed,
            execution_time_ms=t.execution_time_ms,
            screenshots=t.screenshots or [],
            video_path=t.video_path,
            accessibility_score=t.accessibility_score,
            performance_metrics=t.performance_metrics,
            created_at=t.created_at.isoformat() if t.created_at else ""
        )
        for t in test_results
    ]
    
    return QualityMetricsResponse(
        task_id=task_id,
        task_title=task.prompt,
        current_score=latest_rating.overall_score if latest_rating else None,
        rating_history=rating_history,
        test_results=test_results_response,
        rework_history=[{"count": r.rework_count, "reason": r.rework_reason} for r in ratings],
        overall_status=status
    )


@router.get("/tasks/{task_id}/ratings", response_model=list[QualityRatingResponse])
async def get_task_quality_ratings(task_id: int, db: AsyncSession = Depends(get_db)):
    """Get all quality ratings for a task."""
    
    result = await db.execute(
        select(QualityRating)
        .where(QualityRating.task_id == task_id)
        .order_by(desc(QualityRating.created_at))
    )
    ratings = result.scalars().all()
    
    return [
        QualityRatingResponse(
            id=r.id,
            task_id=r.task_id,
            agent_id=r.agent_id,
            overall_score=r.overall_score,
            quality_score=r.quality_score,
            completeness_score=r.completeness_score,
            code_correctness_score=r.code_correctness_score,
            rework_required=r.rework_required,
            rework_reason=r.rework_reason,
            rework_count=r.rework_count,
            approved=r.approved,
            detailed_feedback=r.detailed_feedback,
            created_at=r.created_at.isoformat() if r.created_at else ""
        )
        for r in ratings
    ]


@router.get("/tasks/{task_id}/playwright-results", response_model=list[PlaywrightTestResultResponse])
async def get_task_playwright_results(task_id: int, db: AsyncSession = Depends(get_db)):
    """Get Playwright test results for a task."""
    
    result = await db.execute(
        select(PlaywrightTestResult)
        .where(PlaywrightTestResult.task_id == task_id)
        .order_by(desc(PlaywrightTestResult.created_at))
    )
    test_results = result.scalars().all()
    
    return [
        PlaywrightTestResultResponse(
            id=t.id,
            task_id=t.task_id,
            test_name=t.test_name,
            test_type=t.test_type,
            passed=t.passed,
            total_tests=t.total_tests,
            tests_passed=t.tests_passed,
            tests_failed=t.tests_failed,
            execution_time_ms=t.execution_time_ms,
            screenshots=t.screenshots or [],
            video_path=t.video_path,
            accessibility_score=t.accessibility_score,
            performance_metrics=t.performance_metrics,
            created_at=t.created_at.isoformat() if t.created_at else ""
        )
        for t in test_results
    ]


@router.post("/tasks/{task_id}/request-rework")
async def request_rework(
    task_id: int,
    request: ReworkRequest,
    db: AsyncSession = Depends(get_db)
):
    """Manually request rework for a task (admin override)."""
    
    # Verify task exists
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Get latest rating or create new one
    rating_result = await db.execute(
        select(QualityRating)
        .where(QualityRating.task_id == task_id)
        .order_by(desc(QualityRating.created_at))
        .limit(1)
    )
    latest_rating = rating_result.scalar_one_or_none()
    
    if latest_rating:
        latest_rating.rework_required = True
        latest_rating.rework_reason = request.reason
        latest_rating.rework_count = (latest_rating.rework_count or 0) + 1
    else:
        # Create new rating
        new_rating = QualityRating(
            task_id=task_id,
            rework_required=True,
            rework_reason=request.reason,
            rework_count=1,
            overall_score=0.0,
            detailed_feedback=request.reason
        )
        db.add(new_rating)
    
    await db.commit()
    
    logger.info(f"Rework requested for task {task_id}: {request.reason}")
    
    return {
        "status": "success",
        "task_id": task_id,
        "rework_requested": True,
        "priority": request.priority
    }


@router.post("/validate")
async def validate_task_output(
    request: ValidationRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Trigger validation for task output.
    This endpoint would typically be called by the Validator Agent.
    """
    
    # Verify task exists
    task = await db.get(Task, request.task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # In a real implementation, this would trigger the Validator Agent
    # For now, we'll just create a placeholder rating
    
    output_data = request.output_data
    overall_score = output_data.get("overall_score", request.quality_threshold)
    
    rating = QualityRating(
        task_id=request.task_id,
        overall_score=overall_score,
        quality_score=output_data.get("quality_score"),
        completeness_score=output_data.get("completeness_score"),
        code_correctness_score=output_data.get("code_correctness_score"),
        rework_required=overall_score < request.quality_threshold,
        rework_reason=output_data.get("rework_reasons", ["Score below threshold"])[0] if overall_score < request.quality_threshold else None,
        detailed_feedback=output_data.get("detailed_feedback"),
        approved=overall_score >= request.quality_threshold,
        evaluated_output=output_data
    )
    
    db.add(rating)
    await db.commit()
    await db.refresh(rating)
    
    return {
        "status": "success",
        "rating_id": rating.id,
        "overall_score": overall_score,
        "approved": rating.approved,
        "rework_required": rating.rework_required
    }


@router.get("/agents/{agent_id}/performance")
async def get_agent_quality_performance(agent_id: int, db: AsyncSession = Depends(get_db)):
    """Get quality performance metrics for a specific agent."""
    
    # Verify agent exists
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    # Get ratings for this agent
    result = await db.execute(
        select(QualityRating)
        .where(QualityRating.agent_id == agent_id)
        .order_by(desc(QualityRating.created_at))
    )
    ratings = result.scalars().all()
    
    if not ratings:
        return {
            "agent_id": agent_id,
            "agent_name": agent.name,
            "total_evaluations": 0,
            "average_score": 0.0,
            "approval_rate": 0.0,
            "ratings": []
        }
    
    avg_score = sum(r.overall_score or 0 for r in ratings) / len(ratings)
    approved_count = sum(1 for r in ratings if r.approved)
    
    return {
        "agent_id": agent_id,
        "agent_name": agent.name,
        "total_evaluations": len(ratings),
        "average_score": round(avg_score, 2),
        "approval_rate": round((approved_count / len(ratings)) * 100, 2),
        "score_trend": "stable",  # Could calculate trend over time
        "ratings": [
            {
                "task_id": r.task_id,
                "score": r.overall_score,
                "approved": r.approved,
                "date": r.created_at.isoformat() if r.created_at else ""
            }
            for r in ratings[:20]  # Last 20 ratings
        ]
    }


@router.get("/security")
async def get_security_posture(db: AsyncSession = Depends(get_db)):
    """Admin security and reliability posture derived from live platform data."""
    agents_result = await db.execute(select(Agent).where(Agent.is_active == True))
    agents = list(agents_result.scalars().all())
    offline_agents = [agent for agent in agents if agent.infrastructure_status == InfrastructureStatus.OFFLINE]

    failed_tasks_result = await db.execute(
        select(Task)
        .where(Task.status == TaskStatus.FAILED)
        .order_by(desc(Task.created_at))
        .limit(10)
    )
    failed_tasks = list(failed_tasks_result.scalars().all())

    rework_result = await db.execute(
        select(QualityRating)
        .where(QualityRating.rework_required == True)
        .order_by(desc(QualityRating.created_at))
        .limit(10)
    )
    rework_ratings = list(rework_result.scalars().all())

    unapproved_result = await db.execute(
        select(func.count(QualityRating.id))
        .where(QualityRating.approved == False)
    )
    unapproved_count = unapproved_result.scalar() or 0

    tests_result = await db.execute(
        select(PlaywrightTestResult)
        .order_by(desc(PlaywrightTestResult.created_at))
        .limit(20)
    )
    tests = list(tests_result.scalars().all())
    failed_tests = [test for test in tests if not test.passed]

    checks = [
        {
            "key": "agent_availability",
            "label": "Agent availability",
            "status": "fail" if offline_agents and len(offline_agents) == len(agents) else "warn" if offline_agents else "pass",
            "message": f"{len(offline_agents)} of {len(agents)} teammates are offline" if offline_agents else "All active teammates are online",
            "items": [{"id": agent.id, "name": agent.name, "role": agent.role.value} for agent in offline_agents[:8]],
        },
        {
            "key": "failed_tasks",
            "label": "Failed work",
            "status": "fail" if len(failed_tasks) >= 5 else "warn" if failed_tasks else "pass",
            "message": f"{len(failed_tasks)} recent failed task(s) need attention" if failed_tasks else "No failed tasks in the recent window",
            "items": [{"id": task.id, "title": (task.prompt or "")[:120]} for task in failed_tasks[:8]],
        },
        {
            "key": "quality_rework",
            "label": "Quality rework",
            "status": "fail" if len(rework_ratings) >= 5 else "warn" if rework_ratings else "pass",
            "message": f"{len(rework_ratings)} recent deliverable(s) need rework" if rework_ratings else "No rework currently requested",
            "items": [{"id": rating.id, "task_id": rating.task_id, "reason": rating.rework_reason} for rating in rework_ratings[:8]],
        },
        {
            "key": "approval_guard",
            "label": "Approval gate",
            "status": "warn" if unapproved_count else "pass",
            "message": f"{unapproved_count} rating(s) are not approved yet" if unapproved_count else "All reviewed deliverables meet the approval gate",
            "items": [],
        },
        {
            "key": "browser_tests",
            "label": "Browser tests",
            "status": "fail" if len(failed_tests) >= 3 else "warn" if failed_tests else "pass",
            "message": f"{len(failed_tests)} recent browser test run(s) failed" if failed_tests else "No failed browser test runs in the recent window",
            "items": [{"id": test.id, "task_id": test.task_id, "name": test.test_name} for test in failed_tests[:8]],
        },
    ]

    penalties = sum(25 if check["status"] == "fail" else 10 if check["status"] == "warn" else 0 for check in checks)
    score = max(0, 100 - penalties)
    overall = "healthy" if score >= 85 else "attention" if score >= 60 else "critical"

    return {
        "score": score,
        "status": overall,
        "checks": checks,
        "summary": {
            "total_agents": len(agents),
            "offline_agents": len(offline_agents),
            "failed_tasks": len(failed_tasks),
            "rework_requests": len(rework_ratings),
            "unapproved_ratings": unapproved_count,
            "failed_test_runs": len(failed_tests),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
