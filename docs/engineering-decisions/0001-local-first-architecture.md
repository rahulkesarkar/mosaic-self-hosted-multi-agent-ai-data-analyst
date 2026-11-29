
# ADR-0001: Local-First Architecture and Zero-Cost Constraint

- **Status:** Accepted
- **Decision date:** 2026-11-25
- **Decision owner:** Project engineering
- **Scope:** Development and initial demonstration

## 1. Context

The project is designed as a self-hosted, multi-agent AI data analyst that demonstrates practical AI/ML engineering capabilities through an end-to-end implementation.

The development environment has the following constraints:

- Apple Silicon MacBook Air.
- ARM64 architecture.
- 8 GB unified memory.
- macOS 26.3.
- Strict INR 0 budget.
- No paid APIs or cloud infrastructure.

The system must demonstrate local model inference, agent orchestration, RAG, Text-to-SQL, database integration, security, testing, evaluation and observability.

The architecture must therefore balance technical capability against actual hardware and financial constraints.

## 2. Decision

Adopt a local-first architecture for development, testing and the initial demonstration.

The initial deployment will use:

- Ollama for local language-model inference.
- Python for application and agent logic.
- FastAPI for the API layer.
- LangGraph for agent orchestration.
- PostgreSQL for structured data and persistence.
- pgvector for semantic retrieval.
- Locally executed tests and evaluation.
- Docker-based database infrastructure, subject to resource validation.

Application services and model inference will initially run natively on macOS where practical.

Only the services that benefit from containerization will run in containers.

No paid cloud services, paid model APIs or external inference providers will be used.

## 3. Alternatives Considered

### Alternative A: Managed cloud LLM APIs

Examples include hosted commercial language-model providers.

Advantages:
- Access to larger models.
- Potentially stronger reasoning and SQL generation.
- Reduced local inference resource requirements.

Disadvantages:
- Potential API usage charges.
- Dependence on external services.
- Network availability requirements.
- External transmission of business questions and database context.

Decision: Rejected under the current zero-cost and local-first constraints.

### Alternative B: Fully cloud-hosted infrastructure

Advantages:
- Easier access to scalable compute.
- Managed database and infrastructure services.
- Potentially simpler public deployment.

Disadvantages:
- Infrastructure costs or resource limits.
- External operational dependencies.
- Additional security and deployment complexity.

Decision: Rejected for the initial implementation.

### Alternative C: Fully local execution

Advantages:
- No paid inference or infrastructure.
- Reproducible local development.
- Better control over data and execution.
- Demonstrable self-hosted AI engineering.

Disadvantages:
- Limited available memory and compute.
- Smaller local model selection.
- Additional responsibility for infrastructure management.
- Slower inference for complex tasks.

Decision: Selected.

## 4. Rationale

Local execution is the only option considered that satisfies the current financial and infrastructure constraints while allowing the project to demonstrate the intended engineering capabilities.

A smaller local model may not match the reasoning capabilities of a large hosted model. This limitation will be handled through:

- Deterministic application logic.
- Explicit workflow orchestration.
- Structured model outputs.
- SQL validation independent of the LLM.
- Database-enforced permissions.
- Automated evaluation.
- Bounded retries and controlled error handling.

We will not rely on a model's intelligence as a substitute for software engineering controls.

## 5. Consequences

### Positive consequences

- No paid model inference.
- No paid cloud infrastructure.
- Local reproducibility.
- Greater control over analytical data.
- Clear demonstration of self-hosted AI engineering.

### Negative consequences

- Smaller model capacity.
- Limited parallel inference.
- Memory constraints.
- More demanding local infrastructure management.
- Some production-oriented integrations may need to be prepared rather than deployed.

### Engineering responses

- Load one language model at a time.
- Keep model context sizes conservative.
- Run inference sequentially initially.
- Limit background containers.
- Benchmark memory usage and inference latency.
- Avoid unnecessary infrastructure services.
- Separate model reasoning from deterministic controls.

## 6. Deployment and Cloud Policy

The initial application will be developed and demonstrated locally.

AWS architecture, deployment configurations and infrastructure templates may be prepared for future demonstration, but no AWS resources will be provisioned under the current budget.

No cloud deployment or hosted service will be described as implemented unless it has actually been deployed and tested.

Langfuse integration will be evaluated against the local resource constraints. Local structured tracing will provide the initial observability baseline.

## 7. Validation Criteria

This decision remains valid while the following criteria are satisfied:

1. The system runs on the target Apple Silicon environment.
2. The model can perform the required tasks within acceptable measured resource limits.
3. PostgreSQL and pgvector operate within available memory.
4. The application can complete its analytical workflow locally.
5. No paid external API or infrastructure is required.
6. The development environment is reproducible from repository instructions.

Resource usage, failure rates and inference performance must be measured rather than assumed.

## 8. Review Conditions

Revisit this decision only if:

- Hardware constraints change.
- The project budget changes explicitly.
- Local model evaluation shows that required functionality cannot be achieved.
- A measurable technical requirement cannot reasonably be satisfied locally.

Any revision must document the reason, alternatives and consequences.

---

**Decision:** Adopt local-first execution under a strict zero-cost constraint.

**Evidence status:** Initial environment and model smoke tests completed. Full-system validation remains pending.
