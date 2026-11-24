"""
UX Designer Agent for Quality-Gated Development Platform.

Designs intuitive CLI and web experiences with focus on:
- User-centered design principles
- Accessibility (WCAG 2.1 AA compliance)
- Visual hierarchy and consistency
- Responsive and adaptive layouts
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

class CLICommand(BaseModel):
    """Definition of a CLI command."""
    name: str = Field(description="Command name (e.g., 'list', 'add', 'delete')")
    aliases: List[str] = Field(default=[], description="Command aliases")
    arguments: List[Dict[str, Any]] = Field(default=[], description="Command arguments")
    options: List[Dict[str, Any]] = Field(default=[], description="Command flags/options")
    description: str = Field(description="What this command does")
    examples: List[str] = Field(default=[], description="Usage examples")


class OutputTemplate(BaseModel):
    """Visual layout template for CLI output."""
    name: str = Field(description="Template name")
    purpose: str = Field(description="When this template is used")
    layout: str = Field(description="ASCII/mockup of the layout")
    colors: Dict[str, str] = Field(default={}, description="Color scheme for elements")
    icons: Dict[str, str] = Field(default={}, description="Icons used in output")


class ColorScheme(BaseModel):
    """Color palette for the application."""
    primary: str = Field(description="Primary brand color (hex)")
    secondary: str = Field(description="Secondary color (hex)")
    accent: str = Field(description="Accent color (hex)")
    success: str = Field(description="Success state color (hex)")
    warning: str = Field(description="Warning state color (hex)")
    error: str = Field(description="Error state color (hex)")
    background: str = Field(description="Background color (hex)")
    text: str = Field(description="Text color (hex)")
    muted: str = Field(description="Muted/subtle text color (hex)")


class UserFlowStep(BaseModel):
    """Step in a user flow diagram."""
    step_number: int
    action: str
    user_intent: str
    system_response: str
    next_step: int | None = None


class UXDesignOutput(BaseModel):
    """Complete UX design specification."""
    # CLI Design
    cli_commands: List[CLICommand] = Field(default=[], description="All CLI commands")
    output_templates: List[OutputTemplate] = Field(default=[], description="Visual layouts")
    
    # Visual Design
    color_scheme: ColorScheme | None = Field(default=None, description="Color palette")
    typography: Dict[str, str] = Field(default={}, description="Font choices")
    
    # User Flows
    user_flows: List[List[UserFlowStep]] = Field(default=[], description="User journey maps")
    
    # Accessibility
    accessibility_score: int = Field(ge=1, le=10, description="WCAG compliance score 1-10")
    accessibility_notes: List[str] = Field(default=[], description="A11y considerations")
    
    # Responsive Design
    breakpoints: Dict[str, int] = Field(default={}, description="Responsive breakpoints (px)")
    
    # Design Rationale
    design_rationale: str = Field(description="Why these design choices were made")
    
    # ASCII Diagrams
    wireframes: Dict[str, str] = Field(default={}, description="ASCII wireframes by view")


# --- UX Designer Services ---

class UXDesignerAgentManager:
    """Manages UX design using LangChain structured outputs."""

    def __init__(self, db_agent: Agent):
        self.agent = db_agent
        # Calculate safe max_tokens for UX design (needs detailed output)
        context_window = db_agent.context_window_tokens or 8192
        ux_max_tokens = min(
            int(context_window * 0.5),
            max(db_agent.max_tokens or 2048, 3072),
            4096
        )
        
        self.llm = ChatOpenAI(
            model=db_agent.model_name or "default-model",
            api_key="EMPTY",
            base_url=f"{db_agent.endpoint}/v1",
            temperature=db_agent.temperature or 0.7,  # Higher temp for creativity
            max_tokens=ux_max_tokens,
            top_p=db_agent.top_p or 0.9,
        )

    async def design_cli_experience(self, task: Task) -> UXDesignOutput:
        """Design complete CLI user experience for a task."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Senior UX Designer specializing in CLI tools and developer experiences.
Your task is to design an intuitive, accessible, and delightful command-line interface.

DESIGN PRINCIPLES:
1. Clarity: Commands should be self-explanatory
2. Consistency: Follow established CLI conventions (git, npm, docker)
3. Feedback: Provide clear, actionable output
4. Accessibility: Support colorblind users, screen readers
5. Efficiency: Minimize keystrokes for common operations

OUTPUT REQUIREMENTS:
- Define all CLI commands with arguments and options
- Create visual output templates (ASCII mockups)
- Specify color scheme with hex codes
- Map user flows for key scenarios
- Include accessibility considerations
- Provide design rationale

ACCESSIBILITY STANDARDS (WCAG 2.1 AA):
- Color contrast ratio ≥ 4.5:1 for normal text
- Don't rely on color alone to convey information
- Support high contrast mode
- Ensure keyboard navigability (for TUI)"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

Design a complete CLI user experience that addresses all requirements.
Include commands, output formats, colors, and user flows.""")
        ])

        structured_llm = self.llm.with_structured_output(UXDesignOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str
        })
        
        logger.info(f"UX Design completed for task {task.id}")
        return result

    async def design_web_experience(self, task: Task) -> UXDesignOutput:
        """Design web UI experience for a task (e.g., e-commerce profile page)."""
        
        checklist_str = "\n".join([f"- {item}" for item in task.checklist_items or []])
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Senior UX Designer specializing in web applications and e-commerce.
Your task is to design an intuitive, accessible, and conversion-optimized web interface.

DESIGN PRINCIPLES:
1. User-Centered: Design for user goals and mental models
2. Responsive: Mobile-first, adaptive layouts
3. Accessible: WCAG 2.1 AA compliance minimum
4. Performant: Fast loading, smooth interactions
5. Consistent: Follow platform conventions (Material Design, HIG)

OUTPUT REQUIREMENTS:
- Component hierarchy and layout
- Visual design (colors, typography, spacing)
- Interaction patterns and states
- Responsive breakpoints
- Accessibility considerations
- User flow diagrams

RESPONSIVE BREAKPOINTS:
- Mobile: 320px - 767px
- Tablet: 768px - 1023px
- Desktop: 1024px+

ACCESSIBILITY CHECKLIST:
- Semantic HTML structure
- ARIA labels where needed
- Focus indicators
- Keyboard navigation
- Screen reader compatibility
- Color contrast ≥ 4.5:1"""),
            ("human", """Task: {task_title}
Prompt: {task_prompt}

Requirements Checklist:
{checklist}

Design a complete web user experience that addresses all requirements.
Include layouts, components, interactions, and responsive behavior.""")
        ])

        structured_llm = self.llm.with_structured_output(UXDesignOutput)
        chain = prompt | structured_llm

        result = await chain.ainvoke({
            "task_title": task.title,
            "task_prompt": task.prompt,
            "checklist": checklist_str
        })
        
        logger.info(f"Web UX Design completed for task {task.id}")
        return result

    async def critique_own_design(self, design: UXDesignOutput) -> Dict[str, Any]:
        """Self-critique for iterative improvement."""
        
        critique_prompt = ChatPromptTemplate.from_messages([
            ("system", "You are critically reviewing a UX design. Identify weaknesses and improvements."),
            ("human", """Review this UX design and identify:
1. Missing edge cases (empty states, errors, loading)
2. Accessibility gaps
3. Usability issues
4. Inconsistencies
5. Improvement suggestions

Design:
{design}

Provide specific, actionable feedback.""")
        ])
        
        llm = self.llm
        chain = critique_prompt | llm
        
        result = await chain.ainvoke({"design": design.model_dump_json()})
        
        return {
            "critique": result.content,
            "improvements_needed": []  # Can be parsed from critique
        }
