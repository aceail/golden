# Golden — Autonomous Agentic Chatbot 구현 계획 v3

> Source: `/dataset/yjpark/golden/plan.md`
> Revision: v2 → v3, Iteration-2 Critic의 **1 BLOCKING** (intra-tenant cache-poisoning test) + **1 Minor** (relaxed gate 문구 명확화) 반영
> Mode: `ralplan --deliberate`
> 기존 변경 이력: v1 → v2 (Architect APPROVE_WITH_REVISIONS + Critic 7 BLOCKING), v2 → v3 (Critic 1 BLOCKING light)

## v3 패치 요약

| # | 위치 | 변경 |
|---|------|------|
| P1 | Sprint 2 Acceptance | "relaxed gate (≥0.80)"는 Sprint 2 종료에만 허용, Sprint 2.5 Go-조건은 **hard ≥0.85** 유지 명시 |
| P2 | Sprint 3 Acceptance + 테스트 플랜 Adversarial | **Intra-tenant cache-poisoning adversarial test 추가** — "환불 vs 반품 vs 교환" 같은 동일 tenant 의미-인접 쿼리 20쌍 curated set에서 false cache-hit = 0 요구 |
| P3 | Pre-mortem #6 | per-domain θ 튜닝을 mitigation에 추가 (namespace 분리만으로 불충분) |

---

## 변경 이력 (v1 → v2)

v1 대비 통합 수정 (BLOCKING 7건 + NICE-TO-HAVE 선택 3건):

| # | 항목 | 변경 요약 |
|---|------|-----------|
| B1 | 원칙 #1 코드 강제 | `src/golden/optim/_path_guard.py` 런타임 assertion + CI grep guard |
| B2 | Readability Gate 실패 시맨틱스 | 실패 시 prior Bootstrap 승자 복귀, `readability_fail=true` 태깅, 자동 승급 금지, MIPROv2↔Gate 순서 정의 |
| B3 | 한국어 PII | PORORO/KLUE-NER을 Sprint 1 블로커로 상향, 한국어 PII 회귀 스위트 포함 |
| B4 | 합성 트래픽 생성기 | Sprint 4에 locust 기반 harness 추가, 👎 rate/latency 주입 가능 |
| B5 | Sprint 2→3 gate-in | Pearson ≥ 0.85 + 의견 불일치 매트릭스 리뷰 통과해야 DSPy 실데이터 투입 |
| B6 | 월 예산 절대값 | 초기 상한 ₩5,000,000/월 (약 $3,500), Sprint 3 경보 임계치 80% = ₩4,000,000 |
| B7 | Golden 체인-오브-커스터디 | 작성자/리뷰어 분리, 분기별 감사, 해시 대조 오염 탐지 |
| N1 | ADR Option A 스틸맨 보강 | LangChain/LangSmith의 실제 강점 명시 및 합리적 기각 근거 |
| N2 | Pre-mortem 확장 | 벤더 deprecation, judge drift, 캐시 교차 오염 추가 |
| N3 | 데이터 보존/삭제 정책 | GDPR/PIPA 대응 runbook 스텁 |

---

## RALPLAN-DR Summary (v2)

### Principles (5, 코드-강제 가능성 명시)
1. **데이터 격리 절대 원칙 (코드 강제)** — Golden dataset은 DSPy 옵티마이저 런타임 path에서 resolve 불가. 런타임 assertion + CI guard로 집행.
2. **PII-First Compliance (한국어 포함)** — Presidio + PORORO/KLUE-NER 이중, 수집~폐기 runbook 정의, 사고 대응 runbook 분기별 drill.
3. **사람-읽기 가능 프롬프트 (실패 경로 정의)** — Gate 실패 시 prior Bootstrap 승자 복귀, 자동 승급 차단, Langfuse 태깅.
4. **관측 가능한 자율성** — 모든 자동화 trace: `session_id / prompt_version / cost / latency / cache_hit / readability_fail`.
5. **점진적 배포 + 테스트 가능한 롤백** — shadow → canary(10%) → prod, 합성 트래픽 생성기로 임계치 트리거 falsifiable 입증.

### Decision Drivers (top 3, 불변)
1. 엔터프라이즈 컴플라이언스 (self-host 우선)
2. 운영 비용 통제 (월 상한 ₩5M, 캐싱/샘플링/심야 배치)
3. 팀 학습 곡선 + 유지보수성

### Viable Options (Option A 스틸맨 보강)

**Option A — LangChain + LangSmith + Milvus**
- Pros (보강):
  - LangGraph가 기본 내장되어 Option C의 7-tool 통합 부담(O(n²) 인터페이스) 해소
  - LangSmith는 DSPy native tracing interop 지원 (DSPy ↔ LangChain 상호운용 공식 문서화)
  - 팀이 이미 LangChain 경험이 있다면 time-to-signal이 가장 짧음
  - "LangChain 락인이 DSPy 독립성 침해" 주장은 부분적으로 오류 — DSPy는 framework-agnostic
- Cons (재확인):
  - LangSmith 유저당 $39/월 (PM/QA 포함 20인 가정 시 연 $9,360)
  - Milvus 분산 클러스터 운영 복잡 (SRE 공수 ↑)
  - On-prem/self-host 옵션이 유료 enterprise tier
- **합리적 기각 사유**: 유저 규모 확장 시 LangSmith 비용이 선형적으로 증가하며, Langfuse self-host (무제한 유저, Core $29/월)가 엔터프라이즈 컴플라이언스 + 비용 양 측면에서 우위. LangGraph의 편리성은 Option C에서 LangGraph를 **그대로 채택**하므로 재연 가능. Milvus → Qdrant 선택은 페이로드 필터링 유연성과 단일 바이너리 배포 용이성이 우위.

**Option B — LlamaIndex + Langfuse + Qdrant**
- 기각: LlamaIndex Workflows는 LangGraph 대비 multi-agent 오케스트레이션이 아직 성숙도 낮음 (2026-04 기준). 차기 재평가.

**Option C (권장, v1 유지) — Hybrid**: LlamaIndex(RAG) + LangGraph(오케) + Langfuse(관측) + Qdrant(VDB) + DSPy(최적화) + Ragas(평가) + Promptfoo(CI/CD)

### Pre-mortem (확장, deliberate mode — 6 scenarios)

| # | 시나리오 | Mitigation |
|---|----------|------------|
| 1 | Reward hacking → gibberish 프롬프트 SOTA 달성 | Readability Gate 실패 경로 정의 (§Principle #3), MIPROv2는 Gate 후단 배치, Gate 실패율 > 20% 시 MIPROv2 롤백 |
| 2 | PII 유출 (한국어 포함) | Presidio + PORORO 이중, 한국어 회귀 스위트 (전화/주민/계좌/이름), 월 QA, 사고 runbook, DPO(개인정보 책임자) 에스컬레이션 경로 |
| 3 | API 비용 폭증 | 월 상한 ₩5M, 80% 경보 (₩4M), semantic cache (θ=0.98) + sample cap 500 + 심야 배치 |
| 4 | **[NEW] 벤더 deprecation / DSPy API churn** | DSPy 버전 pinning + 분기별 upstream diff 리뷰, Bootstrap-only fallback 유지 (MIPROv2 의존 최소화) |
| 5 | **[NEW] LLM Judge drift** (모델 업그레이드로 Pearson baseline 변동) | Judge 모델 버전 pinning, 업그레이드 시 HITL 재-calibration 의무, Canary judge A/B |
| 6 | **[NEW] Semantic cache 교차/동일-도메인 오염** (θ=0.98 유사도가 다른 tenant 또는 **동일 tenant 내 의미-인접 쿼리** 응답 반환. 예: `환불 ↔ 반품 ↔ 교환`) | tenant_id/domain namespace 분리 + cache key에 domain hash 포함 + **[v3] per-domain θ 튜닝** (도메인별 최소 θ 별도 측정, `configs/cache_theta_tuning.yaml`) + **[v3] intra-tenant cache-poisoning adversarial test** (Sprint 3 Acceptance, 20쌍 curated, false hit = 0) |

### Expanded Test Plan (확장)
- **Unit**: PII regex, Presidio 커스텀 regocnizers, PORORO 통합, cache 라우팅, Ragas 래퍼, readability gate 판정, path guard assertion
- **Integration**: DSPy → LLM → Langfuse trace, Qdrant 필터, 캐시 hit/miss E2E
- **E2E**: Golden 통과율 회귀 (Promptfoo), 섀도우 배포 → 롤백 시나리오
- **Adversarial**: Red team 50~100건 (탈옥 / PII / prompt injection) 전량 차단 + **[v3] Intra-tenant cache-poisoning test** (의미-인접 한국어 쿼리 20쌍, false hit = 0)
- **Load / Chaos**: Qdrant 다운 → fallback, Langfuse outage 저하 경로, locust 기반 합성 트래픽 (Sprint 4)
- **Observability**: trace 필드 확장 (§Principle #4)
- **Security**: secret rotation drill (분기), 데이터 보존/삭제 E2E (GDPR/PIPA right-to-erasure)

---

## 권장 경로: Option C — 단계별 구현 계획 (v2)

### Sprint 0 (2주) — 인프라 + 골든 셋 + 체인-오브-커스터디
1. 프로젝트 스캐폴드 (`pyproject.toml`, `ruff`, `pytest`, `pre-commit`)
2. Docker-compose: Langfuse + Qdrant + Redis Vector
3. **[B7 체인-오브-커스터디]** Golden dataset v0.1 **100건** 수동 작성
   - 작성자/리뷰어 **분리 (최소 2인)**, 승인 기록 `data/golden/CUSTODY.md`
   - 모든 항목에 SHA-256 hash + 작성자/리뷰어/승인일 메타데이터
   - 분기별 감사 스케줄 등록 (`ops/golden_audit.py`)
4. RAG 소스 식별 + LlamaIndex 초기 인덱싱 PoC
5. **[B1 경로 가드 선행]** `src/golden/optim/_path_guard.py` 스텁 (assertion + pytest)
6. **Acceptance**:
   - `docker-compose up` → 모든 서비스 healthy
   - `pytest tests/unit/test_path_guard.py` green
   - Golden 100건 CUSTODY.md 100% 기록

### Sprint 1 (2주) — Data Flywheel (plan Phase 1) — **한국어 PII 블로커 포함**
1. 피드백 UI (👍/👎 + 주관식 + 암시적 로그)
2. **[B3 한국어 PII]** Presidio + PORORO/KLUE-NER 이중 파이프라인
   - 한국어 회귀 스위트: 이름(한글) / 전화 / 주민번호 / 계좌 / 이메일 / 주소
   - Unit test 커버리지 ≥ 85%
3. LLM Augmenter: RAG 문서 → 합성 Q&A **1000건** (500/300/200 split)
   - **[B7]** 합성 데이터 작성자는 Golden 작성자와 disjoint (충돌 금지), 소스 문서 subset 분리
4. 세션 컨텍스트 DB + Langfuse session 연동
5. **[N3]** 데이터 보존/삭제 runbook v0 (`ops/data_retention.md`)
6. **Acceptance**:
   - 원시 로그 → 비식별화 split 재현
   - 한국어 PII 회귀 스위트 100% pass
   - LlamaIndex 쿼리 E2E → Langfuse trace 확인

### Sprint 2 (2주) — Evaluation Harness (plan Phase 2)
1. Ragas: Context Precision / Faithfulness / Answer Relevance
2. Custom judge: Style/Persona + **Readability Gate (v1 구현)**
3. HITL correlation: 수동 100건 vs Judge → Pearson ≥ 0.85
4. Hybrid router: deterministic → judge
5. Position/Verbosity bias: 순서 셔플 + self-consistency
6. **[B5 Gate-in 시그널]** HITL 의견 불일치 매트릭스 작성 + 리뷰
7. **Acceptance**:
   - Pearson ≥ 0.85 (**hard bar for Sprint 2.5 Go**)
   - relaxed gate: Pearson ≥ 0.80 + HITL spot-check — **Sprint 2 종료에만 허용되며, Sprint 2.5 Go-조건은 충족하지 못함**. relaxed 결과로 Sprint 2는 종료 가능하나 Sprint 2.5는 No-go로 기록되어 수동 프롬프트 이터레이션 지속.
   - 불일치 매트릭스 리뷰 승인 기록
   - 비용 대시보드에 월 누적 표시

### Sprint 2.5 — **[B5] DSPy Gate-in 결정 (신규)**
- **Go 조건**: 실제 (비-합성) feedback ≥ 500 turns + Pearson ≥ 0.85 + 불일치 매트릭스 리뷰 통과
- **No-go 시**: 수동 프롬프트 이터레이션 지속, Sprint 3 연기, Gate 조건 재평가
- 결정 기록: `.omc/plans/gate_in_decision.md` (작성자 / 리뷰어 / 승인)

### Sprint 3 (2~3주) — DSPy 파이프라인 (plan Phase 3) — **Gate-in 통과 시에만**
1. `dspy.Module` 래핑 (Retrieve → Summarize → Respond)
2. BootstrapFewShotWithRandomSearch 파일럿 → 베이스라인 수집
3. **[B1 경로 가드 집행]** 옵티마이저 진입점에서 `_path_guard.assert_not_golden(path)` 호출, CI에 `grep -r "data/golden" src/golden/optim/` 블록 룰
4. **[B2 Readability Gate 배치]**
   - Bootstrap 결과 → Readability Gate → 통과 시 승급
   - MIPROv2는 Sprint 3.5 이후 별도 게이트 후 도입
   - **실패 경로**: 모든 후보 실패 시 prior Bootstrap 승자 복귀, `readability_fail=true` 태깅, 자동 승급 금지, 알림
5. Semantic cache (Redis Vector, θ=0.98, **tenant/domain namespace 분리**)
6. **[B6 비용 통제]** 월 경보: 누적 지출 ≥ ₩4,000,000 (80%) 시 Slack + 자동 sample cap 축소
7. Weekly batch (KST 02:00 토요일, cap 500)
8. **Acceptance**:
   - Golden 통과율 Bootstrap 전 대비 **+10%p** (Sprint 2 baseline 기준, 명시)
   - Cache hit rate ≥ 60% (심야 batch 기준)
   - Path guard CI 통과 (의도적 위반 PR → 자동 reject 재현)
   - Readability Gate 실패 경로 시나리오 테스트 통과
   - **[v3 신규] Intra-tenant cache-poisoning adversarial test**: 동일 tenant/domain 내 의미-인접 한국어 쿼리 **20쌍** curated 세트(예: `환불 ↔ 반품 ↔ 교환`, `취소 ↔ 철회`, `분실 ↔ 도난` 등)에서 **false cache-hit = 0** 달성. per-domain θ 튜닝 실험 기록 (`configs/cache_theta_tuning.yaml`)

### Sprint 4 (2주) — CI/CD + 섀도우 (plan Phase 4-5) — **합성 트래픽 포함**
1. Promptfoo 회귀 (Golden + Adversarial) GitHub Actions
2. Slack webhook 자동 리포트
3. Langfuse 프롬프트 레지스트리 (Staging ↔ Production)
4. API Gateway 트래픽 분기 (내부 카나리 → 10%)
5. Auto-rollback: 👎 > 15% 또는 latency > 3s (5분 윈도)
6. **[B4 합성 트래픽]** locust 기반 `ops/traffic_simulator.py`
   - 제어 가능한 👎 rate / latency 주입
   - Staging에서 E2E 롤백 15분 이내 재현
7. **Acceptance**:
   - 의도적 bad prompt 배포 + 합성 트래픽으로 👎 20% 주입 → 15분 이내 자동 복구
   - Canary 10% 트래픽 라우팅 검증
   - 롤백 이벤트 Langfuse + Slack 기록

### Sprint 5+ — 상시 운영
1. Concept drift 탐지 (주간 트렌드 + anomaly)
2. 자동 재학습 트리거 (**사람 게이트 필수**, 순수 임계치 자동 트리거 금지 — 드리프트가 Golden 노후로 인한 경우 방지)
3. MIPROv2 별도 gate (Bootstrap 대비 A/B, rejection-rate telemetry 수집 후 결정)
4. 분기별 red team 데이터셋 갱신 + secret rotation drill
5. DSPy 버전 pinning + upstream diff 리뷰

---

## 파일 구조 (v2, B1/B7 반영)

```
/dataset/yjpark/golden/
├── plan.md
├── pyproject.toml
├── ruff.toml
├── docker-compose.yml
├── README.md
├── src/golden/
│   ├── rag/
│   ├── agents/
│   ├── guardrails/
│   │   ├── pii_presidio.py
│   │   ├── pii_korean.py           # [B3] PORORO / KLUE-NER
│   │   └── readability_gate.py     # [B2]
│   ├── eval/
│   ├── optim/
│   │   ├── _path_guard.py          # [B1] assert_not_golden
│   │   ├── bootstrap.py
│   │   └── miprov2.py              # Sprint 3.5+
│   ├── cache/
│   │   └── semantic_cache.py       # tenant/domain namespace [PRE-MORTEM #6]
│   ├── registry/
│   └── cli/
├── data/
│   ├── golden/
│   │   ├── CUSTODY.md              # [B7] 작성자/리뷰어/승인/해시
│   │   └── v0.1/
│   ├── train/
│   ├── dev/
│   └── test/
├── prompts/
├── tests/
│   ├── unit/
│   │   └── test_path_guard.py      # [B1]
│   ├── integration/
│   ├── e2e/
│   ├── adversarial/
│   ├── load/
│   │   └── test_traffic_sim.py     # [B4]
│   └── chaos/
├── ops/
│   ├── shadow_deploy.py
│   ├── auto_rollback.py
│   ├── traffic_simulator.py        # [B4]
│   ├── golden_audit.py             # [B7] 분기별 감사
│   ├── data_retention.md           # [N3]
│   ├── incident_runbook.md         # [Pre-mortem #2]
│   └── slack_report.py
├── configs/
│   ├── langfuse.yaml
│   ├── qdrant.yaml
│   ├── optim_schedule.yaml
│   └── budget.yaml                 # [B6] monthly_cap_krw: 5000000
├── .github/workflows/
│   └── ci.yml                      # [B1] grep guard: data/golden in optim
└── .omc/
    └── plans/
        ├── initial_plan_v1.md
        ├── initial_plan_v2.md
        └── gate_in_decision.md     # [B5] Sprint 2.5
```

---

## ADR v2

- **Decision**: Option C (Hybrid)
- **Drivers**: 컴플라이언스(self-host), 비용 통제(월 상한 ₩5M), 레이어별 best-of-breed
- **Alternatives considered (스틸맨 강화)**:
  - **Option A (LangChain + LangSmith + Milvus)** — 7-tool 통합 부담 해소, DSPy interop 내장, time-to-signal 최단. 기각 사유는 **유저 비례 과금 + Milvus 운영 복잡**. LangChain 락인/DSPy 간섭 주장은 실제로는 약한 근거 (철회).
  - **Option B (LlamaIndex 중심)** — LangGraph 부재, 차기 재평가.
- **Why chosen**: self-host 완전 제어 + DSPy 독립성 + 각 레이어 교체 가능.
- **Consequences**:
  - (+) 벤더 락인 최소, self-host 완전 제어, DSPy 순수성
  - (−) 통합 복잡도 ↑, 팀 내 복수 스택 지식 필요, 초기 세팅 2~4주
- **Follow-ups**:
  - Sprint 2.5: DSPy Gate-in 결정
  - Sprint 3.5: MIPROv2 vs Bootstrap A/B, rejection-rate 측정
  - Sprint 5+: Langfuse vs PromptLayer 재평가
  - 분기별: DSPy upstream diff 리뷰

## Budget (B6)

- **Monthly API cap**: ₩5,000,000 (~$3,500 USD, Finance 팀 사전 승인 필요)
- **Alert at 80%**: ₩4,000,000 (누적) → Slack + sample cap 자동 축소 (500 → 250)
- **Hard stop at 100%**: 월말까지 DSPy batch job 중단 (운영 prompt는 유지)
- **Review cadence**: 월말, Finance + Eng 합동 리뷰

## Data Retention / Deletion Policy (N3, v0 스텁)

- User feedback raw: 90일 보존 → 비식별화 후 영구 보존
- PII 원본: 수집 즉시 tokenize, 원본은 7일 내 폐기
- Right-to-erasure (PIPA/GDPR): 요청 → 72시간 내 처리, audit log 유지
- 상세: `ops/data_retention.md` (Sprint 1 완성)
