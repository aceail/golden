# Golden

**Autonomous Agentic Chatbot** — a self-optimizing prompt flywheel built on DSPy, RAG, dual-layer guardrails, and shadow deployment. Designed for enterprise compliance (PII, audit, cost control).

> _An open-source reference implementation of the master plan at [`plan.md`](./plan.md)._

---

## What is this?

Most production chatbots are hand-tuned by humans and plateau quickly. Golden goes beyond that by combining:

- **Autonomous prompt optimization** — DSPy compiles prompts from data + metrics, not intuition
- **Stratified datasets** — Train / Dev / Test / **Golden** (adversarial + business-critical, never exposed to the optimizer)
- **Dual-layer guardrails** — input (prompt injection / jailbreak) + output (PII / hallucination / reward hacking)
- **Shadow + canary deployment** with auto-rollback on quality regressions

The "flywheel" is the key idea: real user feedback → synthetic augmentation → optimized prompts → shadow test → promote → observe → repeat.

## Architecture (target)

```
                           ┌─────────────────────────┐
                           │ Prompt Registry         │
                           │ (Langfuse)              │
                           └────────┬────────────────┘
                                    │  versioned
                                    ▼
User ──▶ Input Guardrail ──▶ LangGraph Agent ──▶ LlamaIndex RAG ──▶ Qdrant
                                    │                                    │
                                    ▼                                    │
                           ┌─────────────────┐                           │
                           │ Semantic Cache  │ ◀─────────────────────────┘
                           │ (Redis Vector)  │
                           └────────┬────────┘
                                    ▼
                            Output Guardrail
                           (PII / Readability)
                                    │
                                    ▼
                         Response + Telemetry ──▶ Langfuse
                                                      │
                                                      ▼
                                                 DSPy Optimizer
                                                 (Bootstrap → MIPROv2)
                                                      │
                                                      ▼
                                            Promptfoo CI Regression
                                                      │
                                                      ▼
                                              Shadow → Canary → Prod
                                              (auto-rollback on ↓)
```

## Tech Stack

| Layer | Tool | Why |
|-------|------|-----|
| RAG | LlamaIndex + Qdrant | Self-hostable, payload-filter flexibility |
| Orchestration | LangGraph | Multi-hop agent graphs |
| Optimization | DSPy | Programmatic prompt compilation |
| Evaluation | Ragas + custom judges | Faithfulness / Context Precision / Readability Gate |
| Observability | Langfuse (self-host) | No per-user pricing, full data control |
| CI/CD | Promptfoo + GitHub Actions | Prompt regression + red-team |
| Cache | Redis Vector Search | API cost containment |
| Guardrails | Presidio + PORORO/KLUE-NER | Korean-inclusive PII + output safety |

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

The **Golden dataset** — a strictly isolated set of business-critical + adversarial queries that the optimizer never sees — is the system's last line of defense against reward hacking and overfitting. It is the single source of truth for "did we ship a regression?" The project is named after its most important asset.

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

- [`plan.md`](./plan.md) — master plan (Korean, 200+ lines)
- [`.omc/plans/initial_plan_v3.md`](./.omc/plans/initial_plan_v3.md) — implementation plan (`ralplan --deliberate` consensus, v1→v3)
- [`.omc/plans/initial_plan_v1.md`](./.omc/plans/initial_plan_v1.md), [`v2.md`](./.omc/plans/initial_plan_v2.md) — prior iterations (for audit trail)

## License

Apache License 2.0 — see [LICENSE](./LICENSE).

## 한국어 요약

Golden은 DSPy 기반 자율 프롬프트 최적화, LlamaIndex RAG, 이원화 가드레일, 섀도우 배포로 구성된 엔터프라이즈급 에이전틱 챗봇 오픈소스 레퍼런스입니다. 핵심 차별점은:

- **자율 최적화 플라이휠** — 사용자 피드백 → 합성 증강 → DSPy 컴파일 → 회귀 검증 → 섀도우 → 프로덕션
- **4계층 데이터 분리** — Train/Dev/Test + 격리된 **Golden 데이터셋** (옵티마이저 노출 금지, 코드-강제)
- **한국어 포함 PII** — Presidio + PORORO/KLUE-NER 이중
- **자동 롤백** — 👎 rate > 15% 또는 latency > 3s 시 승인 없이 이전 버전 복귀

전체 기획: [`plan.md`](./plan.md) · 실행 계획: [`.omc/plans/initial_plan_v3.md`](./.omc/plans/initial_plan_v3.md)
