# Golden — Autonomous Agentic Chatbot 구현 계획 v1

> Source: `/dataset/yjpark/golden/plan.md` (마스터 플랜, 200+ 줄)
> Mode: `ralplan --deliberate` (PII/보안/production 위험 신호 감지)
> Current state: greenfield (`plan.md` + `.omc/state/`만 존재)

---

## RALPLAN-DR Summary

### Principles (5)
1. **데이터 격리 절대 원칙**: Golden dataset은 DSPy 옵티마이저에 절대 노출되지 않음 (물리/논리 분리)
2. **PII-First Compliance**: 수집~폐기 전 단계에서 Presidio 비식별화, 컴플라이언스 사전 승인 필수
3. **사람-읽기 가능 프롬프트**: Reward hacking으로 생성된 난독화(gibberish) 프롬프트는 배포 게이트에서 차단
4. **관측 가능한 자율성**: 모든 자동화 단계(최적화/평가/배포)는 trace + metric으로 추적 가능
5. **점진적 배포, 무승인 롤백**: shadow → canary(10%) → prod, 임계치(👎>15% or latency>3s) 위반 시 자동 회귀

### Decision Drivers (top 3)
1. **엔터프라이즈 컴플라이언스** — PII/보안/감사 요구 → 자체 호스팅 가능한 오픈소스 우선
2. **운영 비용 통제** — DSPy × 평가 하네스 조합 시 API 비용 폭증 → 캐싱 + 샘플링 + 심야 배치
3. **팀 학습 곡선 / 유지보수성** — DSPy·Ragas는 신기술 → 기존 Python/LangGraph 생태계와 호환

### Viable Options (>=2)

**Option A — LangChain + LangSmith + Milvus (기존 생태계 통합형)**
- Pros: LangGraph 내장, LangSmith 트레이싱 기본 통합, 커뮤니티 최대
- Cons: LangSmith 유저당 $39/월 (엔터프라이즈 스케일 부담), LangChain 락인, Milvus 운영 복잡

**Option B — LlamaIndex + Langfuse + Qdrant (RAG 특화 + self-host)**
- Pros: RAG 성능 최적화, Langfuse 무제한 유저 self-host, Qdrant 페이로드 필터링 유연
- Cons: 멀티 에이전트 프레임워크가 LangGraph 대비 약함, 한국어 학습 리소스 적음

**Option C (권장) — Hybrid: LlamaIndex(RAG) + LangGraph(오케) + Langfuse(관측) + Qdrant(VDB) + DSPy(최적화) + Ragas(평가) + Promptfoo(CI/CD)**
- Pros: 레이어별 best-of-breed, 전 구성요소 self-host 가능, DSPy 독립성 유지, 벤더 락인 최소
- Cons: 통합 복잡도 ↑, 초기 세팅 2~4주, 팀 내 기술 스택 지식 다중화 필요

**Invalidation 사유**:
- Option A: LangSmith 유저당 과금이 다수 PM/QA 조직에서 비용 폭증 + LangChain 락인이 DSPy 모듈 독립성 침해
- Option B: LangGraph 부재로 Phase 3의 multi-hop agent 오케스트레이션 구현 난이도 급증

### Pre-mortem (deliberate mode, 3 scenarios)
1. **Reward Hacking**: DSPy가 점수 위주 최적화로 gibberish 프롬프트 생성 → SOTA 점수에도 UX 악화
   - Mitigation: **Readability Gate** (배포 직전 LLM judge가 "인간이 읽고 이해 가능한가?" 검증) + Golden set 인간 스팟체크 + 변수명 시그니처 컨벤션
2. **PII 유출 사고**: 비식별화 누락 또는 LLM 출력 PII → 법적/컴플라이언스 리스크
   - Mitigation: **Presidio 파이프라인 unit test 80%+ 커버리지** + 출력 가드레일 + 월 1회 샘플링 QA + 사고 대응 runbook
3. **API 비용 폭증**: Optimizer × 평가 조합이 1회 최적화에 수천 호출 → 수십~수백만원/월
   - Mitigation: **Semantic Cache (Redis Vector, θ=0.98)** + sample cap 500건 + 주말 심야 batch + 월 예산 알림(임계치 80%)

### Expanded Test Plan
- **Unit**: PII regex/Presidio 매처, 캐시 hit/miss 라우팅, Ragas 메트릭 래퍼, readability gate 판정
- **Integration**: DSPy 모듈 → LLM endpoint → Langfuse trace 전 구간 plumbing + Qdrant 필터 쿼리
- **E2E**: Golden dataset 통과율 회귀 (Promptfoo), 섀도우 배포 → 자동 롤백 시나리오
- **Adversarial**: Red team 50~100건 (탈옥 / PII-leak / prompt injection) 전량 차단 확인
- **Observability**: Langfuse trace에 `session_id / prompt_version / cost / latency / cache_hit` 기록

---

## 권장 경로: Option C — 단계별 구현 계획

### Sprint 0 (2주) — 인프라 + 골든 셋
1. 프로젝트 스캐폴드: `pyproject.toml`, `ruff`, `pytest`, pre-commit
2. Infra docker-compose: Langfuse + Qdrant + Redis (Vector)
3. Golden dataset v0.1 수동 작성 **100건** (비즈니스 필수 50 + 적대적 50)
4. RAG 소스 식별 + LlamaIndex 초기 인덱싱 PoC
5. Acceptance: `docker-compose up` → Langfuse dashboard + Qdrant collection 생성 확인

### Sprint 1 (2주) — Data Flywheel (plan Phase 1)
1. 피드백 UI 스켈레톤 (👍/👎 + 주관식 + 암시적 로그: copy/dwell/재검색)
2. Presidio 기반 PII 마스킹 파이프라인 + unit test (이름/전화/주민번호/계좌)
3. LLM Augmenter: RAG 문서 → 합성 Q&A **1000건** (train 500 / dev 300 / test 200)
4. 세션 컨텍스트 DB 스키마 + Langfuse session 연동
5. Acceptance: 원시 로그 → 비식별화된 train/dev/test split 재현 가능, 100% PII regex 통과

### Sprint 2 (2주) — Evaluation Harness (plan Phase 2)
1. Ragas 메트릭 통합: Context Precision / Faithfulness / Answer Relevance
2. Custom judge: Style/Persona Match + **Readability Gate**
3. HITL correlation harness: 수동 평가 100건 vs LLM Judge → Pearson ≥ 0.85 목표
4. Hybrid router: deterministic(regex) → judge(LLM) 2단계
5. Position/Verbosity bias 방어: 순서 셔플 + self-consistency
6. Acceptance: judge와 HITL Pearson ≥ 0.85, 비용 레포트 대시보드

### Sprint 3 (2~3주) — DSPy 파이프라인 (plan Phase 3)
1. `dspy.Module` 래핑: Retrieve → Summarize → Respond (multi-hop)
2. BootstrapFewShotWithRandomSearch 파일럿 + 점수 베이스라인 수집
3. Semantic caching (Redis Vector, θ=0.98) — 5단계 라우팅 구현
4. Weekly batch job (심야 KST 02:00, sample cap 500)
5. Acceptance: Golden set 통과율 기존 대비 +10%p, API 비용 캐시 hit률 ≥ 60%

### Sprint 4 (2주) — CI/CD + 섀도우 (plan Phase 4-5)
1. Promptfoo 회귀 테스트 (Golden + Adversarial) GitHub Actions
2. Slack webhook 자동 리포트 (버전 diff + 통과율 + 가드레일 결과)
3. Langfuse 프롬프트 레지스트리 (Staging ↔ Production)
4. API Gateway 트래픽 분기 (내부 카나리 → 10% 공개)
5. Auto-rollback 트리거: 👎 rate > 15% 또는 latency > 3s (5분 윈도)
6. Acceptance: 롤백 시나리오 E2E 테스트 통과 (의도적 bad prompt 배포 → 15분 이내 자동 복구)

### Sprint 5+ — 상시 운영
1. Concept drift 탐지 (주간 지표 트렌드 + anomaly)
2. 자동 재학습 트리거 (임계치 하회 시 Phase 1~3 재가동)
3. MIPROv2 도입 + Bootstrap 대비 A/B
4. 분기별 red team 데이터셋 갱신

---

## 파일 구조 (Sprint 0 스켈레톤)

```
/dataset/yjpark/golden/
├── plan.md                          # 기존 마스터 플랜
├── pyproject.toml
├── ruff.toml
├── docker-compose.yml               # Langfuse + Qdrant + Redis
├── README.md
├── src/golden/
│   ├── __init__.py
│   ├── rag/                         # LlamaIndex 인덱서/리트리버
│   ├── agents/                      # LangGraph + dspy.Module 파이프라인
│   ├── guardrails/                  # PII, readability, safety
│   ├── eval/                        # Ragas + custom judges + HITL harness
│   ├── optim/                       # DSPy optimizers + scheduler
│   ├── cache/                       # Semantic cache (Redis Vector)
│   ├── registry/                    # Langfuse prompt sync
│   └── cli/
├── data/
│   ├── golden/                      # 엄격 격리 (별도 access key)
│   ├── train/
│   ├── dev/
│   └── test/
├── prompts/                         # Langfuse와 양방향 sync
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── adversarial/
├── ops/
│   ├── shadow_deploy.py
│   ├── auto_rollback.py
│   └── slack_report.py
├── configs/
│   ├── langfuse.yaml
│   ├── qdrant.yaml
│   └── optim_schedule.yaml
└── .omc/
```

---

## ADR 초안

- **Decision**: Option C (Hybrid: LlamaIndex + LangGraph + Langfuse + Qdrant + DSPy + Ragas + Promptfoo)
- **Drivers**: 컴플라이언스(self-host), 비용 통제, 레이어별 best-of-breed, DSPy 독립성
- **Alternatives considered**: A (LangChain 통합) — 비용/락인으로 기각, B (LlamaIndex 중심) — multi-agent 약점으로 기각
- **Why chosen**: 각 레이어의 독립 교체 가능성과 self-host 컴플라이언스가 엔터프라이즈 요구사항과 일치
- **Consequences**:
  - (+) 벤더 락인 최소, self-host 완전 제어, DSPy 순수성 보존
  - (−) 초기 세팅 2~4주 오버헤드, 팀 내 복수 스택 지식 필요, 통합 문서화 부담
- **Follow-ups**:
  - Sprint 0 종료 시 Langfuse vs PromptLayer 재평가
  - Sprint 3 종료 시 MIPROv2 도입 검토 (현재는 BootstrapFewShotWithRandomSearch 우선)
  - PII 스캐너를 Presidio 외 한국어 특화(PORORO 등) 추가 평가
