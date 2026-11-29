
# ADR-0002: LangGraph for Multi-Agent Orchestration

- **Status:** Accepted, subject to implementation validation
- **Decision date:** 2026-11-25
- **Decision owner:** Project engineering
- **Scope:** Analytical workflow orchestration

---

## 1. Context

The project requires an orchestration layer capable of coordinating a series of specialized analytical operations.

A typical business investigation may require:

1. Interpreting a business question.
2. Planning analytical tasks.
3. Retrieving database schema and business definitions.
4. Generating SQL.
5. Validating SQL independently.
6. Executing approved queries.
7. Verifying numerical results.
8. Interpreting analytical findings.
9. Producing visualizations.
10. Returning an evidence-backed response.

These operations have different responsibilities and failure modes.

The orchestration layer must support:

- Shared workflow state.
- Explicit execution order.
- Conditional routing.
- Bounded retry and recovery paths.
- Human approval and workflow resumption.
- Checkpointing and persistence.
- Unit and integration testing of individual workflow nodes.
- Inspection of intermediate execution results.

The workflow must combine deterministic application operations with selected LLM-driven operations.

It must not depend on unrestricted agent-to-agent conversations to determine every execution step.

## 2. Decision

Select **LangGraph's Python Graph API using StateGraph** as the primary workflow orchestration framework.

The initial architecture will use a supervisor-controlled graph with typed shared state.

The graph will contain specialized nodes for:

- Planning.
- Schema and business research.
- SQL generation.
- SQL validation and execution services.
- Analytical interpretation.
- Verification.
- Visualization preparation.

The supervisor will coordinate workflow transitions using explicit graph edges and conditional routing.

Where a decision can be made deterministically, Python logic will control the transition instead of introducing another LLM call.

Specialized analytical nodes may share the same locally hosted language model. We will not create separate model instances for every agent.

## 3. Alternatives Considered

### Alternative A: Custom Python orchestration

A custom Python orchestrator could coordinate functions through ordinary function calls and explicit control flow.

Advantages:

- Minimal framework dependency.
- Direct control over execution.
- Straightforward unit testing for simple workflows.
- Small conceptual overhead.

Disadvantages:

- We would need to implement workflow state management ourselves.
- Checkpointing and resumability would require additional engineering.
- Human approval and workflow interruption would need custom infrastructure.
- Graph inspection and workflow execution management would become our responsibility.

Decision: Not selected as the primary orchestration framework.

Deterministic Python functions will still implement business logic, security controls and supporting services inside individual graph nodes.

### Alternative B: CrewAI

CrewAI provides role-based agents, task delegation and structured Flows.

Its Flow capabilities include:

- Shared workflow state.
- Conditional execution.
- Branching and loops.
- Persistence.
- Human feedback.

Advantages:

- Convenient role-based agent definitions.
- Built-in collaboration abstractions.
- Structured workflow capabilities.
- Useful for quickly assembling agent teams.

Disadvantages for this project:

- Its Crew and Flow abstractions are not necessary for the core analytical execution model.
- We prefer explicit ownership of every workflow state transition and security-sensitive boundary.
- Introducing another agent abstraction would add learning and implementation overhead.

Decision: Considered a capable alternative but not selected.

This decision does not imply that CrewAI lacks the functionality required by our workflow.

### Alternative C: Microsoft AutoGen

AutoGen provides conversational multi-agent coordination and directed graph workflows through AgentChat GraphFlow.

Advantages:

- Multi-agent communication.
- Agent team abstractions.
- Sequential and parallel workflow execution.
- Conditional transitions and graph-based orchestration.

Disadvantages for this project:

- Its conversation-oriented model is not our primary coordination requirement.
- The official GraphFlow documentation currently labels the feature experimental.
- We prefer a workflow runtime centered on explicit shared state and checkpointed execution.

Decision: Not selected for the initial implementation.

The framework can be reconsidered if our requirements change substantially.

### Alternative D: LangChain Agent abstraction alone

LangChain provides higher-level model, tool and agent abstractions.

Advantages:

- Convenient model integration.
- Tool-binding abstractions.
- Higher-level agent construction.

Disadvantages for this project:

- A high-level agent loop alone is not sufficient to express our complete analytical workflow and security boundaries.
- We need explicit control over execution transitions, retries, verification and approval.

Decision: Do not use a high-level LangChain agent loop as the primary workflow orchestrator.

LangChain integrations may still be introduced where they provide concrete value for model or tool integration.

## 4. Technical Rationale

LangGraph directly models workflows using:

- Shared state.
- Nodes.
- Fixed and conditional edges.
- Cycles.
- Checkpointing.
- Human-in-the-loop interrupts.

These capabilities align with the analytical workflow without requiring us to build a separate orchestration runtime.

The distinction between deterministic and LLM-driven work is particularly important.

For example:

- The planner may use an LLM to decompose a business question.
- Python calculates reporting-period boundaries.
- The research node retrieves schema metadata.
- The SQL agent proposes a query.
- Python and SQLGlot validate the query.
- PostgreSQL enforces database permissions.
- The analyst interprets verified query results.

LangGraph coordinates the execution of these operations. It does not replace their underlying implementation.

## 5. Proposed Workflow State

The initial graph will use a typed shared-state definition.

Potential state fields include:

- request_id
- user_question
- investigation_plan
- reporting_period
- retrieved_schema
- business_definitions
- generated_sql
- sql_validation_result
- query_execution_metadata
- query_results
- verification_findings
- chart_specifications
- workflow_status
- errors
- retry_count

State should contain structured application data rather than unnecessarily preformatted prompts.

Each node should update only the state fields for which it is responsible.

Sensitive connection credentials must never be stored in graph state.

## 6. Routing and Recovery

Workflow transitions will be explicit.

Examples:

- Invalid user request → clarification or rejection.
- Missing schema information → schema research.
- Invalid SQL → bounded correction or rejection.
- SQL security violation → hard rejection.
- Database failure → classified error handling.
- Verification failure → additional analysis or controlled failure.
- Approval required → pause and wait for human input.
- Approved execution → continue to analytical verification.

Retries must be bounded.

A security rejection must never be treated as an ordinary SQL-generation error that can be bypassed through repeated model attempts.

Graph execution must also have an explicit recursion or execution limit.

## 7. Persistence and Human Approval

LangGraph checkpointing will support preserving workflow state.

Initial implementation policy:

- In-memory checkpointing may be used for isolated development tests.
- Database-backed checkpointing will be evaluated after PostgreSQL is operational.
- Human approval will use graph interruption and explicit resumption.
- Each workflow thread will have a stable identifier.

Long-term memory across unrelated requests is outside the initial scope.

Checkpoint persistence and long-term application memory are separate concerns and will be evaluated independently.

## 8. Resource Considerations

The target development hardware has 8 GB unified memory.

Therefore:

- One local model will be loaded at a time.
- Agent nodes will reuse the same model integration.
- Inference will be sequential initially.
- Parallel graph execution will be introduced only where it provides a measurable benefit.
- The system will avoid unnecessary concurrent model requests.
- Workflow state will contain only necessary information.
- Retry and execution limits will prevent runaway workflows.

## 9. Consequences

### Positive consequences

- Explicit and inspectable workflow execution.
- Shared state between analytical operations.
- Conditional routing and bounded recovery.
- Support for human approval.
- Checkpoint-based workflow resumption.
- Testable individual nodes.
- Separation between deterministic operations and LLM reasoning.

### Negative consequences

- Additional graph-design complexity.
- More explicit state-schema management.
- Learning requirements associated with graph execution.
- Potential overhead from checkpointing.
- Need to carefully manage node boundaries and state updates.

### Engineering responses

- Begin with a small graph.
- Add nodes only when their responsibilities are distinct.
- Keep deterministic application services independent of LangGraph.
- Test nodes separately from full workflow execution.
- Introduce subgraphs only when workflow complexity justifies them.
- Measure latency and resource usage before introducing parallel execution.

## 10. Dependency and Integration Policy

LangGraph is the selected orchestration framework.

It does not require the entire LangChain framework.

Model-provider integrations will be evaluated separately. We will retain a clear application-level model interface so that orchestration logic is not unnecessarily coupled to one model provider.

Application dependencies will be added only when their implementation milestones require them.

No LangGraph dependency has been declared installed or verified merely by accepting this decision.

## 11. Validation Criteria

The decision will be validated through implementation tests covering:

1. Typed state initialization and updates.
2. Correct node execution.
3. Correct conditional routing.
4. SQL validation failure routing.
5. Bounded retry behavior.
6. Workflow error handling.
7. Human approval interruption.
8. Workflow resumption.
9. Checkpoint persistence.
10. End-to-end analytical task execution.
11. Local inference latency and memory consumption.

The workflow must be reproducible under the project's local hardware and zero-cost constraints.

## 12. Review Conditions

Reconsider this decision if:

- LangGraph introduces an unacceptable maintenance or compatibility burden.
- Required workflow behavior cannot be reliably implemented.
- A different orchestration framework demonstrates a material measured advantage.
- Hardware or application requirements change substantially.

Any change must be documented with its rationale, alternatives, consequences and supporting test evidence.

---

## 13. References

The following official documentation was consulted:

1. LangGraph overview:
   https://docs.langchain.com/oss/python/langgraph/overview

2. LangGraph Graph API:
   https://docs.langchain.com/oss/python/langgraph/graph-api

3. LangGraph persistence:
   https://docs.langchain.com/oss/python/langgraph/persistence

4. LangGraph human-in-the-loop interrupts:
   https://docs.langchain.com/oss/python/langgraph/interrupts

5. CrewAI Flows:
   https://docs.crewai.com/en/concepts/flows

6. CrewAI collaboration:
   https://docs.crewai.com/en/concepts/collaboration

7. Microsoft AutoGen GraphFlow:
   https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/graph-flow.html

---

**Decision:** Use LangGraph StateGraph as the primary multi-agent workflow orchestrator.

**Evidence status:** Framework selection supported by documentation and architecture requirements. Actual implementation and integration testing remain pending.

**Document version:** 0.1
