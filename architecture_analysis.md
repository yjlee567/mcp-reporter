# 아키텍처 분석 보고서

> 확장 가능한 설계 개편을 위한 현재 코드 구조 분석

---

## 1. 데이터 수집 파이프라인

### 현재 구조 요약

```
사용자 입력
  → IntentAnalyzer.analyze() : 슬롯 추출 (data_source, parameters)
  → Orchestrator._handle_collecting() : 슬롯 업데이트
  → mcp_client.call_tool(tool_name, parameters) : 단일 Tool 호출
  → session.update_slot("data", result) : 결과 저장
```

- **Tool 호출 방식**: 단일 호출만 지원. `_handle_collecting()`에서 `mcp_client.call_tool(mcp_tool_name, parameters)`를 1회 호출하고 결과를 `data` 슬롯에 저장.
- **Tool Registry**: `tool_registry.py`에 정적 딕셔너리(`TOOL_REGISTRY`)로 LLM 키 → MCP Tool명 1:1 매핑. 동적 디스커버리 없음.
- **플러그인 인터페이스**: `BasePlugin.get_tools()` → `ToolDefinition(name, description, input_schema, handler)` 리스트 반환. Tool 간 의존성/체이닝 개념 없음.
- **IntentAnalyzer 슬롯 구조**: `data_source`는 단일 문자열 (`get_products | get_hn_top_stories | ...`). 멀티스텝 슬롯 구조 없음.

### 확장 시 문제가 될 부분

1. **단일 Tool 호출 한계**: `call_tool()` 1회 호출 후 바로 `data` 슬롯에 저장하므로, "목록 조회 → 상세 조회" 같은 체이닝 불가
2. **정적 Tool Registry**: 새 플러그인 추가 시 `TOOL_REGISTRY` 딕셔너리에 수동 등록 필요. 플러그인이 자동 등록되지 않음
3. **슬롯 구조 단일성**: `data_source`가 단일 문자열이므로 "1단계: get_hn_top_stories → 2단계: get_story_detail" 같은 파이프라인 표현 불가
4. **파라미터 전달 제한**: `parameters`가 사용자 입력에서 직접 추출되므로, 1단계 결과를 2단계 파라미터로 동적 전달하는 구조 없음

### 변경 범위

| 항목 | 변경 범위 | 설명 |
|------|-----------|------|
| Tool Registry 동적화 | 중간 | 플러그인 로드 시 자동 등록 구조로 변경 |
| 멀티스텝 슬롯 구조 | 크다 | `data_source`를 파이프라인 배열로 확장, IntentAnalyzer 프롬프트 전면 수정 |
| Tool 체이닝 엔진 | 크다 | `_handle_collecting()`에 루프/체이닝 로직 추가, 중간 결과 관리 |
| 동적 파라미터 전달 | 크다 | 1단계 결과에서 2단계 파라미터 추출 로직 (LLM 또는 규칙 기반) |

---

## 2. 보고서 생성 파이프라인

### 현재 구조 요약

```
Orchestrator.trigger_report_generation()
  → _execute_tool("generate_report", params)
  → [MCP] Reporter.generate_report_handler(arguments)
      → _load_template_with_config(template_id, custom_sections, custom_config)
      → _build_prompts(template, title, data, custom_config, report_type)
      → llm_provider.complete(system_prompt, user_prompt)
      → _parse_llm_response(llm_response)
      → _enforce_prohibition_rules(report_data, prohibition_rules)
      → _ensure_add_types_artifacts(report_data, add_types)
      → image_manager.generate_images_for_report(report_data)
      → image_manager.process_artifacts(report_data)
  → report_store에 저장
```

- **섹션 구조**: Flat 구조. 템플릿 JSON에 `sections` 배열로 정의되며, 각 섹션은 `heading`, `level`, `description` 필드를 가짐. 계층(중첩 섹션) 미지원.
- **보고서 타입 구분**: `report_type` 파라미터가 존재하나 (`"detailed"` 고정), 실제로 분석형/문서형 구분 로직 없음. `_build_prompts()`에서 `report_type`을 받지만 프롬프트 분기에 사용하지 않음.
- **LLM 프롬프트 구성**: `_build_prompts()`에서 system_prompt + user_prompt를 문자열 조합으로 생성. 템플릿 엔진 없이 f-string으로 직접 구성.
- **토큰 초과 대응**: 응답이 잘리면 `_recover_truncated_json()`으로 부분 복구 후, `summary` 스타일로 1회 재시도.

### 확장 시 문제가 될 부분

1. **Flat 섹션 구조**: 계층적 보고서(1장 > 1.1절 > 1.1.1항) 표현 불가. `level` 필드가 있으나 실제 중첩 렌더링 미구현
2. **보고서 타입 미분화**: 분석형(차트/표 중심)과 문서형(텍스트 중심) 보고서의 프롬프트/후처리가 동일
3. **프롬프트 하드코딩**: system_prompt와 user_prompt가 `_build_prompts()` 내부에 한국어 문자열로 하드코딩. 다국어 지원이나 프롬프트 버전 관리 불가
4. **단일 LLM 호출**: 전체 보고서를 1회 LLM 호출로 생성. 대규모 보고서에서 토큰 한계에 도달하면 섹션이 잘림
5. **custom_config 복잡도**: `_load_template_with_config()`가 250줄 이상으로, mode/position/anchor/index 조합의 분기가 과도하게 복잡

### 변경 범위

| 항목 | 변경 범위 | 설명 |
|------|-----------|------|
| 계층적 섹션 구조 | 크다 | 템플릿 스키마, 프롬프트, 파서, 내보내기 모듈 전체 수정 |
| 보고서 타입 분기 | 중간 | 프롬프트 템플릿 분리 + 후처리 분기 추가 |
| 프롬프트 외부화 | 중간 | 프롬프트를 별도 파일/템플릿으로 분리 |
| 섹션별 LLM 호출 | 크다 | 섹션 단위 생성 + 병합 로직 구현 |

---

## 3. 수정 유형 판단 로직

### 현재 구조 요약

```
사용자 수정 요청 (COMPLETED 상태)
  → CompletedInterpreter.interpret(message, context)
      → IntentAnalyzer.analyze() : 슬롯 재추출
      → action 타입 결정: edit | content_revision | download | new_report | done | filename_change
  → Orchestrator._execute_actions(actions)
      → action_type == "edit":
          → _is_visualization_only_change(instruction, accumulated_special, custom_config)
              → True: _process_visualization_changes() (LLM 재생성 없이 후처리)
              → False: revision_prompt 구성 → generate_report Tool 호출 (LLM 재생성)
      → action_type == "content_revision":
          → revision_prompt 구성 → generate_report Tool 호출 (LLM 재생성)
```

- **`_is_visualization_only_change()` 판단 기준**:
  1. `visualization_changes`에 `add_types` 또는 `remove_types`가 있어야 함
  2. `custom_config.sections`가 없어야 함 (섹션 구조 변경 감지)
  3. 한국어 키워드 기반 텍스트 변경 감지: `content_change_keywords` (수정, 변경, 바꿔, 내용, 텍스트, 말투 등)
  4. 한국어 키워드 기반 구조 변경 감지: `structure_change_keywords` (섹션 추가, 섹션 삭제, 만 남기 등)

- **CompletedInterpreter action 타입 목록**:
  - `edit`: 보고서 내용/시각화 수정
  - `content_revision`: 내용 수정 (edit과 유사하나 별도 경로)
  - `download`: 파일 다운로드
  - `new_report`: 새 보고서 생성
  - `done`: 대화 종료
  - `filename_change`: 파일명 변경
  - `revise`: 보고서 수정 (레거시)
  - `template_change`: 템플릿 변경

### 확장 시 문제가 될 부분

1. **키워드 기반 판단의 한계**: `_is_visualization_only_change()`가 한국어 키워드 리스트로 판단. "차트 데이터를 수정해줘"처럼 시각화+내용 변경이 혼합된 요청에서 오분류 발생 가능
2. **edit vs content_revision 중복**: 두 action 타입이 거의 동일한 로직(revision_prompt 구성 → generate_report 호출)을 수행하나 별도 코드 경로로 존재
3. **revision_prompt 4회 이상 중복**: 동일한 "절대 규칙" 프롬프트가 `_execute_actions`의 `edit` 분기, `content_revision` 분기, `_execute_revise`, `trigger_report_generation`에 각각 하드코딩
4. **후처리 remove_types 로직 3회 중복**: `edit`, `content_revision`, `trigger_report_generation`에서 동일한 remove_types 후처리 코드가 반복

### 변경 범위

| 항목 | 변경 범위 | 설명 |
|------|-----------|------|
| 키워드 → LLM 기반 판단 | 중간 | `_is_visualization_only_change()`를 LLM 분류로 교체 |
| edit/content_revision 통합 | 중간 | 두 action 타입을 하나로 통합, 공통 수정 파이프라인 구축 |
| revision_prompt 통합 | 작다 | 프롬프트를 별도 함수/파일로 추출하여 단일 소스로 관리 |
| remove_types 후처리 통합 | 작다 | 공통 후처리 함수로 추출 |

---

## 4. 시각화 처리

### 현재 구조 요약

#### 이미지 경로 2개

| 경로 | 위치 | 처리 주체 | 설명 |
|------|------|-----------|------|
| `sections[].images` | 섹션 내부 | `ImageManager.generate_images_for_report()` | 섹션별 이미지 생성 (레거시) |
| `artifacts[]` | 최상위 배열 | `ImageManager.process_artifacts()` | 보고서 전체 이미지 (현재 주력) |

- LLM 프롬프트에서 "sections[].images 배열은 사용하지 마세요, artifacts 배열에만 추가하세요"라고 명시하고 있으나, `generate_images_for_report()`는 여전히 `sections[].images`를 처리
- `_process_visualization_changes()`에서 `remove_from_section()`은 `section["images"] = []`로 직접 조작

#### accumulated_special 생명주기

```
1. 사용자 시각화 변경 요청
   → IntentAnalyzer가 visualization_changes 슬롯 추출
   → Orchestrator가 session_manager.add_special_instructions(session_id, value) 호출
   
2. 누적 저장 (SessionManager.add_special_instructions)
   → context["special_instructions"]에 remove_types/add_types 합집합으로 누적
   → restore_types 액션으로 remove_types에서 제거 가능
   
3. 보고서 생성/수정 시 조회
   → session_manager.get_special_instructions(session_id)
   → custom_config["special_instructions"]에 병합하여 MCP 서버로 전달
   
4. 세션 초기화 시 리셋
   → reset_session()에서 context["special_instructions"] = {} 로 초기화
```

#### persistent_settings 존재 여부

- **존재하지 않음**. `persistent_settings`라는 명시적 개념은 없음.
- `accumulated_special`이 세션 내에서 사실상 persistent 역할을 수행 (세션 초기화 전까지 유지)
- 세션 간 설정 공유나 사용자 프로필 기반 기본 설정 기능 없음

### 확장 시 문제가 될 부분

1. **이미지 경로 이원화**: `sections[].images`와 `artifacts[]` 두 경로가 공존하여 혼란. 제거/추가 시 양쪽 모두 처리해야 함
2. **accumulated_special의 암묵적 전달**: `context["special_instructions"]`에 저장 후 `custom_config["special_instructions"]`로 직렬화하여 MCP 서버에 전달. 전달 경로가 복잡하고 디버깅 어려움
3. **세션 간 설정 미공유**: 새 보고서 시작 시 이전 시각화 설정(예: "항상 차트 제외")이 초기화됨

### 변경 범위

| 항목 | 변경 범위 | 설명 |
|------|-----------|------|
| 이미지 경로 단일화 | 중간 | `sections[].images` 제거, `artifacts[]`로 통일 |
| special_instructions 전달 구조 정리 | 중간 | 명시적 DTO/모델로 전달 경로 단순화 |
| persistent_settings 도입 | 작다 | 세션 레벨 기본 설정 저장 구조 추가 |

---

## 5. 프롬프트 하드코딩 현황

### intent_analyzer.py 하드코딩 목록

| 하드코딩 항목 | 위치 | 문제점 |
|--------------|------|--------|
| 슬롯 정의 (data_source 값 목록) | 프롬프트 내 `### 1. data_source` | `get_products \| get_users \| get_todos \| get_posts \| get_hn_top_stories`가 프롬프트에 직접 나열. 플러그인 추가 시 프롬프트 수동 수정 필요 |
| 키워드 매핑 | 프롬프트 내 `키워드 매핑` | "쇼핑몰/상품/제품 → get_products" 등 한국어 키워드가 프롬프트에 하드코딩 |
| 템플릿 번호 매핑 | 프롬프트 내 `템플릿 선택 규칙` | `1 → executive, 2 → technical, 3 → default, 4 → trend, 5 → custom` 고정 매핑 |
| 템플릿 이름 매핑 | 프롬프트 내 | "경영진" → executive, "기술" → technical 등 한국어 매핑 |
| Intent 분류 목록 | 프롬프트 내 `## Intent 분류` | `generate \| greeting \| out_of_scope \| ask_for_info` 고정 |
| 응답 형식 JSON 스키마 | 프롬프트 내 `## 응답 형식` | 전체 JSON 스키마가 프롬프트에 인라인으로 정의 |
| 예시 입출력 쌍 | 프롬프트 내 `## 예시` | 20개 이상의 예시가 프롬프트에 직접 포함 (프롬프트 길이 ~1000줄) |
| visualization_changes 스키마 | 프롬프트 내 `### 8. visualization_changes` | add_types/remove_types의 전체 스키마와 예시가 프롬프트에 인라인 |
| custom_config 스키마 | 프롬프트 내 `### 3. custom_config` | length, mode, position 등 전체 스키마가 프롬프트에 인라인 |
| 분량 설정 예시 | 프롬프트 내 `#### length` | "짧게 만들어줘", "500자 내외로" 등 한국어 예시가 프롬프트에 직접 포함 |

### reporter.py 프롬프트 하드코딩 목록

| 하드코딩 항목 | 위치 | 문제점 |
|--------------|------|--------|
| system_prompt 전체 | `_build_prompts()` 내 f-string | "당신은 전문 데이터 분석가입니다" 등 역할 정의가 코드에 직접 포함 |
| 차트 자동 생성 규칙 | user_prompt 내 `[차트 자동 생성 규칙]` | 차트 타입 결정 규칙(시계열→line, 카테고리→bar, 비율→pie)이 프롬프트에 하드코딩 |
| 표 자동 생성 규칙 | user_prompt 내 `[표 자동 생성 규칙]` | "3개 이상 항목 나열 시 표로 정리" 등 규칙이 프롬프트에 하드코딩 |
| 이미지 생성 규칙 | user_prompt 내 `[이미지 자동 생성 규칙]` | artifacts 스키마와 DALL-E 프롬프트 규칙이 프롬프트에 하드코딩 |
| elements 배열 구조 | user_prompt 내 `[elements 배열 구성 예시]` | JSON 구조 예시가 프롬프트에 직접 포함 |
| 금지 규칙 텍스트 | `_build_prompts()` 내 prohibition_text | "tables 배열을 절대 생성하지 마세요" 등 금지 규칙이 코드에서 문자열 조합 |
| 스타일별 분량 기준 | `STYLE_VOLUME_SPECS` dict | summary/standard/detailed 분량 기준이 코드에 하드코딩 (이 부분은 상수화되어 있어 상대적으로 양호) |
| revision_prompt (4회 중복) | `_execute_actions` edit/content_revision, `_execute_revise`, `trigger_report_generation` | "절대 규칙 - 반드시 준수" 프롬프트가 4곳에 동일하게 복사 |
| Provider별 max_tokens | `generate_report_handler` 내 `PROVIDER_MAX_TOKENS` | gemini: 32768, openai: 16384 등이 코드에 하드코딩 |

### 변경 범위

| 항목 | 변경 범위 | 설명 |
|------|-----------|------|
| intent_analyzer 프롬프트 외부화 | 크다 | ~1000줄 프롬프트를 별도 파일로 분리, 동적 슬롯/예시 주입 구조 필요 |
| reporter 프롬프트 외부화 | 중간 | system/user 프롬프트를 템플릿 파일로 분리 |
| revision_prompt 통합 | 작다 | 4곳의 중복 프롬프트를 단일 함수로 추출 |
| 동적 슬롯 정의 | 중간 | 플러그인이 등록될 때 data_source 목록이 자동으로 프롬프트에 반영되는 구조 |

---

## 6. 멀티스텝 데이터 수집 확장 가능성

### 시나리오

```
"좋아요를 제일 많이 받은 글과 관련된 보고서 작성해줘"
  → 1단계: get_hn_top_stories (목록 조회)
  → 2단계: 좋아요 1등 추출 (데이터 가공)
  → 3단계: get_story_detail (상세 조회)
  → 4단계: generate_report (문서형 보고서 생성)
```

### 현재 구조에서 가능 여부: ❌ 불가능

#### 확인 항목별 분석

| 확인 항목 | 현재 상태 | 상세 |
|-----------|-----------|------|
| Tool 체이닝 지원 | ❌ 미지원 | `_handle_collecting()`에서 `call_tool()` 1회 호출 후 종료. 루프/체이닝 로직 없음 |
| 동적 파라미터 전달 | ❌ 미지원 | `parameters`는 IntentAnalyzer가 사용자 입력에서 직접 추출. 이전 Tool 결과를 파라미터로 전달하는 구조 없음 |
| 중간 결과 저장 | ❌ 미지원 | `data` 슬롯이 단일 값. 파이프라인 중간 결과를 저장할 구조 없음 |
| 플러그인 의존성 정의 | ❌ 미지원 | `BasePlugin`에 Tool 간 의존성/순서 정의 인터페이스 없음 |
| 데이터 가공 단계 | ❌ 미지원 | Tool 결과에서 특정 값을 추출하는 가공 단계(2단계) 처리 구조 없음 |

#### 플러그인 인터페이스 확장 필요 범위

```python
# 현재 BasePlugin 인터페이스
class BasePlugin(ABC):
    def get_tools(self) -> list[ToolDefinition]:  # 독립적 Tool 목록만 반환
        pass

# 확장 필요 인터페이스 (예시)
class BasePlugin(ABC):
    def get_tools(self) -> list[ToolDefinition]:
        pass
    
    def get_pipelines(self) -> list[PipelineDefinition]:  # 신규: 파이프라인 정의
        """Tool 체이닝 파이프라인 정의"""
        pass
    
    def get_tool_dependencies(self) -> dict[str, list[str]]:  # 신규: 의존성 정의
        """Tool 간 의존성 그래프"""
        pass
```

#### 필요한 변경 사항

1. **PipelineDefinition 모델 추가**: Tool 체이닝 순서, 중간 결과 매핑, 조건 분기 정의
2. **PipelineExecutor 엔진 추가**: 파이프라인 정의에 따라 순차/병렬 Tool 실행
3. **IntentAnalyzer 슬롯 확장**: `data_source`를 단일 값에서 파이프라인 ID 또는 Tool 배열로 확장
4. **중간 결과 저장소**: 파이프라인 실행 중 중간 결과를 저장하고 다음 단계에 전달하는 구조
5. **데이터 가공 단계**: LLM 또는 규칙 기반으로 중간 결과에서 필요한 값을 추출하는 프로세서

---

## 전체 변경 범위 요약

| 영역 | 변경 범위 | 핵심 변경 사항 |
|------|-----------|---------------|
| 1. 데이터 수집 파이프라인 | 🔴 크다 | Tool 체이닝 엔진, 멀티스텝 슬롯, 동적 파라미터 |
| 2. 보고서 생성 파이프라인 | 🔴 크다 | 계층 섹션, 타입 분기, 섹션별 LLM 호출 |
| 3. 수정 유형 판단 로직 | 🟡 중간 | edit/content_revision 통합, 키워드→LLM 판단 |
| 4. 시각화 처리 | 🟡 중간 | 이미지 경로 단일화, special_instructions 전달 정리 |
| 5. 프롬프트 하드코딩 | 🟡 중간 | 프롬프트 외부화, 동적 슬롯 주입, 중복 제거 |
| 6. 멀티스텝 데이터 수집 | 🔴 크다 | 파이프라인 엔진, 플러그인 인터페이스 확장 |

---

## 추천 작업 순서

```
Phase 1: 기반 정리 (의존성 없음, 즉시 착수 가능)
├── 1-1. revision_prompt 통합 (작다) — 4곳 중복 제거
├── 1-2. remove_types 후처리 통합 (작다) — 공통 함수 추출
├── 1-3. edit/content_revision action 통합 (중간) — 코드 경로 단일화
└── 1-4. 이미지 경로 단일화 (중간) — sections[].images 제거, artifacts[] 통일

Phase 2: 프롬프트 구조화 (Phase 1 완료 후)
├── 2-1. reporter.py 프롬프트 외부화 (중간) — 별도 파일로 분리
├── 2-2. intent_analyzer.py 프롬프트 외부화 (크다) — 동적 슬롯 주입 구조
└── 2-3. special_instructions 전달 구조 정리 (중간) — 명시적 DTO 도입

Phase 3: 파이프라인 확장 (Phase 2 완료 후)
├── 3-1. Tool Registry 동적화 (중간) — 플러그인 자동 등록
├── 3-2. 보고서 타입 분기 (중간) — 분석형/문서형 프롬프트 분리
├── 3-3. 멀티스텝 슬롯 구조 (크다) — data_source 파이프라인 확장
└── 3-4. Tool 체이닝 엔진 (크다) — PipelineExecutor 구현

Phase 4: 고급 기능 (Phase 3 완료 후)
├── 4-1. 계층적 섹션 구조 (크다) — 템플릿/프롬프트/파서/내보내기 전체 수정
├── 4-2. 섹션별 LLM 호출 (크다) — 대규모 보고서 토큰 한계 해결
└── 4-3. _is_visualization_only_change LLM 기반 전환 (중간)
```

### Phase별 예상 효과

- **Phase 1**: 코드 중복 60% 이상 제거, 유지보수성 즉시 개선
- **Phase 2**: 프롬프트 변경 시 코드 수정 불필요, 다국어 확장 기반 마련
- **Phase 3**: 새 플러그인/데이터소스 추가 시 코드 변경 최소화, 멀티스텝 시나리오 지원
- **Phase 4**: 대규모/복잡 보고서 생성 가능, 전문 보고서 품질 향상
