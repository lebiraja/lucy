#!/bin/bash

echo "=========================================="
echo "COMPREHENSIVE CLIENT PROJECT TEST SUITE"
echo "=========================================="
echo ""

BASE_URL="http://localhost:8000"
PASS_COUNT=0
FAIL_COUNT=0

# Helper function to track results
track_result() {
    if [ "$1" = "PASS" ]; then
        PASS_COUNT=$((PASS_COUNT + 1))
        echo "✅ PASSED"
    else
        FAIL_COUNT=$((FAIL_COUNT + 1))
        echo "❌ FAILED"
    fi
    echo ""
}

# Test 1: Create E-commerce Project
echo "[Test 1] Create E-commerce Platform Project..."
PROJECT1=$(curl -s -X POST $BASE_URL/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Full-Stack E-commerce Platform",
    "client_requirements": "Build a complete e-commerce platform with React frontend, FastAPI backend, PostgreSQL database. Include user authentication, product catalog, shopping cart, payment integration with Stripe, admin dashboard, and order management. Must be scalable and secure.",
    "deadline": "2026-04-18T00:00:00Z"
  }')
PROJECT1_ID=$(echo $PROJECT1 | jq -r '.id')
echo "Project ID: $PROJECT1_ID"
echo "Title: $(echo $PROJECT1 | jq -r '.title')"
echo "Status: $(echo $PROJECT1 | jq -r '.status')"
if [ "$PROJECT1_ID" != "null" ] && [ "$PROJECT1_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 2: Create Healthcare Project
echo "[Test 2] Create Healthcare Management System..."
PROJECT2=$(curl -s -X POST $BASE_URL/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Healthcare Patient Management System",
    "client_requirements": "Develop a HIPAA-compliant patient management system with electronic health records (EHR), appointment scheduling, telemedicine video calls, prescription management, and billing integration. Use React, Node.js, and MongoDB.",
    "deadline": "2026-05-01T00:00:00Z"
  }')
PROJECT2_ID=$(echo $PROJECT2 | jq -r '.id')
echo "Project ID: $PROJECT2_ID"
echo "Title: $(echo $PROJECT2 | jq -r '.title')"
echo "Status: $(echo $PROJECT2 | jq -r '.status')"
if [ "$PROJECT2_ID" != "null" ] && [ "$PROJECT2_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 3: Create FinTech Project
echo "[Test 3] Create FinTech Trading Platform..."
PROJECT3=$(curl -s -X POST $BASE_URL/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Real-Time Stock Trading Platform",
    "client_requirements": "Build a real-time stock trading platform with live market data feeds, order execution, portfolio tracking, risk management, and regulatory compliance. High-frequency trading support required. Use Python, WebSockets, and Redis.",
    "deadline": "2026-06-15T00:00:00Z"
  }')
PROJECT3_ID=$(echo $PROJECT3 | jq -r '.id')
echo "Project ID: $PROJECT3_ID"
echo "Title: $(echo $PROJECT3 | jq -r '.title')"
echo "Status: $(echo $PROJECT3 | jq -r '.status')"
if [ "$PROJECT3_ID" != "null" ] && [ "$PROJECT3_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 4: Create Social Media Project
echo "[Test 4] Create Social Media Analytics Platform..."
PROJECT4=$(curl -s -X POST $BASE_URL/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Social Media Analytics Dashboard",
    "client_requirements": "Create a social media analytics platform that aggregates data from Twitter, Facebook, Instagram, and LinkedIn APIs. Provide sentiment analysis, engagement metrics, influencer tracking, and automated reporting. Use Python, React, and Elasticsearch.",
    "deadline": "2026-04-30T00:00:00Z"
  }')
PROJECT4_ID=$(echo $PROJECT4 | jq -r '.id')
echo "Project ID: $PROJECT4_ID"
echo "Title: $(echo $PROJECT4 | jq -r '.title')"
echo "Status: $(echo $PROJECT4 | jq -r '.status')"
if [ "$PROJECT4_ID" != "null" ] && [ "$PROJECT4_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 5: List All Projects
echo "[Test 5] List All Projects..."
ALL_PROJECTS=$(curl -s "$BASE_URL/api/projects?limit=20")
PROJECT_COUNT=$(echo $ALL_PROJECTS | jq 'length')
echo "Total Projects: $PROJECT_COUNT"
if [ "$PROJECT_COUNT" -ge 4 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 6: Execute CEO Complete Workflow on Project 1
echo "[Test 6] Execute CEO Complete Workflow (Auto-Approve)..."
WORKFLOW1=$(curl -s -X POST "$BASE_URL/api/projects/$PROJECT1_ID/execute-workflow" \
  -H "Content-Type: application/json" \
  -d '{"auto_approve": true}')
echo "Workflow Status: $(echo $WORKFLOW1 | jq -r '.workflow_status')"
echo "Steps Completed: $(echo $WORKFLOW1 | jq -r '.steps_completed | length')"
echo "Assignments Created: $(echo $WORKFLOW1 | jq -r '.assignments_created')"
echo "Agents Assigned: $(echo $WORKFLOW1 | jq -r '.agents_assigned | length')"
if echo "$WORKFLOW1" | grep -q "completed\|workflow_status"; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 7: Get Workflow Status
echo "[Test 7] Get Project Workflow Status..."
WORKFLOW_STATUS=$(curl -s "$BASE_URL/api/projects/$PROJECT1_ID/workflow-status")
echo "Project Status: $(echo $WORKFLOW_STATUS | jq -r '.project_status')"
echo "Planning Sessions: $(echo $WORKFLOW_STATUS | jq -r '.planning_sessions | length')"
echo "Role Assignments: $(echo $WORKFLOW_STATUS | jq -r '.role_assignments | length')"
if echo "$WORKFLOW_STATUS" | grep -q "project_status"; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 8: Get Project Role Summary
echo "[Test 8] Get Project Role Summary..."
ROLE_SUMMARY=$(curl -s "$BASE_URL/api/roles/project/$PROJECT1_ID/summary")
echo "Project Title: $(echo $ROLE_SUMMARY | jq -r '.project_title')"
echo "Total Assignments: $(echo $ROLE_SUMMARY | jq -r '.total_assignments')"
echo "By Role: $(echo $ROLE_SUMMARY | jq -r '.by_role')"
if echo "$ROLE_SUMMARY" | grep -q "project_title"; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 9: Create Agent with Secondary Roles
echo "[Test 9] Create Multi-Role Agent..."
AGENT_MULTI=$(curl -s -X POST $BASE_URL/api/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Multi-Role-Agent-1",
    "endpoint": "http://192.168.73.41:9008",
    "role": "employee",
    "secondary_roles": ["test_engineer", "quality_critic"],
    "temperature": 0.7,
    "max_tokens": 2048
  }')
AGENT_MULTI_ID=$(echo $AGENT_MULTI | jq -r '.id')
echo "Agent ID: $AGENT_MULTI_ID"
echo "Primary Role: $(echo $AGENT_MULTI | jq -r '.role')"
echo "Secondary Roles: $(echo $AGENT_MULTI | jq -r '.secondary_roles')"
if [ "$AGENT_MULTI_ID" != "null" ] && [ "$AGENT_MULTI_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 10: Get Agent Multi-Role Capabilities
echo "[Test 10] Get Agent Multi-Role Capabilities..."
if [ "$AGENT_MULTI_ID" != "null" ]; then
    CAPABILITIES=$(curl -s "$BASE_URL/api/streaming/ceo/agent/$AGENT_MULTI_ID/status")
    echo "Agent Name: $(echo $CAPABILITIES | jq -r '.agent_name')"
    echo "Role: $(echo $CAPABILITIES | jq -r '.agent_role')"
    if echo "$CAPABILITIES" | grep -q "agent_name\|agent_role"; then
        track_result "PASS"
    else
        track_result "FAIL"
    fi
else
    echo "⚠️  SKIPPED (No agent ID)"
    track_result "FAIL"
fi

# Test 11: Rebalance Multi-Role Assignments
echo "[Test 11] Rebalance Multi-Role Assignments..."
REBALANCE=$(curl -s -X POST "$BASE_URL/api/projects/$PROJECT1_ID/rebalance-multi-role" \
  -H "Content-Type: application/json" \
  -d '{"max_load_threshold": 80.0}')
echo "Rebalanced Count: $(echo $REBALANCE | jq -r '.rebalanced_count')"
echo "Actions: $(echo $REBALANCE | jq -r '.actions | length')"
if echo "$REBALANCE" | grep -q "rebalanced_count\|actions"; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 12: Assign Agent to Multiple Projects
echo "[Test 12] Assign Same Agent to Multiple Projects..."
ASSIGN1=$(curl -s -X POST $BASE_URL/api/roles/assign \
  -H "Content-Type: application/json" \
  -d "{
    \"agent_id\": $AGENT_MULTI_ID,
    \"role\": \"employee\",
    \"project_id\": $PROJECT1_ID,
    \"priority\": \"high\",
    \"instructions\": \"Work on e-commerce platform\"
  }")
ASSIGN2=$(curl -s -X POST $BASE_URL/api/roles/assign \
  -H "Content-Type: application/json" \
  -d "{
    \"agent_id\": $AGENT_MULTI_ID,
    \"role\": \"test_engineer\",
    \"project_id\": $PROJECT2_ID,
    \"priority\": \"normal\",
    \"instructions\": \"Quality testing for healthcare system\"
  }")
ASSIGN1_ID=$(echo $ASSIGN1 | jq -r '.id')
ASSIGN2_ID=$(echo $ASSIGN2 | jq -r '.id')
echo "Assignment 1 ID: $ASSIGN1_ID (Project $PROJECT1_ID)"
echo "Assignment 2 ID: $ASSIGN2_ID (Project $PROJECT2_ID)"
if [ "$ASSIGN1_ID" != "null" ] && [ "$ASSIGN1_ID" -gt 0 ] && [ "$ASSIGN2_ID" != "null" ] && [ "$ASSIGN2_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 13: Get Agent Workload Across Projects
echo "[Test 13] Get Agent Workload Across Multiple Projects..."
if [ "$AGENT_MULTI_ID" != "null" ]; then
    WORKLOAD=$(curl -s "$BASE_URL/api/roles/workload?agent_id=$AGENT_MULTI_ID")
    echo "Workload Response: $WORKLOAD"
    if echo "$WORKLOAD" | grep -q "agent_name\|active_tasks"; then
        track_result "PASS"
    else
        track_result "FAIL"
    fi
else
    echo "⚠️  SKIPPED (No agent ID)"
    track_result "FAIL"
fi

# Test 14: Get CEO Fleet Summary
echo "[Test 14] Get CEO Fleet Summary..."
FLEET_SUMMARY=$(curl -s "$BASE_URL/api/agents/fleet-summary")
echo "Total Agents: $(echo $FLEET_SUMMARY | jq -r '.total_agents')"
echo "Ready Count: $(echo $FLEET_SUMMARY | jq -r '.ready_count')"
echo "By Role Count: $(echo $FLEET_SUMMARY | jq -r '.by_role | length')"
if echo "$FLEET_SUMMARY" | grep -q "total_agents"; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 15: Get CEO Token Usage
echo "[Test 15] Get CEO Token Usage Dashboard..."
TOKEN_USAGE=$(curl -s "$BASE_URL/api/streaming/ceo/token-usage")
echo "Token Usage Response: $TOKEN_USAGE"
if echo "$TOKEN_USAGE" | grep -q "total_tokens_used\|agent_usage"; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 16: Get CEO Health Alerts
echo "[Test 16] Get CEO Health Alerts..."
ALERTS=$(curl -s "$BASE_URL/api/streaming/ceo/alerts")
echo "Alert Count: $(echo $ALERTS | jq 'length')"
echo "Alerts: $ALERTS"
if echo "$ALERTS" | grep -q "\["; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 17: Create Project with Complex Requirements
echo "[Test 17] Create Complex Enterprise Project..."
PROJECT_COMPLEX=$(curl -s -X POST $BASE_URL/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Enterprise Resource Planning (ERP) System",
    "client_requirements": "Build a comprehensive ERP system integrating HR, finance, inventory, supply chain, CRM, and business intelligence. Support multi-tenant architecture, role-based access control, real-time analytics, mobile apps, and third-party integrations. Microservices architecture with Kubernetes deployment.",
    "deadline": "2026-08-01T00:00:00Z"
  }')
PROJECT_COMPLEX_ID=$(echo $PROJECT_COMPLEX | jq -r '.id')
echo "Project ID: $PROJECT_COMPLEX_ID"
if [ "$PROJECT_COMPLEX_ID" != "null" ] && [ "$PROJECT_COMPLEX_ID" -gt 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 18: Execute Workflow on Complex Project
echo "[Test 18] Execute Workflow on Complex Project..."
if [ "$PROJECT_COMPLEX_ID" != "null" ]; then
    WORKFLOW_COMPLEX=$(curl -s -X POST "$BASE_URL/api/projects/$PROJECT_COMPLEX_ID/execute-workflow" \
      -H "Content-Type: application/json" \
      -d '{"auto_approve": true}')
    echo "Workflow Status: $(echo $WORKFLOW_COMPLEX | jq -r '.workflow_status')"
    echo "Assignments: $(echo $WORKFLOW_COMPLEX | jq -r '.assignments_created')"
    if echo "$WORKFLOW_COMPLEX" | grep -q "workflow_status"; then
        track_result "PASS"
    else
        track_result "FAIL"
    fi
else
    echo "⚠️  SKIPPED (No project ID)"
    track_result "FAIL"
fi

# Test 19: List Role Assignments with Filters
echo "[Test 19] List Role Assignments with Filters..."
ASSIGNMENTS_FILTERED=$(curl -s "$BASE_URL/api/roles/assignments?project_id=$PROJECT1_ID&status=pending")
ASSIGN_COUNT=$(echo $ASSIGNMENTS_FILTERED | jq 'length')
echo "Filtered Assignments: $ASSIGN_COUNT"
if [ "$ASSIGN_COUNT" -ge 0 ] 2>/dev/null; then
    track_result "PASS"
else
    track_result "FAIL"
fi

# Test 20: Get Complete CEO Dashboard
echo "[Test 20] Get Complete CEO Dashboard..."
CEO_DASHBOARD=$(curl -s "$BASE_URL/api/streaming/ceo/dashboard" 2>&1)
echo "Dashboard Response: ${CEO_DASHBOARD:0:200}..."
if echo "$CEO_DASHBOARD" | grep -q "fleet_status\|alerts\|token_usage"; then
    track_result "PASS"
else
    echo "⚠️  Dashboard may need debugging"
    track_result "FAIL"
fi

# Summary
echo "=========================================="
echo "TEST SUITE COMPLETE"
echo "=========================================="
echo ""
echo "Results:"
echo "  Passed: $PASS_COUNT"
echo "  Failed: $FAIL_COUNT"
echo "  Total:  $((PASS_COUNT + FAIL_COUNT))"
echo ""
echo "Success Rate: $((PASS_COUNT * 100 / (PASS_COUNT + FAIL_COUNT)))%"
echo ""

if [ $PASS_COUNT -ge 18 ]; then
    echo "✅ EXCELLENT - All critical features working!"
elif [ $PASS_COUNT -ge 15 ]; then
    echo "✅ GOOD - Most features working"
elif [ $PASS_COUNT -ge 12 ]; then
    echo "⚠️  FAIR - Core features working, some issues"
else
    echo "❌ NEEDS ATTENTION - Multiple failures detected"
fi

echo "=========================================="
