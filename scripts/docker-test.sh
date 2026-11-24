#!/bin/bash
# Docker-based test runner for Quality-Gated Platform
# Usage: ./scripts/docker-test.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "============================================================"
echo "Quality-Gated Platform - Docker Test Runner"
echo "============================================================"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if Docker is running
if ! command -v docker &> /dev/null; then
    echo -e "${RED}Error: Docker is not installed or not running${NC}"
    exit 1
fi

# Check if docker-compose is available
if command -v docker-compose &> /dev/null; then
    COMPOSE_CMD="docker-compose"
elif docker compose version &> /dev/null; then
    COMPOSE_CMD="docker compose"
else
    echo -e "${RED}Error: docker-compose is not available${NC}"
    exit 1
fi

echo "Using: $COMPOSE_CMD"
echo ""

# Function to run tests
run_tests() {
    echo -e "${YELLOW}Building test container...${NC}"
    $COMPOSE_CMD build test
    
    echo ""
    echo -e "${YELLOW}Starting dependencies (db, redis)...${NC}"
    $COMPOSE_CMD up -d db redis
    
    # Wait for services to be healthy
    echo -e "${YELLOW}Waiting for services to be ready...${NC}"
    sleep 5
    
    echo ""
    echo -e "${YELLOW}Running quality platform tests...${NC}"
    echo "============================================================"
    
    $COMPOSE_CMD run --rm test
    
    TEST_EXIT_CODE=$?
    
    echo ""
    echo "============================================================"
    
    # Cleanup
    echo -e "${YELLOW}Stopping services...${NC}"
    $COMPOSE_CMD down
    
    if [ $TEST_EXIT_CODE -eq 0 ]; then
        echo ""
        echo -e "${GREEN}✅ All tests passed!${NC}"
    else
        echo ""
        echo -e "${RED}❌ Some tests failed${NC}"
    fi
    
    return $TEST_EXIT_CODE
}

# Function to run specific test
run_specific_test() {
    TEST_NAME=$1
    
    echo -e "${YELLOW}Running specific test: $TEST_NAME${NC}"
    
    $COMPOSE_CMD run --rm test pytest tests/test_quality_platform.py::$TEST_NAME -v
    
    return $?
}

# Function to show help
show_help() {
    echo "Usage: $0 [command] [options]"
    echo ""
    echo "Commands:"
    echo "  test              Run all quality platform tests (default)"
    echo "  test-specific     Run a specific test (requires test name)"
    echo "  build             Build test container only"
    echo "  clean             Remove test artifacts and volumes"
    echo "  help              Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 test"
    echo "  $0 test-specific test_playwright_service"
    echo "  $0 build"
    echo "  $0 clean"
    echo ""
}

# Function to clean up
clean_up() {
    echo -e "${YELLOW}Removing test containers and volumes...${NC}"
    $COMPOSE_CMD down -v
    $COMPOSE_CMD rm -f
    
    echo -e "${YELLOW}Removing test artifacts...${NC}"
    rm -rf "$PROJECT_ROOT/backend/screenshots"
    rm -rf "$PROJECT_ROOT/backend/videos"
    rm -rf "$PROJECT_ROOT/backend/traces"
    
    echo -e "${GREEN}Cleanup complete${NC}"
}

# Main command handler
case "${1:-test}" in
    test)
        run_tests
        ;;
    test-specific)
        if [ -z "$2" ]; then
            echo -e "${RED}Error: Test name required${NC}"
            echo "Usage: $0 test-specific <test_name>"
            exit 1
        fi
        run_specific_test "$2"
        ;;
    build)
        echo -e "${YELLOW}Building test container...${NC}"
        $COMPOSE_CMD build test
        echo -e "${GREEN}Build complete${NC}"
        ;;
    clean)
        clean_up
        ;;
    help|--help|-h)
        show_help
        ;;
    *)
        echo -e "${RED}Unknown command: $1${NC}"
        show_help
        exit 1
        ;;
esac
