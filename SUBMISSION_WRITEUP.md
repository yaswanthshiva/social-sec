# event-coordinator-ai-agent — Submission Writeup

## Problem Statement
Coordinating social gatherings, dinners, or birthday celebrations is a tedious and manual chore. It requires cross-referencing contact availability, checking calendars, formatting details, and writing individual invitations. While standard chat assistants can write messages, they lack connection to local systems (contacts/calendars) and do not follow structured workflows. `event-coordinator-ai-agent` solves this by acting as a secure event coordinator that securely accesses contact books, schedules events on the user's calendar, drafts custom invitations, and pauses for user confirmation before final execution.

---

## Solution Architecture

```mermaid
graph TD
    START[User Prompt] --> SC[Security Checkpoint]
    SC -- "pass" --> ON[Orchestrator Node]
    SC -- "security_violation" --> SE[Security Event]
    
    subgraph Multi-Agent System
        ON --> OA[Orchestrator Agent]
        OA -- "AgentTool" --> PA[Planner Agent]
        OA -- "AgentTool" --> DA[Drafter Agent]
    end
    
    subgraph MCP Server
        PA -- "Stdio Transport" --> MCP[EventCoordinatorAiAgentMCP Server]
        OA -- "Stdio Transport" --> MCP
        MCP -- "Tools" --> L_CONT[list_contacts]
        MCP -- "Tools" --> L_CAL[list_calendar_events]
        MCP -- "Tools" --> A_CAL[add_calendar_event]
    end

    ON -- "needs_approval" --> AP[Approval Node / RequestInput ✋]
    ON -- "auto_approve" --> FO[Final Output]
    AP --> FO
    SE --> FO
```

---

## Concepts Used

1. **ADK Workflow Graph API**: Implemented in [agent.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/agent.py#L112-L177) to define the execution path.
2. **LlmAgent**: Defines individual agents with tailored instructions for specialized jobs:
   - `planner_agent` in [agent.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/agent.py#L31-L41)
   - `drafter_agent` in [agent.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/agent.py#L44-L52)
   - `orchestrator_agent` in [agent.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/agent.py#L59-L72)
3. **AgentTool**: Packages sub-agents (`planner_agent`, `drafter_agent`) as tools for the Orchestrator to delegate tasks to, defined in [agent.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/agent.py#L55-L56).
4. **MCP Server (FastMCP)**: A background server in [mcp_server.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/mcp_server.py) providing `list_contacts`, `list_calendar_events`, and `add_calendar_event` to the agents via stdio transport.
5. **Security Checkpoint**: The entry node `security_checkpoint` in [agent.py](file:///c:/Users/YASWANTH/Documents/adk-workspace/event_coordinator_ai_agent/agent.py#L77-L110) that scrubs PII, blocks prompt injections, enforces content size limits, and checks recipient blocklists.
6. **Agents CLI & Scaffold**: Set up using `agents-cli scaffold create` and configured with pinned dependencies in [pyproject.toml](file:///c:/Users/YASWANTH/Documents/adk-workspace/pyproject.toml).

---

## Security Design

1. **PII Scrubbing**: Before processing queries, the `security_checkpoint` detects and redacts emails and phone numbers (using regexes) to prevent leakages to external LLM endpoints.
2. **Prompt Injection Prevention**: Uses a static dictionary scanner to block common injection keywords (e.g. "ignore previous instructions") and immediately routes matching traffic to a safe terminal state (`security_event`).
3. **Structured Audit Log**: Every security evaluation creates a structured JSON log containing the audit metadata (severity: INFO/WARNING/CRITICAL, action, details) which is saved in the workflow `audit_logs` state for compliance tracking.
4. **Domain Rule Recipient Check**: Prevents sending invitations or planning meetings with individuals on a recipient blocklist (e.g., "Spammer Sam") to block harassment and spam.

---

## MCP Server Design

Exposes three tools via stdio transport:
* **`list_contacts`**: Provides the agents with mock contact details (names, emails, phones) so the planner can associate users with their actual addresses.
* **`list_calendar_events`**: Enables checking event slots and verifying calendar density.
* **`add_calendar_event`**: Persists scheduled events into a local data file (`calendar.json`), demonstrating write operations via the agent.

---

## HITL Flow (Human-in-the-Loop)

Pausing and requesting approval is critical when sending communications or making calendar commitments.
In `approval_node`, if a draft invitation is produced, the workflow yields a `RequestInput` payload to the playground. Execution is suspended until the user reviews the draft and provides approval (e.g. "approve"). This guarantees that no automated or hallucinated invitation is ever scheduled or finalized without human consent.

---

## Demo Walkthrough

1. **Successful Run**: The user inputs a request to coordinate a party. The security node redacts phone/email PII, the orchestrator retrieves contacts and structures event details, the drafter creates an invite, and the playground displays an interactive HITL approval form. The user clicks approve and the flow concludes.
2. **Abuse Block**: If the input references blocklisted user "Spammer Sam", the security checkpoint intercepts it and blocks execution.
3. **Prompt Injection Block**: If an injection is attempted, the checkpoint flags it, records a CRITICAL security event, and blocks any agent invocation.

---

## Impact / Value Statement

`event-coordinator-ai-agent` demonstrates how secure event coordination workflows can be fully automated while remaining completely secure and compliant. By connecting multi-agent systems with local context (MCP) and enforcing strict gateways (Security Checkpoints, HITL Approvals), it sets a blueprint for secure personal automation that respects user privacy and system integrity.
