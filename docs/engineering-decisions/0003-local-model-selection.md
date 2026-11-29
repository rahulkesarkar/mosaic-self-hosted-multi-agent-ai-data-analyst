
# ADR-0003: Local Language Model Selection and Inference Strategy

- **Status:** Accepted for initial implementation; evaluation gate remains open
- **Decision date:** 2026-11-25
- **Decision owner:** Project engineering
- **Scope:** Local language-model inference and integration

---

## 1. Context

The project requires a language model capable of supporting several analytical operations:

- Business-question interpretation.
- Analytical task planning.
- Text-to-SQL generation.
- Structured output generation.
- Native tool selection.
- Tool-result interpretation.
- Evidence-backed analytical explanations.

The target development hardware is an Apple Silicon MacBook Air with 8 GB unified memory.

The project also has a strict INR 0 budget.

Paid hosted inference APIs and cloud model services are excluded.

The selected model must balance:

1. SQL-generation quality.
2. Structured-output reliability.
3. Tool-calling capability.
4. Reasoning capability.
5. Inference latency.
6. Memory consumption.
7. Local execution reliability.
8. Licensing requirements.

A model that generates impressive explanations but cannot reliably follow application contracts is not suitable for this system.

## 2. Decision

Select **Qwen3.5 2B Q4_K_M through Ollama** as the initial primary model for development.

Exact installed model identifier:

`qwen3.5:2b-q4_K_M`

Verified local model metadata:

| Property | Observed value |
|---|---|
| Architecture | qwen35 |
| Parameters | 1.9B |
| Quantization | Q4_K_M |
| Downloaded model size | Approximately 1.9 GB |
| Advertised context length | 262,144 tokens |
| Embedding length reported by model metadata | 2,048 |
| Tool capability | Supported |
| Thinking capability | Supported |
| Vision capability | Supported |
| License reported by Ollama | Apache License 2.0 |
| Minimum Ollama version reported | 0.30.0 |

The installed Ollama runtime is version 0.40.18.

These values describe the installed model metadata, not independently measured application performance.

## 3. Model Selection Requirements

The model must support:

- PostgreSQL SQL generation.
- Schema-aware query generation.
- JSON Schema-constrained output.
- Function/tool selection.
- Tool-result interpretation.
- Structured analytical planning.

The model must operate within the available local hardware budget.

A model-selection decision must be based on experiments rather than parameter count, marketing claims or popularity.

## 4. Alternatives Considered

### Alternative A: Qwen3 4B

This model was initially available on the development machine.

Exploratory tests showed repeated lengthy explanations instead of the requested SQL output, including when non-thinking mode and different prompt formats were tested.

However, these experiments did not use an identical controlled benchmark across models.

The model was subsequently removed as part of the local-storage cleanup.

Decision: Not selected.

The exploratory failures are not treated as a rigorous comparative benchmark.

### Alternative B: Larger local language models

Larger models could provide additional reasoning and SQL-generation capacity.

Potential disadvantages:

- Greater memory requirements.
- Greater inference latency.
- Less room for PostgreSQL and the application.
- Increased memory pressure on an 8 GB machine.

Decision: Deferred until a measured need justifies another model evaluation.

### Alternative C: Smaller local language models

Smaller models could reduce memory requirements and inference latency.

However, insufficient reasoning or instruction-following capability could increase SQL errors and recovery attempts.

Decision: Retain as a possible fallback, but do not introduce another model without evaluation evidence.

### Alternative D: Hosted commercial language-model APIs

Advantages:

- Access to larger models.
- Potentially stronger reasoning.
- Less local inference resource consumption.

Disadvantages:

- Usage costs or account dependencies.
- External inference dependency.
- Data transmission outside the local environment.

Decision: Rejected under the current strict zero-cost and local-first requirements.

## 5. Experimental Evidence

The selected model was downloaded and tested locally through the Ollama API.

The tests establish initial capability, not production readiness.

### Experiment 1: Basic PostgreSQL SQL generation

Task:

Generate a PostgreSQL revenue aggregation query using:

- An `orders` table.
- A `customers` table.
- A customer identifier join.
- Completed-order filtering.
- A fixed reporting-period boundary.
- Country-level aggregation.
- Revenue sorting.

Observed result:

- Correct join.
- Correct order status filtering.
- Correct inclusive start date.
- Correct exclusive end date.
- Correct aggregation.
- Correct grouping.
- Correct sorting.

Performance:

| Metric | Observed value |
|---|---:|
| Total duration | 7.955 seconds |
| Model loading | 2.094 seconds |
| Prompt evaluation | 0.876 seconds |
| Text generation | 4.977 seconds |
| Generated tokens | 192 |
| Generation speed | Approximately 38.6 tokens/second |

Observed issue:

The free-text answer contained duplicate SQL and a stray closing thinking marker.

The query itself was semantically correct for the supplied schema and boundaries.

Result: Initial SQL-generation smoke test passed, with a response-format limitation identified.

### Experiment 2: JSON Schema-constrained structured output

Task:

Generate the same SQL within a JSON object containing a required `sql` string field.

Observed result:

- Valid JSON.
- Required field present.
- Correct SQL statement.
- No duplicate SQL statement.
- No exposed thinking marker.
- Successful application-side JSON parsing.

Performance:

| Metric | Observed value |
|---|---:|
| Total duration | 5.089 seconds |
| Model loading | 1.855 seconds |
| Text generation | 2.474 seconds |
| Generated tokens | 91 |
| Generation speed | Approximately 36.8 tokens/second |

Result: Structured-output smoke test passed.

### Experiment 3: Native tool selection

Task:

Select a schema-retrieval function and supply its arguments.

Expected function:

`get_table_schema`

Expected argument:

`table_name = "orders"`

Observed result:

- Correct function selected.
- Correct argument generated.
- Correct tool-call structure returned.

Performance:

| Metric | Observed value |
|---|---:|
| Total duration | 3.098 seconds |
| Model loading | 1.599 seconds |
| Text generation | 0.707 seconds |
| Generated tokens | 28 |
| Generation speed | Approximately 39.6 tokens/second |

Result: Tool-selection smoke test passed.

### Experiment 4: Simulated tool-calling round trip

The model was asked to inspect an orders table.

The test executed the following sequence:

1. Model requested the schema-retrieval tool.
2. A local simulated tool supplied a schema.
3. The tool result was added to the conversation.
4. The model interpreted the result.
5. The model returned the correct table name and all five supplied columns.

The simulated schema contained:

- order_id
- customer_id
- order_date
- total_amount
- status

Performance:

| Stage | Total duration | Model loading | Tokens |
|---|---:|---:|---:|
| Tool selection | 3.078 seconds | 1.590 seconds | 28 |
| Final response | 3.476 seconds | 1.062 seconds | 53 |

Combined observed duration: 6.554 seconds.

Result: Simulated tool-calling round trip passed.

Important limitation:

The simulated tool did not connect to PostgreSQL, retrieve real database metadata or execute SQL.

This experiment verifies model-level tool selection and tool-result interpretation only.

## 6. Interpretation of Experimental Results

The experiments establish that the selected model can perform the following initial tasks locally:

- Generate a basic SQL aggregation query.
- Return SQL within a JSON Schema-constrained response.
- Select a registered function.
- Supply correctly structured function arguments.
- Interpret a simulated tool response.

The results do not establish:

- Complex Text-to-SQL accuracy.
- Real database execution correctness.
- Multi-step business investigation reliability.
- Resistance to prompt injection.
- SQL security.
- Long-context accuracy.
- Production inference reliability.
- Stable memory consumption under application load.

The measured timings came from individual smoke tests with different prompts and generation lengths.

They must not be combined into an overall model latency benchmark or used to claim a performance improvement over another model.

## 7. Inference Strategy

Ollama will provide the local inference runtime.

The initial inference strategy is:

- One primary model loaded at a time.
- Sequential inference by default.
- Conservative context allocation.
- Explicit model lifecycle management.
- Structured outputs for machine-consumed responses.
- Native tool calling for registered application functions.

The tests used a context allocation of 2,048 tokens.

This is an initial test configuration, not a final application-wide context decision.

Although model metadata advertises a 262,144-token context, that capacity has not been evaluated on the target machine.

### Model retention

The exploratory API tests used `keep_alive: 0`.

This caused the model to be unloaded after each request and contributed model-loading time to subsequent requests.

The application will evaluate bounded model retention so multiple agent calls can reuse one loaded model.

The idle-retention duration must be selected after measuring memory pressure and application behavior.

We will not assume that retaining the model indefinitely is appropriate for an 8 GB machine.

## 8. Thinking and Structured Output Strategy

The model supports thinking controls through Ollama.

Initial policy:

- Use non-thinking mode for routine SQL generation and simple structured responses.
- Use JSON Schema-constrained output when the application requires machine-readable data.
- Evaluate thinking-enabled mode separately for complex planning and analytical reasoning.
- Measure whether additional reasoning improves task correctness enough to justify its latency and token cost.

Structured output does not establish semantic correctness.

All model responses must undergo application-side validation.

SQL proposals must also undergo independent SQL validation before execution.

Ollama's structured-output and tool-calling capabilities will be used through the supported chat API.

## 9. Model Integration Boundaries

Application logic must not depend directly on one specific model's prompt format.

A model integration layer will isolate:

- Model identifier.
- Inference parameters.
- Thinking configuration.
- Structured-output configuration.
- Tool definitions.
- Response parsing.
- Timeouts.
- Model errors.
- Inference measurements.

This will allow alternative local models to be tested without redesigning the analytical workflow.

The initial application will use one model rather than introducing a model router or multiple concurrent LLM instances.

## 10. Embeddings and Vision Scope

The installed model metadata reports vision capability and an embedding length.

These capabilities do not establish that this model is suitable for the project's dedicated semantic-embedding workload.

We will select and evaluate a dedicated local embedding model during the RAG implementation phase.

The initial analytics workflow is focused on structured business data and SQL.

Vision processing is therefore outside the initial application scope.

No additional multimodal model infrastructure will be introduced without a demonstrated requirement.

## 11. Resource Management

The target machine has 8 GB unified memory.

The model's downloaded size of approximately 1.9 GB does not represent its complete runtime memory consumption.

Runtime memory also depends on:

- Context allocation.
- Model execution buffers.
- Backend configuration.
- Active requests.
- Other running application services.

The following must be measured during implementation:

- Memory pressure.
- Swap activity.
- Model load time.
- Warm inference latency.
- Cold inference latency.
- Token generation speed.
- Concurrent-request behavior.
- Context-size effects.

The database and model must not be benchmarked under uncontrolled concurrent workloads when establishing baseline measurements.

## 12. Evaluation Plan and Acceptance Criteria

A dedicated, version-controlled Text-to-SQL benchmark will be established.

The initial target is at least 100 questions across:

- Basic selections and filters.
- Joins.
- Aggregations.
- Date and time filters.
- Business KPI definitions.
- Ambiguous questions.
- Schema retrieval.
- Multi-step analytics.
- Complex investigations.
- Unsafe SQL requests.

Evaluation metrics will include:

1. SQL syntactic validity.
2. SQL execution accuracy.
3. Result equivalence.
4. Schema grounding.
5. Business-definition correctness.
6. Structured-output compliance.
7. Tool-selection accuracy.
8. Tool-argument correctness.
9. End-to-end task success.
10. SQL safety violations.
11. Latency.
12. Memory consumption and resource pressure.

SQL correctness will be assessed using execution results against a controlled database and expected outputs.

Exact textual SQL matching will not be used as the sole correctness measure because equivalent SQL statements may have different formatting or structure.

A fixed benchmark version, fixed database fixture and documented inference configuration will be required for comparative experiments.

### Acceptance gates

The model may serve as the initial implementation model while evaluation proceeds.

Final acceptance for the analytical workflow requires:

- Passing the agreed benchmark acceptance thresholds.
- Reliable structured responses.
- Reliable tool interaction.
- Acceptable inference performance.
- Acceptable resource usage on the target hardware.
- Successful integration with real PostgreSQL.
- No unsafe SQL execution through the application.

Thresholds must be established before the full benchmark is run, not selected afterward to make results appear successful.

## 13. Consequences

### Positive consequences

- Local model inference without paid APIs.
- Tool-calling support.
- Structured-output support.
- A small downloaded model footprint relative to larger alternatives.
- A single-model architecture suitable for constrained hardware.
- A defined path for model replacement and comparative evaluation.

### Negative consequences

- The model has limited capacity compared with larger alternatives.
- Complex reasoning may require additional deterministic support.
- SQL accuracy remains unproven for complex analytical requests.
- Response-format limitations must be handled by application validation.
- Model retention and context choices require hardware testing.

### Engineering responses

- Deterministic date and numeric computations.
- Schema-aware retrieval.
- JSON Schema-constrained outputs.
- Independent SQL validation.
- Read-only database permissions.
- Verification against actual query results.
- Bounded retry policies.
- Comprehensive benchmark evaluation.

## 14. Review Conditions

Reconsider the selected model if:

- It fails the defined Text-to-SQL benchmark thresholds.
- Complex analytical tasks cannot be completed reliably.
- Tool selection or structured-output reliability is inadequate.
- Memory usage is unacceptable.
- Inference latency makes the application impractical.
- A different local model demonstrates a measurable overall advantage.

A replacement must be justified using comparable benchmark conditions and documented resource measurements.

---

## 15. References

Official Ollama model and API documentation:

1. Qwen3.5 model family:
   https://ollama.com/library/qwen3.5

2. Ollama API:
   https://github.com/ollama/ollama/blob/main/docs/api.md

3. Ollama structured outputs:
   https://docs.ollama.com/capabilities/structured-outputs

4. Ollama tool calling:
   https://docs.ollama.com/capabilities/tool-calling

5. Ollama thinking controls:
   https://docs.ollama.com/capabilities/thinking

---

**Decision:** Use Qwen3.5 2B Q4_K_M as the initial primary local inference model.

**Evidence status:** Basic SQL generation, structured output and simulated tool-calling tests passed. Complex Text-to-SQL evaluation, real database execution and resource benchmarking remain pending.

**Document version:** 0.1
