# 이미지 추가 요청 시 전체 재생성 없이 처리하기 위한 구조 분석

> 일시: 2026-03-23

---

## 1. TYPE1/TYPE2/TYPE3 분류 기준

`api/prompts/edit_type_classification.txt` 기준:

| 유형 | 조건 | 이미지 관련 |
|---|---|---|
| TYPE1 | 텍스트 변경, 섹션 추가, 스타일 변경, **시각화 요소 추가 (차트/표/이미지)**, 구조 대폭 변경 | 이미지 추가는 명시적으로 TYPE1 |
| TYPE2 | 특정 섹션의 텍스트만 수정, 문체 변경, 내용 보강 | 이미지 무관 |
| TYPE3 | 섹션 삭제, **시각화 요소 제거**, 파일명 변경, 순서 변경 | 이미지 **제거**만 TYPE3 |

### 이미지 추가가 TYPE1로 분류되는 이유

- 프롬프트에 `시각화 요소 추가 (차트/표/이미지 추가 — 데이터 기반 생성 필요)`가 TYPE1에 명시
- TYPE3 조건은 "제거"만 포함하고 "추가"는 포함하지 않음
- 혼합 요청 시 `TYPE1 > TYPE2 > TYPE3` 우선순위 규칙도 TYPE1로 올림

### 이미지 추가를 TYPE3로 분류하려면

- TYPE3 조건에 `이미지 추가 (기존 보고서에 이미지만 삽입, 텍스트 변경 없음)` 추가
- 또는 새로운 TYPE4를 도입하여 "이미지만 추가" 케이스를 별도 처리
- TYPE1의 `시각화 요소 추가` 항목에서 이미지를 분리하여 `차트/표 추가`만 남김

---

## 2. 현재 이미지 생성 파이프라인

보고서 생성/재생성 시 전체 흐름:

```
1. reporter.py → _build_prompts()
   └─ _build_add_types_instructions()
      └─ add_types에 image가 있으면 LLM에게 artifacts 배열에
         {"type": "image", "section": "...", "prompt": "영어 50단어 이내"} 생성 지시

2. reporter.py → LLM 호출 (전체 보고서 생성)
   └─ LLM이 보고서 JSON + artifacts[] 배열 반환
      └─ artifacts에 image 타입 포함 (prompt 필드에 DALL-E용 영어 프롬프트)

3. reporter.py → _ensure_add_types_artifacts()
   └─ LLM이 artifacts를 누락했으면 기본 프롬프트로 직접 생성:
      "A professional illustration representing the '{section}' section..."

4. reporter.py → image_manager.process_artifacts()
   └─ artifacts에서 image 타입만 필터링
   └─ 각 image artifact의 prompt 필드로 DALL-E 호출 (병렬, 30초 timeout, 3회 retry)
   └─ 생성된 URL을 artifact에 저장
   └─ 해당 섹션의 elements 배열에 삽입

5. reporter.py → image_manager.cleanup_failed_elements()
   └─ URL 없는 이미지 요소 제거
```

### 핵심 포인트

- 이미지 프롬프트는 **LLM이 보고서 전체를 생성할 때 함께 생성** (artifacts 배열 내)
- LLM이 누락하면 `_ensure_add_types_artifacts()`가 **하드코딩된 기본 프롬프트**로 대체
- 이미지 프롬프트 생성만을 위한 별도 LLM 호출 경로는 **존재하지 않음**

---

## 3. edit_handler.py에서의 이미지 추가 처리 (현재)

`process_visualization_changes()` (TYPE3 경로)에서:

```python
if add_type == "image":
    print(f"[EditHandler] 이미지 추가 요청은 reporter.py에 위임: {section_name}", file=sys.stderr)
    continue  # ← 스킵됨
```

- `add_type == "image"` → **`continue`로 스킵** (68줄)
- 즉, TYPE3로 분류되더라도 이미지 추가는 처리 불가 → TYPE1 전체 재생성으로 폴백

이것이 현재 이미지 추가가 반드시 전체 재생성을 거치는 구조적 원인.

---

## 4. TYPE4 (이미지만 추가) 도입 가능성

### 필요한 흐름

```
1. edit_type_classification.txt에 TYPE4 추가
   - 조건: "이미지 추가만 요청, 텍스트/구조 변경 없음"

2. edit_handler.py → handle_edit_action()에 TYPE4 분기 추가

3. TYPE4 처리 로직 (새로 구현 필요):
   a. 기존 보고서 sections에서 대상 섹션 찾기
   b. 섹션 heading + content 기반으로 이미지 프롬프트 생성
      → 경량 LLM 호출 (~100토큰 출력)
   c. artifact 객체 생성: {"type": "image", "section": "...", "prompt": "..."}
   d. MCP를 통해 DALL-E 이미지 생성
   e. 기존 보고서 JSON의 해당 섹션 elements에 삽입
   f. save_edit_result()로 저장
```

### 기술적 가능/불가능 판단

| 항목 | 가능 여부 | 근거 |
|---|---|---|
| 이미지 프롬프트 경량 LLM 호출 | ✅ 가능 | `edit_analyzer.py`가 이미 세션 LLM으로 경량 호출하는 패턴 보유 (`classify_edit_type`, `partial_regenerate`) |
| artifact 직접 생성 | ✅ 가능 | `_ensure_add_types_artifacts()`가 이미 artifact 객체를 코드로 직접 생성하는 패턴 보유 |
| DALL-E 호출 | ⚠️ 경로 문제 | `image_manager`는 `unified-mcp-reporter` 측에 있음. `edit_handler`(api 측)에서 직접 호출 불가. MCP `generate_report`를 거치지 않으면 이미지 생성 불가 |
| 보고서 JSON 직접 수정 | ✅ 가능 | `process_visualization_changes()`가 이미 chart/table을 직접 삽입하는 패턴 보유 |

### 가장 큰 장벽: DALL-E 호출 경로

현재 이미지 생성은 `unified-mcp-reporter` 프로세스 내의 `image_manager` → `image_provider`(DALL-E/Imagen)를 통해서만 가능. `api` 측 `edit_handler`에서 직접 접근 불가.

### 해결 방안

1. **MCP에 `generate_image` 전용 Tool 추가** — `edit_handler`가 프롬프트만 넘기면 이미지 URL 반환
2. MCP에 `add_image_to_report` 전용 Tool 추가 — 기존 보고서 JSON + 대상 섹션 + 이미지 프롬프트를 넘기면 이미지 생성 후 JSON에 삽입하여 반환

방안 1이 더 범용적이고 깔끔함.

---

## 5. 이미지 프롬프트 생성 최소 LLM 호출

### 현재 방식 (전체 재생성 시)

- `_build_add_types_instructions()`가 LLM 시스템 프롬프트에 지시 추가
- LLM이 보고서 전체 JSON(수천 토큰) 생성 시 artifacts 배열에 prompt 필드 포함
- 이미지 프롬프트 자체는 ~50단어(영어)로 매우 짧음
- 하지만 이를 위해 보고서 전체를 재생성하므로 **수천 토큰 낭비**

### 경량 LLM 호출로 대체 가능한 구조

```python
# edit_analyzer.py에 추가 가능한 메서드 (기존 패턴 활용)
async def generate_image_prompt(self, session_id, section_heading, section_content):
    prompt = f"""Generate a DALL-E image prompt for a report section.
Section: {section_heading}
Content summary: {section_content[:300]}

Return JSON: {{"prompt": "English DALL-E prompt, 50 words max, professional style"}}"""

    session = self.session_manager.get(session_id)
    llm = session["llm"]
    response = await llm.ainvoke([HumanMessage(content=prompt)])
    # ~100 output tokens
```

### 효과

- 전체 재생성: 수천 토큰 → 경량 호출: ~100토큰
- 기존 보고서 텍스트 보존 100% 보장
- 응답 시간 대폭 단축 (전체 재생성 10~30초 → 프롬프트 생성 1~2초 + DALL-E 5~10초)

---

## 6. TYPE4 구현에 필요한 변경 목록

| 파일 | 변경 내용 |
|---|---|
| `api/prompts/edit_type_classification.txt` | TYPE4 정의 추가 ("이미지만 추가, 텍스트 변경 없음") |
| `api/core/utils.py` | `parse_edit_type_response()`에 TYPE4 유효성 추가 |
| `api/core/edit_analyzer.py` | `generate_image_prompt()` 경량 LLM 호출 메서드 추가 |
| `api/core/handlers/edit_handler.py` | `handle_edit_action()`에 TYPE4 분기 추가 |
| `unified-mcp-reporter/server.py` | `generate_image` MCP Tool 등록 |
| `unified-mcp-reporter/core/image_manager.py` | 단일 이미지 생성 Tool 핸들러 추가 (기존 `generate_single_image` 재사용) |
