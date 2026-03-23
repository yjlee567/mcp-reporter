# 코드 품질 전수 조사 결과

> 대상: `api/core/orchestrator.py`, `api/core/handlers/`, `api/core/edit_analyzer.py`, `api/core/utils.py`
> 일시: 2026-03-23

---

## 1. orchestrator 참조 문제

### 결론: 문제 없음 (0건)

모든 핸들러에서 `self.orchestrator.xxx()` 형태의 직접 참조는 **0건**입니다.

리팩토링이 완료되어 각 핸들러는 생성자에서 필요한 의존성(`session_manager`, `mcp_client`, `prompt_loader`, `edit_analyzer`, `intent_analyzer_getter`)을 직접 주입받고 있습니다.

---

## 2. static 메서드 → utils.py 불필요 레이어 문제

### 결론: 문제 없음 (0건)

static 메서드가 utils.py를 import해서 호출하고, 그 static을 내부에서 또 호출하는 구조는 존재하지 않습니다.

모든 핸들러가 `from ..utils import ...` 형태로 utils 함수를 직접 import하여 사용합니다.

---

## 3. 중복 코드

### 3-1. `apply_remove_types` 호출 비대칭

| 파일 | 줄 | 설명 |
|---|---|---|
| `edit_handler.py` | 226 | `_regenerate_report()` 내부에서 `apply_remove_types()` 호출 |
| `edit_handler.py` | 393 | `handle_edit_action()` TYPE2 분기에서 `apply_remove_types()` 별도 호출 |
| `generating_handler.py` | 261 | `trigger_report_generation()` 내부에서 `apply_remove_types()` 호출 |

**문제:** `_regenerate_report()`는 내부에서 후처리를 수행하지만, `edit_analyzer.partial_regenerate()`는 호출자가 후처리를 해야 하는 비대칭 구조. 중복은 아니지만 일관성 문제가 있어 호출자 실수 가능성이 있음.

### 3-2. `report_store` 저장 로직 중복

| 파일 | 줄 | 설명 |
|---|---|---|
| `edit_handler.py` | 130~175 | `save_edit_result()` — 새 report_id 생성, report_store 저장, context 업데이트 |
| `edit_handler.py` | 527~555 | `execute_revise()` — 거의 동일한 로직을 인라인으로 직접 구현 |
| `generating_handler.py` | 268~285 | `trigger_report_generation()` — report_store 저장 로직 인라인 구현 |

**문제:** `save_edit_result()`라는 메서드가 존재하는데, `execute_revise()`와 `trigger_report_generation()`은 이를 사용하지 않고 각자 인라인으로 구현. 특히 `execute_revise()`는 **같은 클래스 내**에 `save_edit_result()`가 있는데도 미사용.

### 3-3. `execute_revise()`와 `handle_edit_action()` TYPE1 흐름 중복

| 파일 | 줄 | 설명 |
|---|---|---|
| `edit_handler.py` | 404~440 | `handle_edit_action()` TYPE1 경로: `build_revision_prompt()` → `_regenerate_report()` → 저장 |
| `edit_handler.py` | 510~530 | `execute_revise()`: 동일한 `build_revision_prompt()` → `_regenerate_report()` → 저장 패턴 |

**문제:** 두 메서드가 거의 동일한 흐름을 별도로 구현. `execute_revise()`를 `handle_edit_action()`으로 통합하거나 공통 private 메서드 추출 필요.

### 3-4. `custom_config` 병합 + `flatten_length_config` 패턴 중복

| 파일 | 줄 | 설명 |
|---|---|---|
| `edit_handler.py` | 408~435 | `handle_edit_action()` 내 custom_config 병합 |
| `generating_handler.py` | 210~215 | `trigger_report_generation()` 내 `flatten_length_config` 호출 |

**문제:** 동일한 `flatten_length_config` → `clean_custom_config` 패턴이 두 곳에서 반복.

### 3-5. `format_selection` 메시지 구조 중복

| 파일 | 줄 | 설명 |
|---|---|---|
| `generating_handler.py` | 119~127 | format 선택 옵션 메시지 (md/docx/xlsx/pdf) |
| `completed_handler.py` | 247~254 | format 선택 옵션 메시지 (md/docx/xlsx/pdf) |

**문제:** 동일한 4개 옵션 메시지 구조가 하드코딩으로 중복.

---

## 4. orchestrator.py에 남아있으면 안 되는 코드

| 메서드 | 줄 | 설명 |
|---|---|---|
| `create_session()` | 165 | `session_manager.create()`에 위임만 하는 패스스루 |
| `update_state()` | 169 | `session_manager.update_state()`에 위임만 하는 패스스루 |
| `update_context()` | 173 | `session_manager.update_context()`에 위임만 하는 패스스루 |
| `get_context()` | 177 | `session_manager.get_context()`에 위임만 하는 패스스루 |
| `get_state()` | 181 | `session_manager.get_state()`에 위임만 하는 패스스루 |
| `update_llm_provider()` | 185 | `session_manager.update_llm_provider()`에 위임만 하는 패스스루 |
| `delete_session()` | 189 | `session_manager.delete()`에 위임만 하는 패스스루 |
| `get_conversation_history()` | 193 | `session_manager.get_conversation_history()`에 위임만 하는 패스스루 |
| `sessions` (property) | 199 | `session_manager.sessions`에 위임만 하는 패스스루 |

총 **9개** 메서드/프로퍼티가 `main.py` 호환용으로 남아있는 순수 위임 코드입니다.
`main.py`가 `orchestrator.session_manager`를 직접 사용하도록 변경하면 전부 제거 가능합니다.

---

## 5. 핸들러에서 직접 처리해야 하는데 orchestrator를 경유하는 코드

### 5-1. `mcp_client` 접근

**문제 없음.** 모든 핸들러가 생성자에서 `mcp_client`를 직접 주입받아 `self.mcp_client.call_tool()`로 직접 호출합니다. orchestrator를 경유하는 `_execute_tool` 같은 패턴은 없습니다.

### 5-2. `edit_handler`의 불필요한 `prompt_loader` 의존성

| 파일 | 줄 | 설명 |
|---|---|---|
| `edit_handler.py` | 38 | 생성자에서 `self.prompt_loader = prompt_loader`로 주입 |

**문제:** `edit_handler` 내부에서 `self.prompt_loader`를 직접 사용하는 코드가 **0건**. `edit_analyzer`가 내부적으로 `prompt_loader`를 사용하므로 `edit_handler`에서의 주입은 불필요한 의존성.

### 5-3. `intent_analyzer_getter` 콜백 패턴

| 파일 | 줄 | 설명 |
|---|---|---|
| `collecting_handler.py` | 141 | `intent_analyzer_getter` 콜백으로 주입 |
| `completed_handler.py` | 30 | `intent_analyzer_getter` 콜백으로 주입 |

**문제:** 두 핸들러 모두 `orchestrator.get_intent_analyzer`를 콜백으로 받아 사용. DI 패턴으로 나쁘지 않지만, `IntentAnalyzer` 캐시 로직이 orchestrator에만 있어서 핸들러가 독립적으로 테스트하기 어려움. `IntentAnalyzerCache` 같은 별도 클래스로 분리하면 개선 가능.

---

## 수정 우선순위

| 우선순위 | 문제 | 이유 |
|---|---|---|
| **P1 (높음)** | 3-2. `execute_revise()`가 `save_edit_result()` 미사용 | 같은 클래스 내 중복, 저장 로직 불일치로 버그 발생 가능성 높음 |
| **P1 (높음)** | 3-3. `execute_revise()`와 `handle_edit_action()` TYPE1 중복 | 통합 또는 공통 private 메서드 추출 필요 |
| **P2 (중간)** | 4. orchestrator.py 패스스루 메서드 9개 | `main.py`에서 `orchestrator.session_manager` 직접 사용으로 전환 후 제거 |
| **P2 (중간)** | 5-2. `edit_handler`의 불필요한 `prompt_loader` 의존성 | 사용하지 않는 의존성 제거 |
| **P3 (낮음)** | 3-1. `apply_remove_types` 호출 비대칭 | `partial_regenerate` 내부에서 후처리하도록 통일하면 호출자 실수 방지 |
| **P3 (낮음)** | 3-5. `format_selection` 메시지 중복 | 상수 또는 헬퍼 함수로 추출 |
| **P3 (낮음)** | 3-4. `custom_config` 병합 패턴 중복 | 공통 함수로 추출 가능하나 컨텍스트가 약간 다름 |
| **P4 (개선)** | 5-3. `IntentAnalyzer` 캐시를 별도 클래스로 분리 | 테스트 용이성 향상, 현재 동작에는 문제 없음 |
