"""
Architect Agent for Quality-Gated Development Platform.

Designs scalable, maintainable technical architectures with focus on:
- Clean architecture and separation of concerns
- Performance and scalability
- Security best practices
- Extensibility and plugin architecture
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

class FileStructure(BaseModel):
    """File/directory structure definition."""
    name: str = Field(description="File or directory name")
    type: str = Field(description="file or directory")
    purpose: str = Field(default="", description="Purpose of this file/directory")
    children: List["FileStructure"] = Field(default=[], description="Nested structure for directories")


class Dependency(BaseModel):
    """Package/library dependency."""
    name: str = Field(description="Package name")
    version: str = Field(description="Version or version range")
    purpose: str = Field(description="Why this dependency is needed")
    category: str = Field(default="core", description="core, dev, optional")


class DataModel(BaseModel):
    """Data model/schema definition."""
    name: str = Field(description="Model class name")
    purpose: str = Field(description="What this model represents")
    fields: List[Dict[str, Any]] = Field(default=[], description="Model fields with types")
    relationships: List[Dict[str, Any]] = Field(default=[], description="Model relationships")
    validations: List[str] = Field(default=[], description="Validation rules")


class APISpecification(BaseModel):
    """API function/method specification."""
    name: str = Field(description="Function/method name")
    signature: str = Field(description="Full function signature")
    parameters: List[Dict[str, Any]] = Field(default=[], description="Parameters with types")
    return_type: str = Field(description="Return type")
    description: str = Field(description="What this function does")
    errors: List[str] = Field(default=[], description="Possible errors/exceptions")


class ComponentDefinition(BaseModel):
    """Software component definition."""
    name: str = Field(description="Component name")
    responsibility: str = Field(description="Single responsibility")
    interfaces: List[str] = Field(default=[], description="Public interfaces/APIs")
    dependencies: List[str] = Field(default=[], description="Internal dependencies")
    external_dependencies: List[str] = Field(default=[], description="External libraries")


class ArchitectureOutput(BaseModel):
    """Complete technical architecture specification."""
    # High-Level Design
    architecture_pattern: str = Field(description="Pattern: MVC, Clean, Hexagonal, etc.")
    architecture_diagram: str = Field(description="ASCII diagram of architecture")
    
    # File Structure
    file_structure: List[FileStructure] = Field(default=[], description="Project file tree")
    
    # Dependencies
    dependencies: List[Dependency] = Field(default=[], description="Required packages")
    
    # Data Models
    data_models: List[DataModel] = Field(default=[], description="Domain models")
    
    # API Design
    api_specification: List[APISpecification] = Field(default=[], description="Function signatures")
    
    # Components
    components: List[ComponentDefinition] = Field(default=[], description="System components")
    
    # Design Patterns
    design_patterns: List[Dict[str, str]] = Field(default=[], description="Patterns used")
    
    # Scalability
    scalability_notes: str = Field(description="How this scales with load")
    performance_considerations: List[str] = Field(default=[], description="Performance optimizations")
    
    # Security
    security_considerations: List[str] = Field(default=[], description="Security measures")
    
    # Extension Points
    extension_points: List[Dict[str, str]] = Field(default=[], description="Plugin/extension architecture")
    
    # Testing Strategy
    testing_strategy: Dict[str, Any] = Field(default={}, description="Testing approach")
    
    # Implementation Phases
    implementation_phases: List[Dict[str, Any]] = Field(default=[], description="Phased rollout plan")


# --- Architect Services ---

class ArchitectAgentManager:
    """Manages technical architecture design using LangChain structured outputs."""

    def __init__(self, db_agent: Agent):
        self.agent = db_agent
        # Calculate safe max_tokens for architecture (needs detailed output)
        context_window = db_agent.context_window_tokens or 8192
        arch_max_tokens = min(
            int(context_window * 0.5),
            max(db_agent.max_tokens or 2048, 4096),
            4096
        )
        
        self.llm = ChatOpenAI(
            model=db_agent.model_name or "default-model",
            api_key="EMPTY",
            base_url=f"{db_agent.endpoint}/v1",
            temperature=db_agent.temperature or 0.3,  # Lower temp for precision
            max_tokens=arch_max_tokens,
            top_p=db_agent.top_p or 0.9,
        )

    async def design_architecture(self, task: Task, ux_design: Dict[str, Any] | None = None) -> ArchitectureOutput:
        """Design complete technical architecture for a task."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        ux_context = json.dumps(ux_design) if ux_design else "No UX design provided"
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Principal Software Architect with 15+ years of experience.
Your task is to design a scalable, maintainable, and secure technical architecture.

ARCHITECTURE PRINCIPLES:
1. Single Responsibility: Each component has one job
2. Separation of Concerns: Clear boundaries between layers
3. Dependency Injection: Loose coupling, high cohesion
4. SOLID Principles: Maintainable object-oriented design
5. Clean Architecture: Business logic independent of frameworks

DESIGN REQUIREMENTS:
- Define clear file/folder structure
- Specify all dependencies with versions
- Design data models with relationships
- Document API signatures
- Identify components and their responsibilities
- Plan for scalability and performance
- Address security concerns
- Define extension points for future growth

SCALABILITY CONSIDERATIONS:
- Horizontal scaling capability
- Caching strategies
- Database optimization
- Async processing where appropriate

SECURITY BEST PRACTICES:
- Input validation
- Authentication/authorization
- Data encryption
- Rate limiting
- Audit logging

TESTING STRATEGY:
- Unit tests for business logic
- Integration tests for APIs
- E2E tests for critical paths
- Performance benchmarks"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

UX Design Context:
{ux_context}

Design a complete technical architecture that implements the requirements.
Include file structure, dependencies, models, APIs, and components.""")
        ])

        structured_llm = self.llm.with_structured_output(ArchitectureOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str,
            "ux_context": ux_context
        })
        
        logger.info(f"Architecture design completed for task {task.id}")
        return result

    async def design_cli_architecture(self, task: Task) -> ArchitectureOutput:
        """Specialized architecture for CLI applications."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Principal Software Architect specializing in CLI tools.
Design a CLI application architecture using best practices.

CLI ARCHITECTURE PATTERNS:
- Command Pattern for action encapsulation
- Strategy Pattern for different output formats
- Observer Pattern for progress updates
- Factory Pattern for command creation

RECOMMENDED STACK:
- click or typer for CLI framework
- rich for terminal output
- pydantic for settings/validation
- httpx for API calls
- sqlalchemy for database

FILE STRUCTURE:
```
project/
├── cli/
│   ├── __init__.py
│   ├── main.py          # Entry point
│   ├── commands/        # Command modules
│   ├── output/          # Formatters
│   └── config.py        # Configuration
├── core/
│   ├── __init__.py
│   ├── services/        # Business logic
│   ├── models/          # Data models
│   └── exceptions.py    # Custom exceptions
├── tests/
└── pyproject.toml
```

Focus on:
- Command discovery and registration
- Configuration management
- Error handling and user feedback
- Plugin architecture for extensibility"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

Design a CLI application architecture with proper command structure, 
configuration management, and extensibility.""")
        ])

        structured_llm = self.llm.with_structured_output(ArchitectureOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str
        })
        
        logger.info(f"CLI Architecture design completed for task {task.id}")
        return result

    async def design_ecommerce_architecture(self, task: Task) -> ArchitectureOutput:
        """Specialized architecture for e-commerce features."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Principal Software Architect specializing in e-commerce platforms.
Design a scalable e-commerce architecture.

ECOMMERCE ARCHITECTURE PATTERNS:
- Microservices for domain separation
- Event Sourcing for order tracking
- CQRS for read/write optimization
- Circuit Breaker for resilience

RECOMMENDED STACK:
- React/Next.js for frontend
- FastAPI/Node.js for backend
- PostgreSQL for primary database
- Redis for caching/sessions
- Stripe/PayPal for payments

KEY COMPONENTS:
- User Service (auth, profiles)
- Product Service (catalog, inventory)
- Order Service (orders, fulfillment)
- Payment Service (transactions)
- Notification Service (emails, SMS)

SECURITY REQUIREMENTS:
- PCI DSS compliance for payments
- GDPR compliance for user data
- Rate limiting and DDoS protection
- Input validation and sanitization

SCALABILITY:
- CDN for static assets
- Database read replicas
- Horizontal pod scaling
- Message queues for async processing"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

Design an e-commerce architecture with proper separation of concerns,
payment security, and scalability.""")
        ])

        structured_llm = self.llm.with_structured_output(ArchitectureOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str
        })
        
        logger.info(f"E-commerce Architecture design completed for task {task.id}")
        return result

    async def review_architecture(self, architecture: ArchitectureOutput) -> Dict[str, Any]:
        """Self-review architecture for potential issues."""
        
        review_prompt = ChatPromptTemplate.from_messages([
            ("system", "You are reviewing a technical architecture. Identify potential issues."),
            ("human", """Review this architecture and identify:
1. Architectural anti-patterns
2. Scalability bottlenecks
3. Security vulnerabilities
4. Missing error handling
5. Over-engineering or under-engineering
6. Better alternatives

Architecture:
{architecture}

Provide specific, actionable feedback.""")
        ])
        
        chain = review_prompt | self.llm
        result = await chain.ainvoke({"architecture": architecture.model_dump_json()})
        
        return {
            "review": result.content,
            "issues_found": [],
            "recommendations": []
        }
