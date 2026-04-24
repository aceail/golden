# Data Retention & Deletion Runbook v0

**Scope:** 뇌졸중 환자 챗봇 시스템(golden) 세션 로그, 피드백, 추적 데이터  
**법적 근거:** 개인정보 보호법(PIPA) §21(개인정보 파기), GDPR Art. 5(1)(e) (Storage limitation)  
**최종 수정:** 2026-04-24  
**담당:** DPO(개인정보 책임자) 에스컬레이션 → ops@joomed.com

---

## 1. 데이터 분류 및 보존 기간

| 데이터 유형 | 테이블/위치 | 보존 기간 | 파기 방법 | 법적 근거 |
|------------|------------|----------|----------|----------|
| 세션 로그 (session_log) | `db/sessions.db` | **30일** | 행 삭제 + VACUUM | PIPA §21, 최소 수집 원칙 |
| 피드백 (feedback) | `db/sessions.db` | **90일** | 행 삭제 후 익명 집계 보존 | 서비스 품질 개선 목적 |
| PII 비식별화 전 원문 | 임시 처리 버퍼 | **처리 완료 즉시** | 메모리에서만 처리, 저장 금지 | PIPA §3(개인정보 처리 최소화) |
| OpenSearch 토큰 | 환경변수/Secret Manager | N/A | 코드·로그·DB에 저장 금지 | 보안 정책 §2.0 |
| Langfuse trace | Langfuse (외부) | **90일** | Langfuse retention 설정 | 계약상 SLA |
| Golden dataset | `data/golden/` | **무기한 (감사 목적)** | 수동 DPO 승인 후 파기 | 내부 감사 정책 |

---

## 2. 자동 파기 절차

### 2.1 일일 자동 파기 (cron)

```bash
# /etc/cron.d/golden-retention (또는 systemd timer)
# 매일 03:00 실행
0 3 * * * gpuuser python /dataset/yjpark/golden-aceail/ops/run_retention.py --dry-run=false >> /var/log/golden/retention.log 2>&1
```

`ops/run_retention.py`는 아래 SQL을 실행합니다:

```sql
-- 30일 초과 세션 로그 파기
DELETE FROM session_log
WHERE created_at < datetime('now', '-30 days');

-- 90일 초과 피드백 (익명 집계 후 삭제)
INSERT INTO feedback_aggregate (date_bucket, thumbs_up, thumbs_down, avg_rating)
SELECT
    date(created_at) AS date_bucket,
    SUM(CASE WHEN rating > 0 THEN 1 ELSE 0 END),
    SUM(CASE WHEN rating < 0 THEN 1 ELSE 0 END),
    AVG(rating)
FROM feedback
WHERE created_at < datetime('now', '-90 days')
GROUP BY date(created_at)
ON CONFLICT(date_bucket) DO UPDATE SET
    thumbs_up = excluded.thumbs_up,
    thumbs_down = excluded.thumbs_down,
    avg_rating = excluded.avg_rating;

DELETE FROM feedback WHERE created_at < datetime('now', '-90 days');

-- 디스크 반환
VACUUM;
```

### 2.2 개인 삭제 요청 (PIPA §35, GDPR Art. 17)

개인 삭제 요청 수신 시 **72시간** 이내 처리:

1. DPO가 요청 접수 → `ops/deletion_requests/YYYY-MM-DD_patient_id.txt` 기록
2. `python ops/run_retention.py --patient-id=<id> --force-delete` 실행
3. 삭제 완료 확인 후 요청자에게 서면 통지
4. Langfuse 동일 `session_id` trace 삭제 요청 (Langfuse Admin API)

---

## 3. PII 비식별화 파이프라인 적용 규칙

모든 세션 로그/피드백 저장 전 반드시 `golden.guardrails.pii_pipeline.scrub_text()` 통과:

```python
from golden.guardrails.pii_pipeline import scrub_text

# 저장 전 항상 적용
sanitized_query = scrub_text(raw_user_query)
sanitized_answer = scrub_text(raw_answer)
```

**절대 금지:**
- `patient_name`, `hospital_name`, `patient_birth_date` 등 `excluded_fields.yaml` 필드를 DB에 직접 저장
- OpenSearch token을 로그/trace/DB에 기록
- 원시 PII가 포함된 쿼리를 비식별화 없이 Langfuse에 전송

---

## 4. 보존 감사 (분기별)

분기마다 DPO 주도로:

1. `python ops/golden_audit.py --verify-custody` 실행
2. 보존 기간 초과 레코드 잔존 여부 확인
3. PII 필드 누출 스캔 (`forbidden_fields_touched` 검증)
4. 감사 결과를 `ops/audit_logs/YYYY-QN.md`에 기록
5. 이상 발견 시 즉시 DPO + 보안팀 에스컬레이션

---

## 5. 사고 대응 (PII 유출 의심)

1. **즉시 격리:** 해당 세션 DB 파일 접근 차단
2. **범위 파악:** `python ops/golden_audit.py --scan-pii --since=<datetime>`
3. **DPO 에스컬레이션:** 24시간 이내 통보
4. **PIPA §34 신고:** 1,000명 이상 유출 시 72시간 이내 개인정보보호위원회 신고
5. **사후 조치:** 유출 경로 차단, 재발 방지 패치, 사고 보고서 작성

---

## 6. 변경 이력

| 날짜 | 버전 | 변경 내용 | 작성자 |
|------|------|----------|-------|
| 2026-04-24 | v0 | 최초 작성 (Sprint 1) | worker-2 |
