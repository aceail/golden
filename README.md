# Golden

**Agentic Stroke Patient Chatbot** — a multi-agent system for clinical Q&A over stroke patient records, with autonomous prompt optimization, strict evidence tracing, and production-grade guardrails.

> _Open-source reference implementation of [`plan.md`](./plan.md) (master plan) + [`agent_정의서.md`](./agent_정의서.md) (agent specification)._

---

## What is this?

Golden answers natural-language clinical questions about stroke patients by routing queries through **13 specialist agents** (patient lookup, similarity search, imaging interpretation, guideline retrieval, timeline validation, etc.) with a central orchestrator that enforces task boundaries and evidence-backed answers.

It is **not** a generic chatbot. Its design encodes domain-specific guarantees:

- **Every answer is traceable** to a JSON path in a patient record or a cited guideline.
- **No cross-patient data leakage** — agents cannot use data from one patient to answer about another without explicit cohort intent.
- **Forbidden fields** (`patient_name`, `hospital_name`, birth dates, etc.) are blocked at the runtime guardrail, never used as evidence.
- **Autonomous prompt optimization** (DSPy) compiles the agents' prompts from an evolving feedback set — but the **Golden dataset** (adversarial + business-critical) is never exposed to the optimizer (code-enforced path guard).
- **Shadow + canary deployment** with auto-rollback on 👎-rate or latency regressions.

## The 13 agents

| Agent | Role |
|-------|------|
| `QueryRouterAgent` | Classify intent + required specialist agents |
| `OrchestratorAgent` | Plan + mediate P2P handoffs + aggregate |
| `DetailSearchAgent` | Extract values from a specific patient's JSON |
| `PatientSearchAgent` | Resolve `patient_id` from query / fetch record |
| `SimilarPatientSearchAgent` | Rank similar patients by clinical/imaging features |
| `DirectChatAgent` | General medical explanation (no search) |
| `GuidelineAgent` | Literature / clinical guideline grounded answers (A2A) |
| `TimelineAnalysisAgent` | Event-time ordering + interval calculations |
| `ImagingInterpretationAgent` | DWI/ADC/ICH/PWI AI result interpretation |
| `TreatmentReasoningAgent` | Treatment response + medication reasoning |
| `OutcomePredictionAgent` | Outcome factor summary (no unvalidated probabilities) |
| `DataValidationAgent` | Missing values / time inversion / conflict detection |
| `AnswerComposerAgent` | Compose final answer with evidence + limitations |

P2P agent handoffs are logical (agents appear to DM each other) but physically routed through the orchestrator for auth/trace/priority control. See [`agent_정의서.md`](./agent_정의서.md) §8 for the allowed/blocked pattern matrix.

## Architecture (target)

```
User query
   │
   ▼
QueryRouterAgent ──▶ intent + required agent list
   │
   ▼
OrchestratorAgent ──▶ execution plan
   │
   ├──▶ DetailSearchAgent        ──▶ pat_json/{patient_id}.json
   │                                OpenSearch fallback (fetch_patient_result)
   │
   ├──▶ PatientSearchAgent       ──▶ local index / OpenSearch
   │
   ├──▶ SimilarPatientSearchAgent ──▶ feature-vector ranking
   │
   ├──▶ ImagingInterpretationAgent ──▶ DWI/ADC/ICH/PWI AI results
   │
   ├──▶ TimelineAnalysisAgent    ──▶ LNT/FAT/arrival/puncture
   │
   ├──▶ TreatmentReasoningAgent  ──▶ TICI/NIHSS/medication
   │
   ├──▶ OutcomePredictionAgent
   │
   ├──▶ DirectChatAgent          (no search, general explanation)
   │
   └──▶ GuidelineAgent           ──▶ A2A JSON-RPC @ 192.168.0.32:8006
                                    (guideline / literature grounding)

All specialist outputs conform to the unified AgentResult schema
(agent / type / status / answer / evidence / warnings / needs_followup).

   │  (P2P handoffs go through OrchestratorAgent as broker)
   ▼
DataValidationAgent ──▶ conflict / missing / time-inversion check
   │
   ▼
AnswerComposerAgent ──▶ final answer + source trace + limitations
   │
   ▼
Output Guardrail (PII blocklist + readability gate)
   │
   ▼
Response + Langfuse trace (session_id / prompt_version / cost / latency / cache_hit)
   │
   ▼
┌─ feedback loop ────────────────────────────────────────────┐
│  Real user 👍/👎 ──▶ DSPy Optimizer (Bootstrap→MIPROv2)    │
│                      ▼                                     │
│                 Promptfoo CI regression (Golden + Red team)│
│                      ▼                                     │
│                 Shadow → Canary (10%) → Prod               │
│                 (auto-rollback on 👎>15% or latency>3s)    │
└────────────────────────────────────────────────────────────┘
```

## Tech Stack

| Layer | Tool | Why |
|-------|------|-----|
| Patient data | Local `pat_json/` + OpenSearch fallback | Deterministic fact lookup, no LLM hallucination window |
| Guideline corpus | A2A JSON-RPC Guideline Agent | External authoritative source, separated from patient facts |
| RAG (guidelines) | LlamaIndex + Qdrant | Self-hostable, payload-filter flexibility |
| Orchestration | LangGraph + custom P2P broker | Multi-hop agent graphs + logical P2P over broker (§8) |
| Optimization | DSPy | Programmatic prompt compilation |
| Evaluation | Ragas + custom judges | Faithfulness / Context Precision / Readability Gate |
| Observability | Langfuse (self-host) | No per-user pricing, full data control |
| CI/CD | Promptfoo + GitHub Actions | Prompt regression + red-team |
| Cache | Redis Vector Search | API cost containment (per-domain θ tuning) |
| Guardrails | Presidio + PORORO/KLUE-NER + field blocklist | Korean-inclusive PII + `patient_name`/`hospital_name` etc. blocked |

## Project Status

🚧 **Sprint 0 (infrastructure + Golden dataset skeleton).** See [`.omc/plans/initial_plan_v3.md`](./.omc/plans/initial_plan_v3.md) for the full roadmap and [`plan.md`](./plan.md) for the master design.

**Sprint roadmap** (≈10–12 weeks):

| Sprint | Focus |
|--------|-------|
| 0 | Infra + Golden 100 + chain-of-custody |
| 1 | Feedback UI + Korean PII + synthetic 1,000 |
| 2 | Ragas + Readability Gate + HITL Pearson ≥0.85 |
| 2.5 | **DSPy Gate-in decision** (real feedback ≥500 + hard bar) |
| 3 | Bootstrap DSPy + path guard + semantic cache |
| 4 | Promptfoo + Langfuse registry + synthetic traffic + auto-rollback |
| 5+ | Concept-drift detection + MIPROv2 A/B |

## Why "Golden"?

The **Golden dataset** — a strictly isolated set of business-critical + adversarial clinical queries that the DSPy optimizer never sees (code-enforced path guard) — is the system's last line of defense against reward hacking and overfitting. It is the single source of truth for "did we ship a regression?" The project is named after its most important asset.

Every entry carries: `question`, `expected_answer`, `intent_type`, `required_agents`, `patient_id` (or null), `expected_evidence_fields` (JSON paths), `forbidden_fields_touched` (PII leak audit), author/reviewer/approval trace with SHA-256 chain-of-custody.

## Quickstart (Sprint 0, WIP)

```bash
# 1. Clone
git clone https://github.com/aceail/golden.git
cd golden

# 2. Bring up infra (Sprint 0)
cp .env.example .env    # fill in secrets
docker-compose up -d    # Langfuse + Qdrant + Redis Vector

# 3. Install dev deps
pip install -e ".[dev]"

# 4. Sanity check
pytest tests/unit/
```

> Full quickstart lands at Sprint 0 completion.

## Design docs

- [`plan.md`](./plan.md) — master plan: autonomous agentic chatbot framework (Korean, 200+ lines)
- [`agent_정의서.md`](./agent_정의서.md) — **stroke-domain agent specification**: 13 agents, P2P protocol, evaluation plan
- [`.omc/plans/initial_plan_v3.md`](./.omc/plans/initial_plan_v3.md) — implementation plan (`ralplan --deliberate` consensus, v1→v3)
- [`.omc/plans/initial_plan_v1.md`](./.omc/plans/initial_plan_v1.md), [`v2.md`](./.omc/plans/initial_plan_v2.md) — prior iterations (audit trail)

## License

Apache License 2.0 — see [LICENSE](./LICENSE).

## 한국어 요약

Golden은 **JOOMED 뇌졸중 환자 에이전틱 챗봇**의 오픈소스 레퍼런스입니다. 사용자의 자연어 질문을 13개 specialist agent (환자 검색, 유사 환자 탐색, 영상 해석, 가이드라인 등)로 라우팅하고, Orchestrator가 P2P handoff를 broker로 중재하며, 모든 답변은 JSON path 또는 인용 출처를 함께 제공합니다.

핵심 원칙:

- **근거 기반** — 환자 JSON path 또는 가이드라인 인용 없이 의학적 사실을 단정하지 않음
- **데이터 격리** — 환자 간 데이터 교차 사용 금지, `patient_name`/`hospital_name` 등 PII 필드는 답변 근거에서 제외 (가드레일 강제)
- **자율 최적화 플라이휠** — 실 사용자 피드백 → DSPy 컴파일 → 회귀 검증 → 섀도우 → 프로덕션
- **Golden 데이터셋 절대 격리** — 옵티마이저 접근 불가 (런타임 assert + CI grep guard)
- **자동 롤백** — 👎 rate > 15% 또는 latency > 3s 시 승인 없이 이전 버전 복귀

전체 기획: [`plan.md`](./plan.md) · 에이전트 스펙: [`agent_정의서.md`](./agent_정의서.md) · 실행 계획: [`.omc/plans/initial_plan_v3.md`](./.omc/plans/initial_plan_v3.md)
