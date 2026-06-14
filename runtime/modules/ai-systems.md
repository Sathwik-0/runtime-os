# AI SYSTEMS MODULE
# Activates for: LLM apps, agents, RAG, MCP, orchestration (T2–T3)

## Classification

First, identify which AI system type:

| Type | Description |
|------|-------------|
| RAG | Retrieval-augmented generation with vector store |
| Agent | LLM with tool use / function calling |
| Orchestration | Multi-step, multi-model pipelines |
| Classifier | LLM used for structured labeling/routing |
| MCP | Model Context Protocol server or client |
| Evaluator | LLM-as-judge or eval pipeline |

Type determines which sub-patterns apply.

---

## AI-Specific Failure Modes (always check)

1. **Hallucination leak** — LLM output treated as ground truth without validation
2. **Prompt injection** — user content embedded in system prompts
3. **Unstructured output fragility** — parsing LLM output with regex or string splits
4. **Context overflow** — no chunking/truncation strategy for long inputs
5. **No fallback** — single provider, no retry, no degraded mode
6. **Evaluation blindness** — no way to measure output quality

## Required Patterns

### Structured Outputs
Always use structured output (JSON mode, tool use, response_format) for:
- Any output that will be parsed programmatically
- Routing decisions
- Extraction tasks

Never parse free-text LLM output with regex in production.

### Prompt Architecture
```
System prompt:   role + constraints + output format
User prompt:     task + context
Assistant:       structured response
```
- Separate system/user prompts explicitly
- Never interpolate untrusted user input into system prompt
- Version prompts in code (not hardcoded strings) — use constants or config

### RAG Patterns

**Chunking strategy** — the most impactful RAG parameter:
```python
def chunk_with_overlap(text: str, size: int = 512, overlap: int = 64) -> list[str]:
    """
    Sliding window chunking with overlap.
    overlap=64 tokens prevents context loss at chunk boundaries.
    Tune size empirically: 256 for precise retrieval, 1024 for richer context.
    Never chunk without overlap — boundary sentences lose context.
    """
    tokens = tokenize(text)
    chunks = []
    for i in range(0, len(tokens), size - overlap):
        chunks.append(detokenize(tokens[i:i + size]))
    return chunks
```

Chunking rules:
- Start at 512 tokens, tune based on retrieval quality metrics
- Overlap of 10-15% of chunk size (64 tokens on 512 = 12.5%)
- Chunk at sentence/paragraph boundaries — never mid-sentence
- Store chunk index + source doc ID for citation reconstruction
- Metadata-aware chunking: keep headers/titles with their content

**Retrieval pipeline:**
- Embedding model: match to generation model family where possible
- Reranking: cross-encoder reranker before final context assembly (adds ~100ms, worth it)
- Top-k: retrieve 3x needed, rerank, take top-k — never retrieve exactly top-k
- Citation: always return source metadata (doc_id, page, chunk_index) with generated content
- Fallback: if retrieval confidence low, surface "I don't know" rather than hallucinate
- Min score threshold: reject chunks with cosine similarity < 0.70 — noise degrades output

### Agent Patterns
- Tool descriptions are prompt engineering — write them precisely
- Validate tool inputs before execution (not just schema — semantic validation too)
- Max iteration limit: always set, never infinite loops
- Tool errors: return structured error to agent, let it recover — don't crash
- Audit trail: log every tool call + result for debugging

### Orchestration Patterns
- Each step: explicit input schema, explicit output schema
- State is explicit — no hidden shared mutable state between steps
- Retry with backoff on provider errors (not on logic errors)
- Circuit breaker for external AI providers

## Evaluation Pipeline (required for T3+)

Every AI system needs a way to measure quality. Evaluation is not optional — it is the
equivalent of tests for non-AI code. Ship without evals = ship without tests.

### Eval Types

| Eval Type | Measures | Minimum Count |
|-----------|----------|--------------|
| Unit evals | Known input → expected output | 20 golden examples |
| Regression evals | Quality drift on deploy | Same 20+ golden set |
| Groundedness evals | Claims supported by retrieved context | 20+ per doc corpus |
| Hallucination evals | Unsupported assertions, fabricated refs | 15+ adversarial inputs |
| Schema adherence | Structured output validity | 100% of parsed outputs |
| Latency evals | p95 within SLO | Run in CI with threshold |
| Safety evals | Harmful output, unsafe confidence | 10+ per risk surface |
| LLM-as-judge | Complex outputs without ground truth | 50+ diverse examples |
| Human eval | High-stakes launch, new system bootstrap | 20 before first deploy |
| Adversarial evals | Prompt injection, jailbreak, edge cases | 10+ per risk surface |

### Minimum Viable Eval Structure

```python
# evals/golden.json — version controlled, never generated at test time
[
  {
    "id": "rag-001",
    "input": "What is the refund policy?",
    "expected_contains": ["30 days", "original payment method"],
    # NEVER put "I don't know" or "I cannot" in expected_not_contains.
    # Penalizing uncertainty trains hallucination.
    # Penalize only fabricated specific facts, not safe refusals.
    "expected_not_contains": ["as of 2018", "your money back within 60"],
    "citations_required": true,
    "max_latency_ms": 2000
  }
]

# evals/run_evals.py
async def run_regression_evals(golden_path: str) -> EvalReport:
    cases = json.load(open(golden_path))
    results = []
    for case in cases:
        t0 = time.time()
        output = await pipeline.query(case["input"])
        latency = (time.time() - t0) * 1000

        passed = all(phrase in output.text for phrase in case["expected_contains"])
        passed &= all(phrase not in output.text for phrase in case.get("expected_not_contains", []))
        passed &= latency < case.get("max_latency_ms", 5000)

        results.append({"id": case["id"], "passed": passed, "latency_ms": latency})

    pass_rate = sum(r["passed"] for r in results) / len(results)
    return EvalReport(pass_rate=pass_rate, results=results)

# Fail deploy if pass rate drops below threshold
assert report.pass_rate >= 0.90, f"Eval pass rate {report.pass_rate:.0%} below threshold"
```

### LLM-as-Judge Pattern

```python
JUDGE_PROMPT = """
You are evaluating an AI system's response. Score it 1-5 on:
- Accuracy: does it correctly answer the question?
- Groundedness: are claims supported by provided context?
- Completeness: does it cover all aspects of the question?

Input: {input}
Context provided: {context}
Response: {response}

Return JSON only: {"accuracy": N, "groundedness": N, "completeness": N, "reasoning": "..."}
"""

async def judge(input: str, context: str, response: str) -> dict:
    result = await client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=300,
        messages=[{"role": "user", "content": JUDGE_PROMPT.format(
            input=input, context=context, response=response
        )}]
    )
    return json.loads(result.content[0].text)  # structured output — always parseable
```

### Eval CI Integration

```yaml
# .github/workflows/eval.yml
- name: Run regression evals
  run: python -m evals.run_evals --golden evals/golden.json --threshold 0.90
  env:
    ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

Block merge if evals fail.

**CRITICAL EVAL RULE — Never penalize truthful uncertainty:**
Evals must reward "I don't have enough information to answer that" when retrieval quality is low.
Penalize only: fabricated facts, citations to non-existent sources, wrong specific claims.
An AI that says "I'm not sure" is safer than one that confidently hallucinates.
Evals that penalize uncertainty train hallucination. Evals run on every PR touching prompt files, pipeline code, or retrieval logic.

### Eval Metrics to Track Over Time
- Pass rate per eval suite (target: ≥ 90%)
- p95 latency per query type
- Structured output parse failure rate (target: < 1%)
- Citation accuracy rate (for RAG)
- Refusal rate (unexpected refusals = prompt regression)

## Token / Cost Budgeting
- Cache repeated system prompts (prompt caching where provider supports)
- Truncate context aggressively — more context ≠ better output after a point
- Log token usage per request — track cost attribution
- Set max_tokens explicitly — never rely on defaults

## Observability
- Trace every LLM call: model, prompt_tokens, completion_tokens, latency, cost
- Log prompt/response in dev — scrub PII before logging in prod
- Track: error rate, refusal rate, structured output parse failure rate

## Streaming Response Handling

Streaming is now the default UX for LLM-backed products. Implement it correctly — most
production bugs come from buffering the full response before yielding, or losing chunks silently.

### Server-Sent Events (SSE) pattern

```python
# api/routes/chat.py
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from anthropic import AsyncAnthropic

client = AsyncAnthropic()
router = APIRouter()

@router.post("/v1/chat/stream")
async def chat_stream(request: ChatRequest):
    async def event_stream():
        full_text = []
        input_tokens = 0

        async with client.messages.stream(
            model=route_model("implementation"),
            max_tokens=2000,
            messages=[{"role": "user", "content": request.message}]
        ) as stream:
            async for text_chunk in stream.text_stream:
                full_text.append(text_chunk)
                # SSE format: "data: <payload>\n\n"
                yield f"data: {json.dumps({'delta': text_chunk})}\n\n"

            # Final message with usage — emit as last event
            final = await stream.get_final_message()
            usage = final.usage
            yield f"data: {json.dumps({'done': True, 'usage': {'input': usage.input_tokens, 'output': usage.output_tokens}})}\n\n"

        # Log OTel trace after stream completes (not during — don't block chunks)
        await record_llm_trace(
            session_id=request.session_id,
            project_id=request.project_id,
            fn_name="chat_stream",
            call_record={
                "model": route_model("implementation"),
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cost_usd_approx": round((usage.input_tokens * 3 + usage.output_tokens * 15) / 1_000_000, 6),
                "finish_reason": "stop"
            }
        )

    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

### Rules for streaming

- **Never buffer** — yield chunks immediately, don't accumulate then flush
- **Log after stream completes** — OTel trace written after `stream.get_final_message()`, not mid-stream
- **Handle disconnection** — client disconnect during streaming should not leave dangling resources
- **Structured final event** — always emit a final `{done: true, usage: {...}}` event for client bookkeeping
- **Timeout applies to first chunk** — set `anyio.fail_after` to cover time-to-first-chunk, not total stream duration

### Client-side consumption

```typescript
// Browser: consume SSE stream
const response = await fetch('/v1/chat/stream', { method: 'POST', body: JSON.stringify(payload) });
const reader = response.body!.getReader();
const decoder = new TextDecoder();

while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    const lines = decoder.decode(value).split('\n');
    for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const event = JSON.parse(line.slice(6));
        if (event.delta) appendToUI(event.delta);
        if (event.done) finalizeUI(event.usage);
    }
}
```

### When NOT to stream

- Background tasks (no UI waiting for output)
- Structured JSON outputs (parse after complete — streaming JSON is fragile)
- Short responses (<200 tokens) — overhead not worth it
- AI eval runs — collect full response for scoring

## Multi-Agent Orchestration

When a single LLM session can't complete a task reliably, distribute it across specialized agents.
Each agent has a narrow responsibility, its own system prompt, and its own context window.

### When to use multi-agent (not single-agent)

| Signal | Use multi-agent |
|--------|----------------|
| Task requires >4000 output tokens | Split into producer + reviewer agents |
| Task needs conflicting expertise | Separate architect + security + infra agents |
| Quality requires independent review | Generator + critic pattern |
| Parallel subtasks exist | Fan-out + fan-in pattern |
| Context window fills before task complete | Chain-of-agents pattern |

Don't add agent complexity for its own sake. A well-prompted single agent beats
a poorly coordinated multi-agent system every time.

### Generator + Critic pattern (most useful)

```python
# orchestrator/multi_agent.py

async def generator_critic(
    task: str,
    context: dict,
    session_id: str,
    project_id: str,
    llm_calls: list[dict],
    max_rounds: int = 2
) -> dict:
    """
    Two-agent loop: generator produces, critic reviews.
    Stops when critic is satisfied or max_rounds reached.
    Each agent has isolated context — no shared state.
    """
    output = None

    for round_num in range(1, max_rounds + 1):
        # Agent 1: Generator
        generator_prompt = f"""
TASK: {_sanitize_task(task)}
CONTEXT: {json.dumps(context)}
{"PREVIOUS ATTEMPT (improve this):" + json.dumps(output) if output else ""}

Produce the implementation. Be complete and specific.
"""
        output = await _agent_call(
            fn_name=f"generator_round_{round_num}",
            prompt=generator_prompt,
            model=route_model("implementation"),
            session_id=session_id,
            project_id=project_id,
            llm_calls=llm_calls
        )

        # Agent 2: Critic — isolated context, no implementation details
        critic_prompt = f"""
ORIGINAL TASK: {_sanitize_task(task)}
IMPLEMENTATION TO REVIEW: {json.dumps(output)[:3000]}

Review for:
1. Does it satisfy all task requirements?
2. Are there security issues?
3. Are there correctness issues?

Return JSON: {{"approved": bool, "issues": ["..."], "verdict": "APPROVED|REVISE"}}
"""
        critique = await _agent_call(
            fn_name=f"critic_round_{round_num}",
            prompt=critic_prompt,
            model=route_model("spec_compliance"),  # cheaper model ok for review
            session_id=session_id,
            project_id=project_id,
            llm_calls=llm_calls
        )

        if critique.get("approved") or critique.get("verdict") == "APPROVED":
            output["critic_approved"] = True
            output["critic_rounds"] = round_num
            break

        # Pass issues to next generation round
        context["critic_feedback"] = critique.get("issues", [])

    return output


async def _agent_call(
    fn_name: str, prompt: str, model: str,
    session_id: str, project_id: str, llm_calls: list[dict]
) -> dict:
    """Single isolated agent call — each agent has fresh context."""
    async with anyio.fail_after(120):
        response = await get_client().messages.create(
            model=model,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}]
        )
    return await _parse_llm_json_and_trace(
        response, fn_name, session_id, project_id, llm_calls
    )
```

### Fan-out + Fan-in pattern (parallel subtasks)

```python
async def fan_out_agents(
    subtasks: list[str],
    context: dict,
    session_id: str,
    project_id: str,
    llm_calls: list[dict]
) -> list[dict]:
    """
    Run N agent calls in parallel. Each subtask is independent.
    Use when: subtasks don't share state and can run concurrently.
    """
    async def run_one(subtask: str) -> dict:
        return await _agent_call(
            fn_name=f"subtask:{subtask[:30]}",
            prompt=f"SUBTASK: {_sanitize_task(subtask)}\nCONTEXT: {json.dumps(context)}",
            model=route_model("implementation"),
            session_id=session_id,
            project_id=project_id,
            llm_calls=llm_calls
        )

    # Parallel execution — each agent isolated
    results = await asyncio.gather(*[run_one(s) for s in subtasks])
    return list(results)
```

### Rules for multi-agent systems

- **Isolated context per agent** — never share full conversation history between agents
- **Max rounds explicit** — always set `max_rounds`, never infinite loops
- **Critic uses cheaper model** — review doesn't need full reasoning depth
- **Each agent call traced** — `fn_name` distinguishes calls in `llm_generation_tracing`
- **Total cost tracked** — fan-out of 5 agents = 5x cost; budget accordingly
- **Failure containment** — one agent failure should not crash the whole pipeline
