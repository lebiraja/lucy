# 🐳 Docker Deployment Guide - Quality-Gated Platform

## Quick Start

### 1. Build and Start All Services

```bash
# Build and start backend, frontend, db, redis
docker compose up --build -d

# View logs
docker compose logs -f backend
```

### 2. Run Quality Platform Tests

```bash
# Using the test script
./scripts/docker-test.sh

# Or directly with docker compose
docker compose --profile test run --rm test
```

### 3. Access Services

| Service | URL | Description |
|---------|-----|-------------|
| Frontend | http://localhost:3010 | React admin panel |
| Backend API | http://localhost:8000 | FastAPI backend |
| API Docs | http://localhost:8000/docs | Swagger UI |
| PostgreSQL | localhost:5433 | Database |
| Redis | localhost:6379 | Cache |

---

## Docker Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Docker Network                          │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │   Frontend   │  │   Backend    │  │    Test      │     │
│  │   (Nginx)    │  │  (FastAPI)   │  │   Runner     │     │
│  │   :3010      │  │   :8000      │  │              │     │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘     │
│         │                 │                 │              │
│         └─────────────────┼─────────────────┘              │
│                           │                                │
│              ┌────────────┴────────────┐                   │
│              │                         │                   │
│       ┌──────▼───────┐         ┌──────▼───────┐           │
│       │  PostgreSQL  │         │    Redis     │           │
│       │    :5432     │         │    :6379     │           │
│       └──────────────┘         └──────────────┘           │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Docker Compose Services

### Backend Service

The backend service includes:
- **Python 3.12** runtime
- **Playwright** with Chromium browser
- **All quality management agents**
- **API endpoints** for quality management

```yaml
backend:
  build: ./backend
  ports:
    - "8000:8000"
  volumes:
    - ./backend:/app
    - playwright-artifacts:/app/screenshots
  environment:
    - QUALITY_THRESHOLD=7.0
    - MAX_REWORK_CYCLES=3
```

### Test Service

The test service runs quality platform tests:

```yaml
test:
  build: ./backend
  profiles:
    - test
  command: pytest tests/test_quality_platform.py -v
```

### Volumes

| Volume | Purpose |
|--------|---------|
| `lucy_pgdata` | PostgreSQL data persistence |
| `lucy_redis_data` | Redis data persistence |
| `playwright-artifacts` | Screenshots from tests |
| `playwright-videos` | Video recordings from tests |
| `playwright-traces` | Trace files for debugging |

---

## Running Tests

### Option 1: Test Script (Recommended)

```bash
# Run all tests
./scripts/docker-test.sh

# Run specific test
./scripts/docker-test.sh test-specific test_playwright_service

# Clean up test artifacts
./scripts/docker-test.sh clean
```

### Option 2: Docker Compose Direct

```bash
# Run all tests
docker compose --profile test run --rm test

# Run specific test
docker compose --profile test run --rm test \
  pytest tests/test_quality_platform.py::test_playwright_service -v

# Run with coverage
docker compose --profile test run --rm test \
  pytest tests/ --cov=app --cov-report=html
```

### Option 3: Inside Running Container

```bash
# Start backend
docker compose up -d backend

# Execute tests in running container
docker compose exec backend \
  pytest tests/test_quality_platform.py -v

# Or run Python test directly
docker compose exec backend \
  python3 tests/test_quality_platform.py
```

---

## Environment Variables

### Quality Management Settings

| Variable | Default | Description |
|----------|---------|-------------|
| `QUALITY_THRESHOLD` | 7.0 | Minimum score for approval |
| `MAX_REWORK_CYCLES` | 3 | Maximum rework attempts |
| `PLAYWRIGHT_HEADLESS` | true | Run browser in headless mode |
| `PLAYWRIGHT_BROWSER` | chromium | Browser to use |

### Agent Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_REQUEST_TIMEOUT` | 120 | Timeout for LLM requests |
| `DEFAULT_TEMPERATURE` | 0.7 | Default LLM temperature |
| `DEFAULT_MAX_TOKENS` | 2048 | Default max tokens |

---

## Viewing Test Artifacts

### Screenshots

Screenshots are stored in Docker volume and can be accessed:

```bash
# View screenshot volume
docker volume ls | grep playwright

# Copy screenshots to host
docker run --rm -v playwright-artifacts:/source -v $(pwd)/screenshots:/dest \
  alpine cp -r /source/* /dest/
```

### Logs

```bash
# Backend logs
docker compose logs -f backend

# Test logs
docker compose logs test

# All services
docker compose logs -f
```

---

## Building for Production

### Optimize Image Size

The Dockerfile uses a multi-stage approach to minimize size:

```dockerfile
# Install only necessary dependencies
RUN apt-get install -y --no-install-recommends \
    # Playwright dependencies only
    libnss3 libnspr4 libatk1.0-0 ... \
    && rm -rf /var/lib/apt/lists/*

# Install only Chromium (not all browsers)
RUN playwright install chromium
RUN playwright install-deps chromium
```

### Production Build

```bash
# Build production image
docker compose -f docker-compose.prod.yml build

# Start production services
docker compose -f docker-compose.prod.yml up -d
```

---

## Troubleshooting

### Playwright Browser Issues

```bash
# Reinstall browsers in container
docker compose run --rm backend playwright install chromium

# Check browser installation
docker compose run --rm backend playwright install-deps chromium
```

### Database Connection Issues

```bash
# Check database health
docker compose ps db

# View database logs
docker compose logs db

# Reset database
docker compose down -v lucy_pgdata
docker compose up -d db
```

### Test Failures

```bash
# Run tests with more verbosity
docker compose --profile test run --rm test \
  pytest tests/test_quality_platform.py -vvv --tb=long

# Run tests with screenshot on failure
docker compose --profile test run --rm test \
  pytest tests/ --screenshot=on
```

### Volume Permissions

```bash
# Fix volume permissions
docker volume rm playwright-artifacts
docker volume create playwright-artifacts
```

---

## Resource Usage

### Image Sizes

| Image | Size |
|-------|------|
| Backend (with Playwright) | ~1.2 GB |
| Frontend (Nginx) | ~50 MB |
| PostgreSQL 16 | ~400 MB |
| Redis 7 | ~40 MB |

### Memory Requirements

- **Minimum**: 4 GB RAM
- **Recommended**: 8 GB RAM
- **Playwright tests**: Additional 512 MB

### CPU Requirements

- **Minimum**: 2 cores
- **Recommended**: 4+ cores

---

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Quality Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_USER: lucy
          POSTGRES_PASSWORD: lucy_secret
          POSTGRES_DB: lucy_db
        ports:
          - 5432:5432
      redis:
        image: redis:7-alpine
        ports:
          - 6379:6379
    
    steps:
      - uses: actions/checkout@v4
      
      - name: Build and test
        run: |
          docker compose build test
          docker compose --profile test run --rm test
```

### GitLab CI Example

```yaml
stages:
  - test

quality-tests:
  stage: test
  image: docker:24
  services:
    - docker:24-dind
  script:
    - docker compose build test
    - docker compose --profile test run --rm test
  artifacts:
    reports:
      junit: tests/results.xml
```

---

## Commands Reference

### Start Services

```bash
# Start all services
docker compose up -d

# Start specific service
docker compose up -d backend

# Start with logs
docker compose up -d && docker compose logs -f
```

### Stop Services

```bash
# Stop all services
docker compose down

# Stop and remove volumes
docker compose down -v

# Stop specific service
docker compose stop backend
```

### View Status

```bash
# List running services
docker compose ps

# View resource usage
docker stats

# View service health
docker compose ps --format json
```

### Execute Commands

```bash
# Run command in backend
docker compose exec backend python3 -c "print('Hello')"

# Run shell in backend
docker compose exec backend bash

# Run migrations
docker compose exec backend alembic upgrade head
```

---

## Next Steps

1. **Start the platform**: `docker compose up -d`
2. **Run tests**: `./scripts/docker-test.sh`
3. **Register agents**: See `QUALITY_GATED_PLATFORM.md`
4. **Create tasks**: Use API or frontend
5. **Monitor quality**: Access `/api/quality/dashboard`

For more information, see:
- `QUALITY_GATED_PLATFORM.md` - Platform documentation
- `INSTALLATION_TEST_REPORT.md` - Test results
- `README.md` - General overview
