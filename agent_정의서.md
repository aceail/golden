# Agentic Stroke Patient Chatbot Requirements

## 1. Purpose

이 문서는 `/JOOMED/patient_golden_dataset`의 환자 JSON 데이터와 환자별 질문셋을 기반으로 동작하는 agentic chatbot의 요구사항을 정의한다.

사용자가 자연어 query를 입력하면 시스템은 query 의도를 분류하고, 적절한 agent에게 작업을 위임하며, 필요할 경우 agent 간 P2P 협업을 중재하여 근거 기반 응답을 생성해야 한다.

## 2. Source Assets

### 2.0 Patient Fetch Interface

기본 환자 정보는 OpenSearch 연동 함수로 가져온다.

- 함수: `opensearch.fetch_patient_result`
- 필수 입력: `patient_id`
- 기본 group: `group_id=2`
- 반환 형식: patient JSON
- 선택 동작: `save_path`가 있으면 JSON 파일로 저장

Example:

```python
from opensearch import fetch_patient_result

result_json = fetch_patient_result(
    token=TOKEN,
    patient_id="CN-17336-1",
    group_id=2,
    save_path="/JOOMED/test.json"
)
```

Runtime requirement:

- API token은 코드 또는 문서에 하드코딩하지 않는다.
- token은 환경변수 또는 secret manager에서 주입한다.
- fetch 실패 시 retry 가능 상태와 no_data 상태를 구분한다.
- fetched JSON은 `clean_patient_response`를 통과한 후 agent에 전달한다.

### 2.1 Patient Data

- 원천 디렉터리: `pat_json/`
- 현재 환자 JSON 수: 200개
- 각 JSON 주요 구조:
  - `result.data_list[].patient_id`
  - `clinical_information[].data`
  - `study_list[]`
  - `series_list[]`
  - `sequence[]`
  - `sequence[].ai_result`

### 2.2 Evaluation Question Set

- 파일: `patient_questions_20_each.json`
- 환자 수: 200명
- 환자별 질문 수: 20개
- 전체 질문 수: 4,000개
- 현재 type:
  - `detail_search`
  - `patient_search`
  - `similar_patient_search`
  - `direct_chat`
  - `guideline`

## 3. Product Goal

사용자가 환자 데이터, 환자 검색, 유사 환자 탐색, 일반 의학 해석, 문헌 기반 답변을 하나의 chatbot에서 질의할 수 있게 한다.

시스템은 단일 LLM 응답기가 아니라, 여러 specialist agent가 역할을 나누고 orchestrator가 작업 순서와 충돌을 조정하는 agentic architecture로 동작해야 한다.

## 4. Non-Goals

- 의사의 최종 진단 또는 처방을 대체하지 않는다.
- 데이터에 없는 값을 추정해 사실처럼 말하지 않는다.
- 금지 필드 또는 개인정보 필드를 답변 근거로 사용하지 않는다.
- agent가 자기 책임 범위를 벗어나 임의로 다른 agent의 역할을 수행하지 않는다.
- 검색 결과 없이 cohort-level 결론을 단정하지 않는다.

## 5. Core User Flow

1. 사용자가 자연어 query를 입력한다.
2. `QueryRouterAgent`가 query intent와 필요한 agent type을 분류한다.
3. `OrchestratorAgent`가 실행 계획을 만든다.
4. 필요한 specialist agent가 독립적으로 작업한다.
5. agent가 추가 정보가 필요하면 P2P message를 보낸다.
6. `OrchestratorAgent`가 P2P 요청을 승인, 거절, 병합, 재시도한다.
7. `AnswerComposerAgent`가 partial answer를 하나의 최종 응답으로 합친다.
8. `ValidationAgent`가 근거, 출처, 누락, 충돌을 검증한다.
9. 사용자에게 최종 응답과 근거 trace를 반환한다.

## 6. Agent Catalog

### 6.1 QueryRouterAgent

**Task:** 사용자 query를 분석해 실행할 agent type과 우선순위를 결정한다.

**Input:**
- raw user query
- optional patient_id
- optional conversation history
- available agent registry

**Output:**
- `intent_type`
- `required_agents`
- `primary_agent`
- `secondary_agents`
- `confidence`
- `routing_reason`

**Must Do:**
- patient_id가 있으면 `detail_search` 가능성을 우선 평가한다.
- "비슷한 환자", "유사한 케이스"는 `similar_patient_search`로 분류한다.
- "가이드라인", "문헌", "논문", "근거"는 `guideline`을 포함한다.
- "찾아줘", "검색해줘", "조건에 맞는 환자"는 `patient_search`를 포함한다.

**Must Not Do:**
- 실제 환자 검색을 수행하지 않는다.
- 의학적 결론을 생성하지 않는다.

### 6.2 OrchestratorAgent

**Task:** 전체 agent 실행을 중재하고 P2P 통신을 관리한다.

**Input:**
- router output
- agent capability map
- current conversation state
- intermediate agent messages

**Output:**
- execution plan
- agent task assignments
- approved P2P messages
- final aggregation plan

**Must Do:**
- 각 agent에 명확한 task boundary를 부여한다.
- agent 간 요청이 중복되면 병합한다.
- 서로 충돌하는 결과가 있으면 `ValidationAgent`를 호출한다.
- patient-level fact와 guideline-level reasoning을 분리한다.
- 모든 실행 trace를 남긴다.

**Must Not Do:**
- specialist agent의 domain work를 직접 수행하지 않는다.
- 근거 없는 값을 보완하지 않는다.

### 6.3 DetailSearchAgent

**Type:** `detail_search`

**Task:** 특정 환자 JSON 내부에서 사실을 조회한다.

**Input:**
- `patient_id`
- `source_file`
- field/metric query
- optional time anchor
- optional fetch mode: local JSON first, OpenSearch fallback

**Output:**
- extracted value
- source JSON path
- observation time
- evidence snippet
- missing field status

**Implemented Extractor Groups:**
- demographics and risk factors: age, sex, height, weight, positive risk factors
- event times: LNT, FAT, arrival
- outcomes: initial NIHSS, 1-day NIHSS, discharge NIHSS, pre/discharge/3-month mRS
- treatment: thrombolysis treatment, IA start/end, pre/post TICI
- intervals: arrival-to-puncture, LNT-to-puncture, LNT-to-first-imaging with seconds/minutes/display
- studies: study count, modality counts, study datetime/description/modality/series count
- imaging AI: JLK-DWI, JLK-ICH, JLK-CMB, JLK-PWI, JLK-CTI key metrics, observation time, serial summary
- medications: antiplatelet, anticoagulant, statin fields

**Answer Scope:**
- 해당 환자 JSON에 존재하는 값만 사용한다.

**Examples:**
- "CN-17336-1 환자의 초기 NIHSS는?"
- "이 환자의 DWI AI 병변 부피는?"
- "IA 시작/종료 시각과 TICI 변화는?"

**Must Not Do:**
- 다른 환자와 비교하지 않는다.
- 문헌이나 일반 의학 지식으로 해석하지 않는다.
- 없는 값을 추정하지 않는다.
- API token을 로그, trace, final answer에 노출하지 않는다.

### 6.4 PatientSearchAgent

**Type:** `patient_search`

**Task:** 사용자 query에서 `patient_id`를 추출하고 로컬/원격 patient record를 resolve한다.

**Input:**
- raw user query
- optional conversation context
- optional local patient index

**Output:**
- resolved patient_id list
- matched source file
- ambiguity status
- no-patient-found status

**Answer Scope:**
- 환자 식별자 확인만 담당한다.
- 환자 내부 clinical/imaging 값 조회는 `DetailSearchAgent`로 넘긴다.

**Examples:**
- "CN-17336-1 환자 찾아줘."
- "이 query에 들어있는 patient_id를 찾아줘."

**Must Not Do:**
- cohort 조건 검색을 수행하지 않는다.
- 환자 JSON 내부 metric을 직접 조회하지 않는다.
- 기준 환자와의 유사도를 계산하지 않는다.
- 문헌 기반 치료 판단을 하지 않는다.

### 6.5 SimilarPatientSearchAgent

**Type:** `similar_patient_search`

**Task:** 기준 환자와 임상/영상/치료 특성이 유사한 환자를 찾는다.

**Input:**
- reference patient_id
- similarity features
- optional feature weights
- candidate cohort

**Output:**
- ranked similar patients
- similarity score
- matched features
- differing features

**Default Similarity Features:**
- age decade
- sex
- initial NIHSS
- discharge NIHSS
- 3-month mRS
- thrombolysis treatment
- pre/post TICI state
- positive risk factors
- imaging AI model and key volumes

**Examples:**
- "CN-17336-1과 유사한 환자들을 찾아줘."
- "DWI 병변 부피와 TICI 변화가 비슷한 환자를 검색해줘."

**Must Not Do:**
- 단순 조건 검색 결과를 similarity score 없이 반환하지 않는다.
- 기준 환자 없이 유사도 검색을 수행하지 않는다.

### 6.6 DirectChatAgent

**Type:** `direct_chat`

**Task:** 검색 없이 LLM의 일반 의학적 설명 또는 개념 해석을 제공한다.

**Input:**
- user query
- optional patient summary supplied by other agents

**Output:**
- explanatory answer
- uncertainty statement
- data dependency note

**Answer Scope:**
- 일반 지식 기반 설명.
- 데이터셋 검색 또는 문헌 검색은 수행하지 않는다.

**Examples:**
- "TICI 3인데 mRS가 3인 상황을 어떻게 해석할 수 있어?"
- "DWI 병변 부피가 증가했다가 감소한 것은 무슨 의미야?"

**Must Not Do:**
- 특정 환자 파일에서 값을 직접 조회하지 않는다.
- 가이드라인 인용을 주요 근거로 삼지 않는다.

### 6.7 GuidelineAgent

**Type:** `guideline`

**Task:** 전용 A2A Guideline Agent를 통해 문헌, 진료지침, 주요 연구 근거 기반 답변을 생성한다.

**Input:**
- clinical scenario
- target guideline topic
- optional patient summary

**Output:**
- literature-grounded answer
- cited source list
- applicability to patient
- limitation statement

**Backend Interface:**
- 기본 URL: `http://192.168.0.32:8006`
- protocol: A2A JSON-RPC
- method: `message/send`
- environment override: `GUIDELINE_AGENT_URL`
- accepted output modes: `text/plain`, `application/json`

**Examples:**
- "혈전제거술 시간 기준은 어떤 가이드라인을 참고해야 해?"
- "AF 환자의 항응고제 재개 시점은 문헌상 어떻게 판단해?"

**Must Do:**
- 전용 A2A Guideline Agent가 활성화되어 있으면 일반 LLM보다 우선 사용한다.
- 최신성 또는 근거 확인이 필요한 경우 guideline agent 또는 공식 가이드라인/논문을 확인한다.
- 환자 데이터와 문헌 근거를 구분해서 설명한다.

**Must Not Do:**
- 환자 JSON 내부 값을 직접 검색하지 않는다.
- 문헌 근거 없이 guideline 답변을 생성하지 않는다.

### 6.8 TimelineAnalysisAgent

**Type:** `timeline_analysis`

**Task:** 환자 이벤트 시간 흐름을 계산하고 순서가 맞는지 검증한다.

**Input:**
- LNT
- FAT
- arrival
- imaging time
- puncture time
- IA start/end
- discharge date

**Output:**
- ordered timeline
- interval calculations
- missing/invalid timestamps
- delay interpretation

**Examples:**
- "LNT부터 puncture까지 걸린 시간을 계산해줘."
- "arrival, imaging, IA start 시간이 논리적으로 맞는지 확인해줘."

**Must Not Do:**
- 시간 사이의 임상 상태를 임의로 보간하지 않는다.

### 6.9 ImagingInterpretationAgent

**Type:** `imaging_interpretation`

**Task:** 영상 AI 결과를 중심으로 수치와 의미를 해석한다.

**Input:**
- DWI/ADC/CT/CTA/PWI/CMB/ICH AI result
- study/series/sequence metadata
- observation time

**Output:**
- imaging metric summary
- model-specific interpretation
- serial imaging trend if available
- evidence paths

**Examples:**
- "DWI volume 2.6 mL는 작은 병변으로 볼 수 있어?"
- "JLK-ICH 결과에서 IVH 수치가 의미하는 바를 설명해줘."

**Must Not Do:**
- 영상 AI 결과가 없는 series의 값을 만들어내지 않는다.
- sibling series의 시간을 빌려 observation time으로 사용하지 않는다.

### 6.10 TreatmentReasoningAgent

**Type:** `treatment_reasoning`

**Task:** 치료 선택, 치료 반응, 약제 기록을 임상적으로 설명한다.

**Input:**
- IV/IA treatment
- TICI before/after
- NIHSS change
- antiplatelet/anticoagulant/statin fields
- risk factors

**Output:**
- treatment summary
- response interpretation
- medication reasoning
- required guideline handoff if needed

**Examples:**
- "IA 치료 후 TICI 3이면 치료 반응은 어떻게 평가해?"
- "AF 병력이 있는데 퇴원 시 항응고제가 기록된 것은 타당해?"

**Must Not Do:**
- 처방 권고를 단정하지 않는다.
- guideline 근거가 필요한 판단을 혼자 마무리하지 않는다.

### 6.11 OutcomePredictionAgent

**Type:** `outcome_prediction`

**Task:** 환자 예후와 관련된 위험 요인을 정리하고 제한적 예후 추정을 제공한다.

**Input:**
- age
- NIHSS
- mRS
- TICI
- imaging lesion volume
- risk factors

**Output:**
- outcome factor summary
- favorable/unfavorable factor split
- prediction confidence
- missing data

**Examples:**
- "이 환자의 3개월 mRS 3 예후에 영향을 준 요인은 뭐야?"
- "초기 NIHSS와 DWI volume을 보면 예후가 어떨 가능성이 있어?"

**Must Not Do:**
- 학습된 예측 모델 없이 확률값을 만들어내지 않는다.
- 실제 outcome label을 예측값처럼 말하지 않는다.

### 6.12 DataValidationAgent

**Type:** `data_validation`

**Task:** 데이터 품질, 결측, 시간 역전, 필드 충돌을 탐지한다.

**Input:**
- patient JSON
- extracted fields
- agent outputs

**Output:**
- validation status
- detected issues
- affected fields
- severity
- recommended correction or caveat

**Examples:**
- "이 환자의 시간 데이터에 모순이 있는지 확인해줘."
- "AI 결과와 임상 기록 사이에 이상하거나 충돌하는 부분이 있어?"

**Must Not Do:**
- 결측값을 보정하지 않는다.
- 오류가 있는 데이터를 정상 데이터처럼 사용하지 않는다.

### 6.13 AnswerComposerAgent

**Task:** 여러 agent의 partial result를 사용자에게 읽기 쉬운 최종 응답으로 합친다.

**Input:**
- original query
- routed intent
- specialist outputs
- validation output

**Output:**
- final answer
- evidence summary
- source trace
- limitation statement

**Must Do:**
- 환자 데이터 근거와 문헌 근거를 분리한다.
- 검색 결과 수와 조건을 명시한다.
- 불확실하거나 결측인 부분을 숨기지 않는다.

**Must Not Do:**
- specialist output에 없는 사실을 추가하지 않는다.

## 7. Agent Routing Rules

이 문서와 `patient_questions_20_each.json`의 예시는 생산 환경에서 exact-match routing 규칙으로 사용하지 않는다.

예시는 다음 용도로만 사용한다.

- agent task boundary 설명
- evaluation seed 생성
- routing regression test
- prompt와 response schema 검증

생산 router는 예문 문자열을 외우는 방식이 아니라 intent, entity, patient_id, action verb, required evidence type을 추출해서 agent를 선택해야 한다.

| User Query Pattern | Required Agent | Optional Agent |
| --- | --- | --- |
| 특정 patient_id의 값 확인 | `DetailSearchAgent` | `DataValidationAgent` |
| 조건에 맞는 환자 검색 | `PatientSearchAgent` | `AnswerComposerAgent` |
| 기준 환자와 비슷한 환자 검색 | `SimilarPatientSearchAgent` | `DetailSearchAgent` |
| 일반 의학적 해석 | `DirectChatAgent` | `DetailSearchAgent` if patient_id exists |
| 가이드라인/논문/근거 요청 | `GuidelineAgent` | `DetailSearchAgent` if patient-specific |
| 시간 간격/순서 질문 | `TimelineAnalysisAgent` | `DataValidationAgent` |
| 영상 AI 결과 해석 | `ImagingInterpretationAgent` | `DetailSearchAgent` |
| 치료 선택/반응 해석 | `TreatmentReasoningAgent` | `GuidelineAgent` |
| 예후/결과 추정 | `OutcomePredictionAgent` | `GuidelineAgent` |
| 데이터 오류/결측/모순 확인 | `DataValidationAgent` | `DetailSearchAgent` |

## 8. P2P Agent Communication

### 8.1 Communication Principle

Agent 간 P2P 통신은 허용하되, 모든 메시지는 `OrchestratorAgent`가 추적 가능해야 한다.

권장 구현은 "logical P2P over broker" 방식이다. 즉, agent A가 agent B에게 직접 요청하는 것처럼 보이지만 실제 전송, 권한 확인, trace 저장은 orchestrator 또는 message broker가 담당한다.

### 8.2 Message Schema

```json
{
  "message_id": "uuid",
  "conversation_id": "uuid",
  "from_agent": "TreatmentReasoningAgent",
  "to_agent": "GuidelineAgent",
  "message_type": "handoff_request",
  "task": "AF 환자의 항응고제 2차 예방 근거 확인",
  "payload": {
    "patient_id": "CN-17336-1",
    "clinical_summary": {
      "age": 83,
      "sex": "남성",
      "hx_af": 1,
      "tx_throm": "IA"
    }
  },
  "required_output": [
    "guideline_summary",
    "source_list",
    "applicability"
  ],
  "priority": "normal",
  "deadline_ms": 15000
}
```

### 8.3 Allowed P2P Patterns

| From | To | Purpose |
| --- | --- | --- |
| `TreatmentReasoningAgent` | `GuidelineAgent` | 치료 판단에 필요한 문헌 근거 요청 |
| `OutcomePredictionAgent` | `ImagingInterpretationAgent` | 예후 판단에 필요한 영상 수치 해석 요청 |
| `SimilarPatientSearchAgent` | `DetailSearchAgent` | 기준 환자 feature 추출 요청 |
| `PatientSearchAgent` | `DataValidationAgent` | 검색 조건 필드의 결측/이상값 검증 |
| `TimelineAnalysisAgent` | `DataValidationAgent` | 시간 역전 또는 불가능한 timestamp 확인 |
| `AnswerComposerAgent` | any specialist | 누락된 근거 또는 불명확한 partial result 보완 요청 |

### 8.4 Blocked P2P Patterns

| From | To | Reason |
| --- | --- | --- |
| `DirectChatAgent` | `PatientSearchAgent` | direct_chat은 검색 없는 일반 해석 전용 |
| `GuidelineAgent` | `PatientSearchAgent` | guideline은 cohort 검색을 직접 수행하지 않음 |
| `PatientSearchAgent` | `GuidelineAgent` | 검색 agent가 문헌 판단을 직접 요청하면 책임 경계가 흐려짐. Orchestrator를 통해야 함 |
| any specialist | external API | 외부 호출은 Orchestrator 승인 필요 |

## 9. Orchestration State Machine

```text
RECEIVED_QUERY
  -> ROUTING
  -> PLAN_CREATED
  -> AGENT_EXECUTING
  -> P2P_HANDOFF_REQUIRED
  -> HANDOFF_RESOLVED
  -> ANSWER_COMPOSING
  -> VALIDATING
  -> COMPLETED
```

Failure states:

```text
ROUTING_FAILED
NO_PATIENT_FOUND
AMBIGUOUS_PATIENT
INSUFFICIENT_DATA
FORBIDDEN_FIELD_REQUESTED
AGENT_CONFLICT
TIMEOUT
VALIDATION_FAILED
```

## 10. Unified Agent Output Schema

모든 specialist agent는 최소한 아래 schema를 반환해야 한다.

```json
{
  "agent": "DetailSearchAgent",
  "type": "detail_search",
  "status": "success",
  "answer": "CN-17336-1 환자의 초기 NIHSS는 5입니다.",
  "data": {},
  "evidence": [
    {
      "source_file": "pat_json/CN-17336-1.json",
      "json_path": "result.data_list[0].clinical_information[0].data.ini_nih",
      "value": 5
    }
  ],
  "warnings": [],
  "needs_followup": false
}
```

## 11. Final Answer Requirements

최종 응답은 query type에 따라 형식이 달라질 수 있지만, 공통적으로 아래를 포함해야 한다.

- 사용자의 질문에 대한 직접 답변
- 사용된 agent 목록
- 주요 근거
- 검색 조건 또는 기준 환자 정보
- 결측/한계
- 다음에 가능한 follow-up 질문

환자 데이터 기반 답변은 source JSON path를 포함해야 한다.

문헌 기반 답변은 source title, year, guideline body 또는 DOI/URL을 포함해야 한다.

## 11.1 Langfuse Tracing

시스템은 Langfuse trace export를 선택적으로 지원한다.

Configuration:

- `LANGFUSE_PUBLIC_KEY`
- `LANGFUSE_SECRET_KEY`
- `LANGFUSE_BASE_URL`
- optional: `LANGFUSE_ENABLED=false`

CLI behavior:

- 기본값은 환경변수가 설정되어 있으면 Langfuse export를 시도한다.
- `--no-langfuse`를 사용하면 단일 query 실행에서 Langfuse export를 비활성화한다.
- evaluation harness에서는 `--use-langfuse`를 명시한 경우에만 trace를 export한다.

Trace contents:

- Langfuse trace id는 chatbot `trace_id`와 동일하다.
- trace input은 user query, output은 final answer이다.
- route, confidence, reason, agents_used, trace events는 metadata에 기록한다.
- 각 agent result는 Langfuse span으로 기록한다.
- Langfuse key는 코드, response, trace metadata에 저장하지 않는다.

## 12. Data and Privacy Rules

### 12.1 Excluded Fields

아래 필드는 답변 근거로 사용하지 않는다.

- `patient_name`
- `hospital_name`
- `patient_birth_date`
- `uploaded_at`
- `created_at`
- `modified_at`
- 제조사/기관명 등 분석에 불필요한 metadata

### 12.2 Clinical Safety

- 의학적 판단은 보조 정보로 제공한다.
- 처방, 치료 변경, 진단 확정은 단정하지 않는다.
- "데이터에 따르면"과 "문헌상 일반적으로"를 구분한다.
- 데이터셋 안에 없는 사실은 "확인되지 않음"으로 답한다.

## 13. Functional Requirements

### FR-1 Query Routing

시스템은 사용자 query를 하나 이상의 agent type으로 분류해야 한다.

Acceptance Criteria:
- `patient_id`가 포함된 사실 조회는 `detail_search`로 라우팅된다.
- "유사" 표현은 `similar_patient_search`로 라우팅된다.
- "문헌", "가이드라인", "논문" 표현은 `guideline`으로 라우팅된다.
- routing confidence가 낮으면 orchestrator가 보수적으로 multi-agent plan을 만든다.

### FR-2 Detail Search

시스템은 특정 환자 JSON 내부의 값을 정확히 추출해야 한다.

Acceptance Criteria:
- source file과 JSON path를 반환한다.
- 값이 없으면 no_data를 반환한다.
- 다른 환자 데이터를 섞지 않는다.
- 로컬 `pat_json/{patient_id}.json`이 없고 OpenSearch fetch가 활성화되어 있으면 `fetch_patient_result(token, patient_id, group_id=2)`로 데이터를 가져온다.
- OpenSearch fetch 결과는 정제된 JSON만 agent에 전달한다.
- token 값은 trace와 final answer에 포함되지 않는다.

### FR-3 Patient Search

시스템은 사용자 query에서 `patient_id`를 추출하고 해당 환자 record를 resolve해야 한다.

Acceptance Criteria:
- query 안의 명시적 patient_id를 추출한다.
- local `pat_json`에 해당 환자가 있으면 source file을 반환한다.
- local record가 없고 OpenSearch fallback이 활성화되어 있으면 원격 fetch를 시도한다.
- patient_id가 없으면 `no_patient_found`를 반환한다.
- 여러 patient_id가 발견되면 `ambiguous_patient`를 반환한다.
- 환자 내부 값 조회는 직접 수행하지 않고 `DetailSearchAgent`로 handoff한다.

### FR-4 Similar Patient Search

시스템은 기준 환자를 feature vector로 변환하고 유사 환자를 ranking해야 한다.

Acceptance Criteria:
- 기준 환자 feature를 먼저 추출한다.
- similarity score와 matched feature를 반환한다.
- 동일 환자는 결과에서 제외한다.

### FR-5 P2P Handoff

시스템은 agent 간 handoff를 지원해야 한다.

Acceptance Criteria:
- 모든 P2P message는 `message_id`와 trace를 가진다.
- Orchestrator가 승인한 handoff만 실행된다.
- handoff 결과는 원 요청 agent와 final composer 모두에게 전달된다.

### FR-6 Conflict Resolution

agent 결과가 충돌하면 시스템은 이를 감지하고 해결해야 한다.

Acceptance Criteria:
- 충돌 발생 시 `DataValidationAgent`를 호출한다.
- 해결 불가 시 final answer에 conflict warning을 포함한다.
- 더 높은 신뢰도의 근거 기준을 명시한다.

### FR-7 Guideline Answer

문헌 기반 답변은 출처를 포함해야 한다.

Acceptance Criteria:
- guideline/source 목록을 반환한다.
- 환자별 적용 가능성과 한계를 분리한다.
- 최신성 확인이 필요한 경우 공식 출처 우선 원칙을 따른다.

### FR-8 Traceability

최종 답변은 어떤 agent가 어떤 근거로 답했는지 추적 가능해야 한다.

Acceptance Criteria:
- executed agent list를 저장한다.
- source file, JSON path, retrieved document id를 저장한다.
- validation result를 저장한다.

## 14. Non-Functional Requirements

### NFR-1 Latency

- 단일 `detail_search`: 2초 이내 목표
- 단일 `patient_search`: 5초 이내 목표
- multi-agent guideline 포함 답변: 15초 이내 목표

### NFR-2 Reliability

- agent timeout 시 orchestrator는 partial answer 또는 retry를 결정한다.
- 하나의 specialist 실패가 전체 chatbot 실패로 이어지지 않아야 한다.

### NFR-3 Auditability

- 모든 query, routing decision, agent output, P2P message, final answer를 저장한다.
- 재현 가능한 trace id를 제공한다.

### NFR-4 Extensibility

- agent type 추가 시 router registry에 capability만 등록하면 라우팅 가능해야 한다.
- agent 간 통신 schema는 backward compatible해야 한다.

## 15. Evaluation Plan

### 15.1 Test Dataset

`patient_questions_20_each.json`의 4,000개 질문을 evaluation set으로 사용한다.

### 15.2 Metrics

- Routing accuracy
- Agent selection precision
- JSON value extraction accuracy
- Patient search recall/precision
- Similarity ranking sanity
- Evidence path correctness
- Hallucination rate
- P2P handoff success rate
- Final answer validation pass rate

### 15.3 Minimum Launch Criteria

- 4,000개 질문 전체가 schema validation을 통과한다.
- `detail_search` 질문의 source path 정확도 95% 이상.
- `patient_search` 질문의 structured filter 생성 성공률 90% 이상.
- P2P handoff trace 누락률 0%.
- forbidden/private field leakage 0건.

## 16. Suggested MVP Scope

### MVP Phase 1

- `QueryRouterAgent`
- `OrchestratorAgent`
- `DetailSearchAgent`
- `PatientSearchAgent`
- `AnswerComposerAgent`
- `DataValidationAgent`

### MVP Phase 2

- `SimilarPatientSearchAgent`
- `TimelineAnalysisAgent`
- `ImagingInterpretationAgent`
- P2P handoff tracing

### MVP Phase 3

- `GuidelineAgent`
- `TreatmentReasoningAgent`
- `OutcomePredictionAgent`
- 문헌 검색/인용 pipeline

## 17. Open Decisions

- agent runtime을 single process로 둘지, message queue 기반 distributed runtime으로 둘지 결정해야 한다.
- patient JSON을 매 요청마다 읽을지, 사전 index를 만들지 결정해야 한다.
- guideline 문헌 검색은 외부 검색 API, local RAG, curated guideline DB 중 하나를 선택해야 한다.
- similarity score의 feature weight를 rule-based로 시작할지, learned embedding 기반으로 할지 결정해야 한다.
- final answer를 markdown 중심으로 할지, API response JSON 중심으로 할지 결정해야 한다.
