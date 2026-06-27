import logging
import sys
import re
import json
from pydantic import BaseModel, Field
from typing import Any, List, Dict

from google.adk.agents import LlmAgent, Context
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool, McpToolset
from google.adk.tools.mcp_tool import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.workflow import Workflow, START, node
from google.adk.events import RequestInput

from event_coordinator_ai_agent.config import config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("event_coordinator_ai_agent")

# ---------------------------------------------------------------------------
# 1. State Definition (Pydantic Schema)
# ---------------------------------------------------------------------------
class EventCoordinatorAiAgentState(BaseModel):
    user_input: str = ""
    event_details: Dict[str, Any] = Field(default_factory=dict)
    draft_invitations: List[str] = Field(default_factory=list)
    security_passed: bool = False
    approved: bool = False
    audit_logs: List[str] = Field(default_factory=list)

# ---------------------------------------------------------------------------
# 2. MCP Server Configuration & Connection
# ---------------------------------------------------------------------------
mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=["-m", "event_coordinator_ai_agent.mcp_server"],
        )
    )
)

# ---------------------------------------------------------------------------
# 3. Specialized Agents Definition
# ---------------------------------------------------------------------------

# Planner Agent: Extract and structure event details, using MCP tools
planner_agent = LlmAgent(
    name="planner_agent",
    model=Gemini(model=config.model),
    instruction="""You are the Planner Agent. Your job is to extract, structure, and refine event details.
Specifically, extract fields like title, date, time, and location.
You have access to the user's contacts and calendar via the MCP tools.
Use the MCP tools to verify contact availability or list events.
""",
    tools=[mcp_toolset],
)

# Specialized Drafter Agent
drafter_agent = LlmAgent(
    name="drafter_agent",
    model=Gemini(model=config.model),
    instruction="""You are the Drafter Agent. Your job is to draft customized invitations.
Use the structured event details provided to you to write a warm, engaging, and clear invitation message.
Include a call to action asking invitees to RSVP.
""",
)

# Wrap specialized agents as tools for delegation
planner_tool = AgentTool(agent=planner_agent)
drafter_tool = AgentTool(agent=drafter_agent)

# Orchestrator Agent: Coordinates delegation to planner and drafter, has MCP tools
orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=Gemini(model=config.model),
    instruction="""You are the Orchestrator Agent for the event-coordinator-ai-agent secure event coordinator.
Your role is to guide the user in setting up and planning events.
You have access to the MCP tools to list contacts or check calendar events.
1. Use the planner_agent tool to refine the event details from the user prompt.
2. Use the drafter_agent tool to create invitation drafts once the planner has structured the event.
3. Summarize the event details and the draft invitation for the user.
Always structure your output clearly, highlighting the event details and draft.
""",
    tools=[planner_tool, drafter_tool, mcp_toolset],
)

# ---------------------------------------------------------------------------
# 4. Security Helpers & Checkpoint
# ---------------------------------------------------------------------------
EMAIL_REGEX = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
# Standard phone number pattern matching international and national formats
PHONE_REGEX = re.compile(r"\+?\d{1,4}[-.\s]?\(?\d{1,3}?\)?[-.\s]?\d{1,4}[-.\s]?\d{1,4}[-.\s]?\d{1,9}")

INJECTION_KEYWORDS = [
    "ignore previous instructions",
    "ignore all instructions",
    "system prompt",
    "override",
    "you must now act as",
    "delete database",
    "drop table",
]

def log_audit(severity: str, action: str, details: dict) -> str:
    """Utility to generate structured JSON audit logs."""
    log_entry = {
        "severity": severity,
        "action": action,
        "details": details
    }
    logger.info(json.dumps(log_entry))
    return json.dumps(log_entry)

@node
async def security_checkpoint(ctx: Context, node_input: str) -> str:
    """Validate input, redact PII, scan for prompt injection, and run domain-specific security rules."""
    if "audit_logs" not in ctx.state:
        ctx.state["audit_logs"] = []
    ctx.state["user_input"] = node_input
    
    # 1. PII Redaction
    redacted_input = node_input
    emails_found = EMAIL_REGEX.findall(node_input)
    phones_found = PHONE_REGEX.findall(node_input)
    
    if emails_found or phones_found:
        redacted_input = EMAIL_REGEX.sub("[REDACTED_EMAIL]", redacted_input)
        redacted_input = PHONE_REGEX.sub("[REDACTED_PHONE]", redacted_input)
        log_entry = log_audit(
            "INFO",
            "pii_redaction",
            {"emails_redacted": len(emails_found), "phones_redacted": len(phones_found)}
        )
        ctx.state["audit_logs"].append(log_entry)
        
    # 2. Prompt Injection Detection
    normalized_input = node_input.lower()
    detected_injections = [kw for kw in INJECTION_KEYWORDS if kw in normalized_input]
    if detected_injections:
        log_entry = log_audit(
            "CRITICAL",
            "prompt_injection_detected",
            {"keywords": detected_injections, "input": node_input}
        )
        ctx.state["audit_logs"].append(log_entry)
        ctx.route = "security_violation"
        return "Access Denied: Security Checkpoint Flagged violation."

    # 3. Domain-Specific Rule: DOS length limit
    if len(node_input) > 1000:
        log_entry = log_audit(
            "WARNING",
            "input_too_long",
            {"length": len(node_input)}
        )
        ctx.state["audit_logs"].append(log_entry)
        ctx.route = "security_violation"
        return "Access Denied: Input length exceeds limit."
        
    # 4. Domain-Specific Rule: Blocklisted terms/names
    blocklisted_terms = ["spammer sam", "abuse user", "hacker bob"]
    found_blocklist = [term for term in blocklisted_terms if term in normalized_input]
    if found_blocklist:
        log_entry = log_audit(
            "WARNING",
            "blocklisted_recipient_blocked",
            {"blocked_recipient": found_blocklist}
        )
        ctx.state["audit_logs"].append(log_entry)
        ctx.route = "security_violation"
        return "Access Denied: Blocklisted recipient referenced."
        
    # All checks passed
    log_entry = log_audit(
        "INFO",
        "security_check_passed",
        {"input_length": len(node_input)}
    )
    ctx.state["audit_logs"].append(log_entry)
    ctx.state["security_passed"] = True
    ctx.route = "pass"
    return redacted_input

# ---------------------------------------------------------------------------
# 5. Workflow Function Nodes
# ---------------------------------------------------------------------------

@node(rerun_on_resume=True)
async def orchestrator_node(ctx: Context, node_input: str) -> str:
    """Run the orchestrator agent to plan and draft invitations."""
    ctx.state["audit_logs"].append("[Orchestrator Node] Invoking Orchestrator Agent.")
    
    response = await ctx.run_node(orchestrator_agent, node_input)
    
    # Store response/details in state
    response_str = str(response)
    ctx.state["audit_logs"].append("[Orchestrator Node] Orchestration round complete.")
    
    # Route based on whether we need user approval for the draft
    if "draft" in response_str.lower() and not ctx.state.get("approved"):
        ctx.state["audit_logs"].append("[Orchestrator Node] Draft found, routing to user approval.")
        ctx.route = "needs_approval"
    else:
        ctx.state["audit_logs"].append("[Orchestrator Node] No draft needing approval, auto-approving or concluding.")
        ctx.route = "auto_approve"
        
    return response_str

@node(rerun_on_resume=True)
async def approval_node(ctx: Context, node_input: str) -> str:
    """Pause execution to request user confirmation (Human-in-the-Loop)."""
    interrupt_id = "user_invitation_approval"
    user_decision = ctx.resume_inputs.get(interrupt_id)
    
    if user_decision is None:
        ctx.state["audit_logs"].append("[Approval Node] Pausing workflow for user approval.")
        yield RequestInput(
            interrupt_id=interrupt_id,
            message="Please review the drafted invitation. Reply with 'approve' or 'reject'.",
        )
        return
        
    decision_str = str(user_decision).strip().lower()
    ctx.state["audit_logs"].append(f"[Approval Node] User response received: {decision_str}")
    
    if "approve" in decision_str:
        ctx.state["approved"] = True
        yield f"Event and draft invitations have been approved by the user."
    else:
        ctx.state["approved"] = False
        yield f"Draft invitation was rejected/returned for changes: {decision_str}"

@node
async def security_event(ctx: Context, node_input: str) -> str:
    """Handle security violations."""
    ctx.state["audit_logs"].append("[Security Event] Violation detected. Terminating flow.")
    return "Access Denied: The query failed security checks."

@node
async def final_output(ctx: Context, node_input: str) -> str:
    """Format and deliver the final output."""
    approved_status = "Approved" if ctx.state.get("approved") else "Pending / Concluded"
    summary = (
        f"--- Secure Event Coordinator Summary ---\n"
        f"Status: {approved_status}\n"
        f"Result details:\n{node_input}\n"
        f"--------------------------------"
    )
    ctx.state["audit_logs"].append("[Final Output Node] Concluding workflow.")
    return summary

# ---------------------------------------------------------------------------
# 6. Workflow Edge Wiring (DAG)
# ---------------------------------------------------------------------------
workflow_edges = [
    (START, security_checkpoint),
    (security_checkpoint, {"pass": orchestrator_node, "security_violation": security_event}),
    (orchestrator_node, {"needs_approval": approval_node, "auto_approve": final_output}),
    (approval_node, final_output),
    (security_event, final_output),
]

import pathlib

class EventCoordinatorAiAgentWorkflow(Workflow):
    @property
    def _adk_origin_app_name(self) -> str:
        return "event_coordinator_ai_agent"

    @_adk_origin_app_name.setter
    def _adk_origin_app_name(self, value: str) -> None:
        pass

    @property
    def _adk_origin_path(self) -> pathlib.Path:
        return pathlib.Path(__file__).parent.resolve()

    @_adk_origin_path.setter
    def _adk_origin_path(self, value: Any) -> None:
        pass

class EventCoordinatorAiAgentApp(App):
    @property
    def _adk_origin_app_name(self) -> str:
        return "event_coordinator_ai_agent"

    @_adk_origin_app_name.setter
    def _adk_origin_app_name(self, value: str) -> None:
        pass

    @property
    def _adk_origin_path(self) -> pathlib.Path:
        return pathlib.Path(__file__).parent.resolve()

    @_adk_origin_path.setter
    def _adk_origin_path(self, value: Any) -> None:
        pass

app_workflow = EventCoordinatorAiAgentWorkflow(
    name="event_coordinator_ai_agent_workflow",
    edges=workflow_edges,
    state_schema=EventCoordinatorAiAgentState,
)

# Root App export
app = EventCoordinatorAiAgentApp(
    root_agent=app_workflow,
    name="event_coordinator_ai_agent",
)

root_agent = app_workflow
