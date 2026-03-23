# Orchestrator 리팩토링 설계

## 현재 상태

- 파일: `api/core/orchestrator.py`
- 총 줄 수: ~3,800줄
- 메서드 수: 38개 (모듈 레벨 함수 4개 + Orchestrator 클래스 메서드 34개)

---

## 1. 메서드 목록 및 카테고리 분류

### A. 상태머신 코어 (orchestrator.py에 남길 것)

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `__init__` | 258-267 | 10 | 초기화 |
| `process()` | 330-389 | 60 | 메인 진입점, 상태별 라우팅 |
| `_get_interpreter()` | 310-327 | 18 | State → Interpreter 매핑 |
| `_get_intent_analyzer()` | 269-290 | 22 | IntentAnalyzer 캐시 관리 |
| `clear_intent_analyzer_cache()` | 292-307 | 16 | IntentAnalyzer 캐시 정리 |
| `_resolve_next_state()` | 1166-1192 | 27 | TRANSITION_TABLE 조회 |
| `_execute_tool()` | 1194-1228 | 35 | MCP Tool 실행 공통 |
| `_apply_slots_to_session()` | 1136-1164 | 29 | 슬롯 → 세션 적용 |

소계: ~217줄

### B. COLLECTING 상태 처리

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_handle_collecting()` | 391-852 | 462 | COLLECTING 전체 처리 |

모듈 레벨 함수 (COLLECTING에서만 사용):

| 함수 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_create_template_selection_message()` | 36-86 | 51 | 템플릿 선택 UI 메시지 생성 |
| `_should_skip_template_selection()` | 88-104 | 17 | document 타입 템플릿 스킵 판단 |
| `_filter_templates_by_sections()` | 106-166 | 61 | 섹션 기반 템플릿 필터링 |

소계: ~591줄

### C. GENERATING 상태 처리

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_handle_generating()` | 853-1001 | 149 | GENERATING 전체 처리 |
| `trigger_report_generation()` | 2516-2771 | 256 | 보고서 생성 실행 (MCP 호출) |

소계: ~405줄

### D. COMPLETED 상태 처리

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_handle_completed()` | 1002-1135 | 134 | COMPLETED 전체 처리 |
| `_execute_actions()` | 1728-2041 | 314 | actions 배열 순차 실행 |
| `_handle_download()` | 1678-1727 | 50 | 다운로드 공통 처리 |

소계: ~498줄

### E. Edit 관련

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_handle_edit_action()` | 2042-2314 | 273 | edit action 통합 처리 (TYPE1/2/3) |
| `_save_edit_result()` | 2315-2372 | 58 | 수정 결과 저장 |
| `_execute_revise()` | 2373-2515 | 143 | 보고서 수정 실행 (MCP 재호출) |
| `_build_revision_prompt()` | 1229-1303 | 75 | 수정용 프롬프트 빌드 |
| `_apply_remove_types()` | 1304-1424 | 121 | remove_types 후처리 (static) |
| `_process_visualization_changes()` | 1562-1677 | 116 | 시각화 변경 후처리 |

소계: ~786줄

### F. 레거시 상태 핸들러 (현재 process()에서 미사용, 하위 호환용)

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_handle_revision()` | 2772-3016 | 245 | REVISION 상태 처리 |
| `_handle_file_ready()` | 3017-3210 | 194 | FILE_READY 상태 처리 |
| `_handle_format_selection()` | 3211-3305 | 95 | FORMAT_SELECTION 상태 처리 |
| `_handle_template_selection()` | 3306-3405 | 100 | TEMPLATE_SELECTION 상태 처리 |
| `_handle_template_customize()` | 3406-3551 | 146 | TEMPLATE_CUSTOMIZE 상태 처리 |

소계: ~780줄

### G. main.py 호환용 위임 메서드

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `create_session()` | 3552 | 3 | SessionManager 위임 |
| `update_state()` | 3556 | 3 | SessionManager 위임 |
| `update_context()` | 3560 | 3 | SessionManager 위임 |
| `get_context()` | 3564 | 3 | SessionManager 위임 |
| `get_state()` | 3568 | 3 | SessionManager 위임 |
| `update_llm_provider()` | 3572 | 3 | SessionManager 위임 |
| `delete_session()` | 3576 | 3 | SessionManager 위임 |
| `get_conversation_history()` | 3580 | 8 | SessionManager 위임 |
| `sessions` (property) | 3589 | 3 | SessionManager 위임 |
| `analyze_intent()` | 3593 | 5 | process() 위임 |
| `interpret_template_selection()` | 3604-3617 | 14 | Interpreter 위임 |
| `interpret_format_selection()` | 3618-3631 | 14 | Interpreter 위임 |
| `interpret_file_ready_intent()` | 3632-3662 | 31 | Interpreter 위임 |
| `interpret_template_customize()` | 3663-3679 | 17 | Interpreter 위임 |
| `interpret_revision_intent()` | 3680-3757 | 78 | Interpreter 위임 |
| `get_session_data()` | 3758 | 3 | 호환용 |
| `reset_session()` | 3762-3777 | 16 | 세션 초기화 |
| `get_available_tools()` | 3778-3784 | 7 | IntentAnalyzer 위임 |

소계: ~217줄

### H. 유틸리티

| 메서드 | 줄 범위 | 줄 수 | 역할 |
|---|---|---|---|
| `_flatten_length_config()` | 1425-1464 | 40 | custom_config length 평탄화 (static) |
| `_clean_custom_config()` | 1465-1561 | 97 | custom_config 정리 |
| `_determine_filename()` | 168-240 | 73 | 파일명 결정 (모듈 레벨) |

소계: ~210줄

---

## 2. 의존성 분석

| 카테고리 | session_manager | mcp_client | prompt_loader | edit_analyzer | intent_analyzer |
|---|---|---|---|---|---|
| A. 코어 | ✅ | ✅ | ❌ | ❌ | ✅ |
| B. COLLECTING | ✅ | ✅ (PipelineExecutor) | ❌ | ❌ | ✅ |
| C. GENERATING | ✅ | ✅ (MCP Tool) | ✅ | ❌ | ❌ |
| D. COMPLETED | ✅ | ✅ (MCP Tool) | ❌ | ❌ | ❌ |
| E. Edit | ✅ | ✅ (MCP Tool) | ✅ | ✅ | ❌ |
| F. 레거시 | ✅ | ✅ | ❌ | ❌ | ✅ |
| G. 위임 | ✅ | ✅ | ❌ | ❌ | ✅ |
| H. 유틸리티 | ❌ | ❌ | ❌ | ❌ | ❌ |

카테고리 간 호출 관계:
- B(COLLECTING) → C(GENERATING): `_handle_collecting` 끝에서 `_handle_generating` 호출
- D(COMPLETED) → E(Edit): `_execute_actions`에서 `_handle_edit_action` 호출
- D(COMPLETED) → D: `_execute_actions`에서 `_handle_download` 호출
- E(Edit) → C(GENERATING): `_execute_revise`에서 `trigger_report_generation` 호출
- E(Edit) → E: `_handle_edit_action`에서 `_save_edit_result`, `_execute_revise` 호출

---

## 3. 분리 위험도

| 카테고리 | 위험도 | 이유 |
|---|---|---|
| H. 유틸리티 | 🟢 낮음 | 순수 함수, 외부 의존성 없음 |
| F. 레거시 핸들러 | 🟢 낮음 | process()에서 미사용, 독립적 |
| G. 위임 메서드 | 🟢 낮음 | 단순 위임, 1:1 매핑 |
| B. COLLECTING | 🟡 중간 | 모듈 레벨 함수 3개 동반 이동 필요, _handle_generating 호출 |
| C. GENERATING | 🟡 중간 | trigger_report_generation이 E(Edit)에서도 호출됨 |
| D. COMPLETED | 🟡 중간 | _execute_actions가 E(Edit)의 메서드 호출 |
| E. Edit | 🟡 중간 | C(GENERATING)의 trigger_report_generation 호출 |
| A. 코어 | 🔴 높음 | 모든 카테고리의 진입점, 분리 대상 아님 |

---

## 4. 추천 파일 구조

```
api/core/
├── orchestrator.py              (~500줄) 코어 + 라우팅 + 위임
├── edit_analyzer.py             (~250줄) 수정 유형 분류/부분 재생성 ✅ 완료
├── handlers/
│   ├── __init__.py
│   ├── collecting_handler.py    (~600줄) COLLECTING 상태 전체
│   ├── generating_handler.py    (~420줄) GENERATING + trigger_report_generation
│   ├── completed_handler.py     (~510줄) COMPLETED + _execute_actions + _handle_download
│   └── edit_handler.py          (~800줄) edit action + revise + 후처리 유틸
└── handlers/legacy/
    ├── __init__.py
    ├── revision_handler.py      (~245줄) _handle_revision
    ├── file_ready_handler.py    (~194줄) _handle_file_ready
    ├── format_handler.py        (~95줄)  _handle_format_selection
    ├── template_handler.py      (~100줄) _handle_template_selection
    └── customize_handler.py     (~146줄) _handle_template_customize
```

### 각 파일 상세

#### orchestrator.py (~500줄) — 코어만 유지

포함 메서드:
- `__init__()` — 각 handler 인스턴스 생성
- `process()` — 상태별 라우팅 (handler에 위임)
- `_get_interpreter()`
- `_get_intent_analyzer()`, `clear_intent_analyzer_cache()`
- `_resolve_next_state()`
- `_execute_tool()`
- `_apply_slots_to_session()`
- main.py 호환용 위임 메서드 전체 (G 카테고리)

의존성: `session_manager`, `mcp_client`, `prompt_loader`, `edit_analyzer`, 각 handler

#### handlers/collecting_handler.py (~600줄)

```python
class CollectingHandler:
    def __init__(self, session_manager, mcp_client, intent_analyzer_getter):
        ...
```

포함:
- `handle()` ← 기존 `_handle_collecting()`
- `_create_template_selection_message()` (모듈 레벨 → 메서드로)
- `_should_skip_template_selection()` (모듈 레벨 → static method로)
- `_filter_templates_by_sections()` (모듈 레벨 → static method로)

의존성: `session_manager`, `mcp_client`, `PipelineExecutor`, `IntentAnalyzer`(getter 콜백)

#### handlers/generating_handler.py (~420줄)

```python
class GeneratingHandler:
    def __init__(self, session_manager, mcp_client, prompt_loader):
        ...
```

포함:
- `handle()` ← 기존 `_handle_generating()`
- `trigger_report_generation()` ← 기존 `trigger_report_generation()`
- `_determine_filename()` (모듈 레벨 → static method로)

의존성: `session_manager`, `mcp_client`, `prompt_loader`

#### handlers/completed_handler.py (~510줄)

```python
class CompletedHandler:
    def __init__(self, session_manager, mcp_client, edit_handler, generating_handler):
        ...
```

포함:
- `handle()` ← 기존 `_handle_completed()`
- `execute_actions()` ← 기존 `_execute_actions()`
- `handle_download()` ← 기존 `_handle_download()`

의존성: `session_manager`, `mcp_client`, `EditHandler`(edit action 위임), `GeneratingHandler`(new_report 후 생성)

#### handlers/edit_handler.py (~800줄)

```python
class EditHandler:
    def __init__(self, session_manager, mcp_client, prompt_loader, edit_analyzer, generating_handler):
        ...
```

포함:
- `handle_edit_action()` ← 기존 `_handle_edit_action()`
- `save_edit_result()` ← 기존 `_save_edit_result()`
- `execute_revise()` ← 기존 `_execute_revise()`
- `build_revision_prompt()` ← 기존 `_build_revision_prompt()`
- `apply_remove_types()` ← 기존 `_apply_remove_types()` (static)
- `process_visualization_changes()` ← 기존 `_process_visualization_changes()`
- `flatten_length_config()` ← 기존 `_flatten_length_config()` (static)
- `clean_custom_config()` ← 기존 `_clean_custom_config()`

의존성: `session_manager`, `mcp_client`, `prompt_loader`, `EditAnalyzer`, `GeneratingHandler`(trigger_report_generation 호출)

#### handlers/legacy/ (~780줄)

process()에서 직접 호출되지 않는 레거시 핸들러들.
main.py의 호환용 interpret 메서드에서만 간접 사용.
각 파일은 독립적이며 상호 의존성 없음.

---

## 5. 추천 실행 순서

위험도가 낮은 것부터 순차적으로 분리:

| 순서 | 대상 | 위험도 | 예상 작업량 | 비고 |
|---|---|---|---|---|
| ~~0~~ | ~~EditAnalyzer~~ | ~~🟢~~ | ~~완료~~ | ~~✅ 이미 분리됨~~ |
| 1 | legacy 핸들러 5개 | 🟢 낮음 | 중 | process()에서 미사용, 안전하게 분리 가능 |
| 2 | GeneratingHandler | 🟡 중간 | 중 | trigger_report_generation 포함, EditHandler에서 참조 |
| 3 | CollectingHandler | 🟡 중간 | 대 | 가장 큰 단일 메서드(462줄), 모듈 레벨 함수 동반 이동 |
| 4 | EditHandler | 🟡 중간 | 대 | 메서드 8개, GeneratingHandler 의존 |
| 5 | CompletedHandler | 🟡 중간 | 중 | EditHandler, GeneratingHandler 의존 |

---

## 6. 핵심 설계 원칙

1. Orchestrator는 라우터 역할만 수행 — 상태 판단 → handler 위임 → 결과 반환
2. 각 handler는 생성자 주입으로 의존성 수신 — Orchestrator 인스턴스 참조 금지
3. handler 간 순환 참조 방지 — CompletedHandler → EditHandler → GeneratingHandler (단방향)
4. 모듈 레벨 함수는 해당 handler의 static method로 이동
5. main.py 호환용 위임 메서드는 orchestrator.py에 유지 (API 표면 변경 최소화)
