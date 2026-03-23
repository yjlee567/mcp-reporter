# MCP Reporter - Architecture Document

## 1. 프로젝트 개요

### 목적

대화형 인터페이스를 통해 사용자의 자연어 요청을 분석하고, 외부 데이터를 수집하여 LLM 기반 보고서를 자동 생성하는 시스템.

### 핵심 기능

- 자연어 기반 보고서 요청 (슬롯 추출 → 데이터 수집 → 보고서 생성)
- 멀티스텝 데이터 파이프라인 (PipelineExecutor)
- 플러그인 기반 데이터 소스 확장
- 다중 LLM Provider 지원 (Anthropic, OpenAI, Gemini)
- 다중 Export 형식 (PDF, DOCX, XLSX, Markdown)
- 보고서 수정 (전체 재생성 / 부분 재생성 / 후처리)
- analytical / document 보고서 타입

### 기술 스택

| 레이어 | 기술 |
|---|---|
| Frontend (web) | React, WebSocket |
| Backend (api) | FastAPI, LangChain, WebSocket |
| MCP Server (unified-mcp-reporter) | MCP Protocol (stdio), matplotlib, Pillow |
| LLM | Anthropic Claude, OpenAI GPT, Google Gemini |
| Export | ReportLab (PDF), python-docx (DOCX), openpyxl (XLSX) |

### 전체 아키텍처

```mermaid
graph TB
    subgraph "Frontend (Web)"
        UI[React UI]
    end

    subgraph "Backend (api)"
        WS[WebSocket Endpoint]
        ORC[Orchestrator]
        IA[IntentAnalyzer]
        EA[EditAnalyzer]
        SM[SessionManager]
        PE[PipelineExecutor]
        MCP_C[MCPClient]
        INT[Interpreters]
    end

    subgraph "MCP Server (unified-mcp-reporter)"
        SRV[MCP Server]
        REP[Reporter]
        PLG[Plugins]
        EXP[Exporters]
        LLM_R[LLM Registry]
        IMG[ImageManager]
    end

    subgraph "External"
        LLM_API[LLM APIs]
        IMG_API[Image Generation APIs]
        DATA_API[Data APIs]
    end

    UI <-->|WebSocket| WS
    WS --> ORC
    ORC --> IA
    ORC --> SM
    ORC --> PE
    ORC --> INT
    IA -->|"LangChain 직접 호출"| LLM_API
    ORC --> EA
    EA -->|"LangChain 직접 호출"| LLM_API
    PE --> MCP_C
    MCP_C <-->|stdio| SRV
    SRV --> REP
    SRV --> PLG
    SRV --> EXP
    REP -->|"자체 LLM Registry"| LLM_R
    LLM_R --> LLM_API
    PLG --> DATA_API
    REP --> IMG
    IMG --> IMG_API
```

## 2. 시스템 구성

### 3-레이어 아키텍처

```mermaid
graph LR
    subgraph "Layer 1: web"
        A[React Frontend]
    end
    subgraph "Layer 2: api"
        B[FastAPI Backend]
    end
    subgraph "Layer 3: unified-mcp-reporter"
        C[MCP Server]
    end

    A <-->|"WebSocket (JSON)"| B
    B <-->|"stdio (MCP Protocol)"| C
```

#### Layer 1: web (Frontend)
- React 기반 채팅 UI
- WebSocket으로 api 레이어와 실시간 통신
- 메시지 타입별 UI 렌더링 (message, loading, template_selection, file_ready 등)

#### Layer 2: api (Backend)
- FastAPI 서버 (`main.py`)
- 핵심 역할: 대화 상태 관리, 의도 분석, 보고서 생성 오케스트레이션
- 주요 컴포넌트:
  - `Orchestrator`: 상태머신 기반 대화 흐름 제어
  - `IntentAnalyzer`: LLM 기반 사용자 의도/슬롯 추출
  - `EditAnalyzer`: LLM 기반 수정 유형 분류 및 부분 재생성
  - `SessionManager`: 세션별 상태, 컨텍스트, 보고서 관리
  - `PipelineExecutor`: 멀티스텝 데이터 수집 파이프라인
  - `MCPClient`: MCP 서버와 stdio 통신
  - `Interpreters`: 상태별 사용자 입력 해석기

#### Layer 3: unified-mcp-reporter (MCP Server)
- MCP Protocol 기반 Tool 서버
- 핵심 역할: 데이터 수집(플러그인), 보고서 생성(LLM), 파일 Export
- 주요 컴포넌트:
  - `Reporter`: LLM 호출 → 보고서 JSON 생성
  - `Plugins`: 외부 API 데이터 수집 (PokeAPI, HackerNews, OpenLibrary)
  - `Exporters`: 보고서 JSON → 파일 변환 (PDF, DOCX, XLSX, MD)
  - `ImageManager`: 이미지 생성 파이프라인 (DALL-E, Imagen)

### 레이어 간 통신

| 구간 | 프로토콜 | 데이터 형식 |
|---|---|---|
| web ↔ api | WebSocket | JSON (`{type, content, ...}`) |
| api ↔ unified-mcp-reporter | stdio (MCP) | MCP Protocol (JSON-RPC) |
| api → LLM (IntentAnalyzer) | HTTP | LangChain 추상화 |
| api → LLM (EditAnalyzer) | HTTP | LangChain 추상화 |
| unified-mcp-reporter → LLM (Reporter) | HTTP | Provider별 SDK |
| unified-mcp-reporter → External APIs | HTTP | REST API |

## 3. 보고서 생성 전체 플로우

```mermaid
sequenceDiagram
    participant U as User (Web)
    participant WS as WebSocket
    participant O as Orchestrator
    participant IA as IntentAnalyzer
    participant SM as SessionManager
    participant PE as PipelineExecutor
    participant MC as MCPClient
    participant MCP as MCP Server
    participant R as Reporter
    participant LLM as LLM API
    participant EX as Exporter

    U->>WS: 메시지 전송 ("1세대 포켓몬 보고서 만들어줘")
    WS->>O: process(session_id, message, report_store)

    Note over O: COLLECTING 상태

    O->>IA: analyze(message, state, context)
    IA->>LLM: 슬롯 추출 요청
    LLM-->>IA: {slots: {data_source, topic, report_type, ...}}
    IA-->>O: 추출된 슬롯

    O->>SM: 슬롯 업데이트 (data_source, topic 등)

    Note over O: 데이터 수집

    O->>PE: execute(data_source_steps)
    PE->>MC: call_tool("get_pokemon_list", params)
    MC->>MCP: MCP Tool 호출 (stdio)
    MCP-->>MC: 데이터 JSON
    MC-->>PE: raw result
    PE->>PE: extract 경로로 값 추출
    PE-->>O: PipelineResult

    O->>SM: data 슬롯 저장

    Note over O: 템플릿 선택 (analytical만)

    O-->>WS: template_selection 메시지
    WS-->>U: 템플릿 선택 UI
    U->>WS: 템플릿 선택
    WS->>O: process(session_id, "default")

    Note over O: GENERATING 상태

    O->>MC: call_tool("generate_report", params)
    MC->>MCP: generate_report 호출
    MCP->>R: generate_report_handler(arguments)
    R->>R: 템플릿 로드 + 프롬프트 빌드
    R->>LLM: system_prompt + user_prompt
    LLM-->>R: 보고서 JSON
    R->>R: 후처리 (시각화, prohibition 검증)
    R-->>MCP: {status: "success", report: {...}}
    MCP-->>MC: 결과 JSON
    MC-->>O: report_data

    Note over O: COMPLETED 상태

    O-->>WS: format_selection 메시지
    WS-->>U: 형식 선택 UI
    U->>WS: "pdf로 다운로드"

    O->>MC: call_tool("export_report", {report_data, format, filename})
    MC->>MCP: export_report 호출
    MCP->>EX: exporter.export(report_data)
    EX-->>MCP: file_bytes (base64)
    MCP-->>MC: {file_data, filename, media_type}
    MC-->>O: export 결과

    O-->>WS: file_ready 메시지
    WS-->>U: 다운로드 링크
```

### 단계별 상세

#### 3.1 사용자 입력 → WebSocket → FastAPI

`main.py`의 `websocket_chat` 핸들러가 WebSocket 메시지를 수신하고, `orchestrator.process()`를 호출합니다. 결과의 `messages` 배열을 순서대로 클라이언트에 전송합니다.

```python
result = await orchestrator.process(session_id, message_content, report_store)
for msg in result.get("messages", []):
    await websocket.send_json(msg)
```

#### 3.2 IntentAnalyzer → 슬롯 추출

`IntentAnalyzer.analyze()`가 LLM을 호출하여 사용자 메시지에서 슬롯을 추출합니다.

추출 슬롯:
- `data_source`: 데이터 수집 Tool + 파라미터 (배열 형태, 멀티스텝 지원)
- `topic`: 보고서 주제
- `template`: 템플릿 ID
- `format`: 출력 형식 (pdf/docx/xlsx/md)
- `filename`: 파일명
- `report_type`: analytical / document
- `visualization_changes`: 시각화 변경 요청
- `custom_config`: 커스텀 구성 (스타일, 섹션 등)

프롬프트 구성:
- `intent_base.txt`: 기본 시스템 프롬프트
- `slot_definitions/*.txt`: 슬롯별 정의 (자동 결합)
- `examples/*.txt`: 선택적 예시 로드 (키워드 매칭)

#### 3.3 데이터 수집 (PipelineExecutor)

`data_source` 슬롯이 배열 형태로 정규화된 후, `PipelineExecutor`가 순차 실행합니다.

```python
pipeline = PipelineExecutor(mcp_client)
result = await pipeline.execute([
    {"tool": "get_pokemon_list", "params": {"limit": 151}, "extract": "pokemon[0].name"},
    {"tool": "get_pokemon_detail", "params": {"name_or_id": "{step1.extract}"}},
])
```

#### 3.4 보고서 생성 (LLM 호출)

`Reporter.generate_report_handler()`가 프롬프트를 빌드하고 LLM을 호출합니다.

프롬프트 빌드 (`_build_prompts`):
1. `base_system.txt` → 시스템 프롬프트 (보고서 유형, 템플릿, 시각화 규칙)
2. `analytical_report.txt` 또는 `document_report.txt` → 유저 프롬프트
3. `visualization_rules.txt` → 시각화 규칙 (analytical만)
4. `prohibition_rules.txt` → 금지 규칙 (remove_types 기반)

섹션 수가 임계값 이상이면 `_generate_section_by_section()`으로 분할 생성합니다.

#### 3.5 시각화 처리

- 차트: LLM이 JSON의 `charts` 배열에 차트 설정 생성 → Exporter에서 `ChartGenerator`(matplotlib)로 이미지 변환
- 표: LLM이 `tables` 배열에 데이터 생성 → Exporter에서 렌더링
- 이미지: LLM이 `artifacts` 배열에 프롬프트 생성 → `ImageManager`가 DALL-E/Imagen으로 이미지 생성

#### 3.6 Export

`export_report` Tool이 보고서 JSON을 받아 형식별 Exporter로 변환합니다.

| Exporter | 파일 형식 | 핵심 라이브러리 |
|---|---|---|
| `PdfExporter` | PDF | ReportLab |
| `DocxExporter` | DOCX | python-docx |
| `XlsxExporter` | XLSX | openpyxl |
| `MdExporter` | Markdown | 순수 문자열 처리 |

모든 Exporter는 `BaseExporter`를 상속하며, `can_handle()`, `export()`, `get_media_type()`을 구현합니다.

## 4. 상태머신 (Orchestrator)

### 상태 정의

```python
class ConversationState(Enum):
    COLLECTING  = "collecting"   # 슬롯 채우는 중
    GENERATING  = "generating"   # 보고서 생성 중 (자동 실행)
    COMPLETED   = "completed"    # 생성 완료 (다운로드/수정/새 보고서 대기)
```

### 상태 전환 다이어그램

```mermaid
stateDiagram-v2
    [*] --> COLLECTING: 세션 생성

    COLLECTING --> COLLECTING: 슬롯 부족 / 템플릿 선택 대기
    COLLECTING --> GENERATING: 모든 필수 슬롯 충족

    GENERATING --> COMPLETED: 보고서 생성 성공
    GENERATING --> COLLECTING: 보고서 생성 실패

    COMPLETED --> COMPLETED: 다운로드 / 수정 / 파일명 변경
    COMPLETED --> COLLECTING: 새 보고서 요청
```

### 각 상태별 처리 로직

#### COLLECTING (`_handle_collecting`)

1. `IntentAnalyzer`로 슬롯 추출
2. greeting/out_of_scope 처리
3. 슬롯 업데이트 (`SessionManager`)
4. `custom_config` 감지 시 섹션 기반 템플릿 매칭
5. 템플릿 추천 및 사용자 선택 요청 (document 타입은 건너뜀)
6. 데이터 수집 (`PipelineExecutor`)
7. 필수 슬롯 충족 확인 → GENERATING 전환

필수 슬롯: `data_source`, `data` (+ `template` — document 타입 제외)

#### GENERATING (`_handle_generating`)

1. `trigger_report_generation()` 호출
2. `template_id` 결정 (우선순위: request.template > custom_config.base_template > context.selected_template_id > report_type fallback > "default")
3. MCP `generate_report` Tool 호출
4. 결과 파싱 및 `GeneratedReportState` 저장
5. format 미리 지정 시 바로 COMPLETED, 아니면 형식 선택 안내

#### COMPLETED (`_handle_completed`)

1. `CompletedInterpreter`로 사용자 의도 분류
2. actions 배열 처리:
   - `download`: Export 실행
   - `edit`: 수정 유형 분류 → TYPE1/TYPE2/TYPE3 처리
   - `new_report`: 세션 리셋 → COLLECTING
   - `filename_change`: 파일명 변경
   - `done`: 종료

## 5. 보고서 수정 플로우

### 수정 유형 분류

`_classify_edit_type()`이 LLM을 호출하여 수정 요청을 3가지 유형으로 분류합니다.

```mermaid
graph TD
    A[사용자 수정 요청] --> B{_classify_edit_type}
    B -->|TYPE1| C[전체 재생성]
    B -->|TYPE2| D[부분 재생성]
    B -->|TYPE3| E[후처리]

    C --> C1[generate_report 재호출]
    C1 --> C2[전체 보고서 LLM 재생성]

    D --> D1[대상 섹션 식별]
    D1 --> D2[_partial_regenerate]
    D2 --> D3[해당 섹션만 LLM 재생성]

    E --> E1[_apply_remove_types]
    E1 --> E2[JSON 직접 조작]
```

| 유형 | 설명 | 예시 | 처리 방식 |
|---|---|---|---|
| TYPE1 | 전체 재생성 | "문체를 반말로 바꿔줘", "차트 추가해줘" | `generate_report` 재호출 |
| TYPE2 | 부분 재생성 | "결론 부분을 더 자세히 써줘" | `_partial_regenerate()` — 대상 섹션만 LLM 재생성 |
| TYPE3 | 후처리 | "차트 빼줘", "결론 섹션 삭제" | `_apply_remove_types()` — JSON 직접 조작 |

### VisualizationSettings

시각화 변경 요청을 누적 관리하는 DTO입니다.

```python
class VisualizationSettings:
    remove_rules: list   # 제거 규칙 [{type, target, mode, sections, titles}]
    add_rules: list      # 추가 규칙 [{type, section, params}]
```

주요 메서드:
- `update(visualization_changes)`: add_types/remove_types 반영
- `resolve(section_name, viz_type)`: 특정 섹션의 시각화 허용 여부 판단
- `to_legacy_accumulated()`: 기존 accumulated_special 형식으로 변환

## 6. 플러그인 시스템

### BasePlugin 인터페이스

```python
class BasePlugin(ABC):
    @abstractmethod
    def get_tools(self) -> list[ToolDefinition]:
        """Tool 목록 반환"""
        pass

    async def initialize(self):
        """서버 시작 시 호출 (선택)"""
        pass

    async def cleanup(self):
        """서버 종료 시 호출 (선택)"""
        pass
```

```python
@dataclass
class ToolDefinition:
    name: str           # MCP Tool 이름
    description: str    # Tool 설명
    input_schema: dict  # JSON Schema
    handler: Callable   # 실행 함수
```

### 현재 등록된 플러그인

| 플러그인 | Tools | 데이터 소스 |
|---|---|---|
| `PokeAPIPlugin` | `get_pokemon_list`, `get_pokemon_detail`, `get_pokemon_species` | PokeAPI |
| `HackerNewsPlugin` | `get_hn_top_stories`, `get_hn_item_detail` | Hacker News API |
| `OpenLibraryPlugin` | `search_books`, `get_book_detail`, `get_trending_books` | Open Library API |

### 새 플러그인 추가 방법

1. `unified-mcp-reporter/plugins/` 디렉토리에 `{name}_plugin.py` 파일 생성
2. `BasePlugin`을 상속한 클래스 구현
3. `get_tools()`에서 `ToolDefinition` 리스트 반환
4. 각 Tool의 handler 메서드 구현 (async, JSON 문자열 반환)

```python
# plugins/my_plugin.py
from core.plugin_base import BasePlugin, ToolDefinition

class MyPlugin(BasePlugin):
    def get_tools(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(
                name="my_tool",
                description="설명",
                input_schema={"type": "object", "properties": {...}},
                handler=self.my_handler,
            )
        ]

    async def my_handler(self, arguments: dict) -> str:
        # 데이터 수집 로직
        return json.dumps(result, ensure_ascii=False)
```

`PluginLoader`가 서버 시작 시 `plugins/` 디렉토리를 스캔하여 `BasePlugin` 상속 클래스를 자동 발견 → `PluginRegistry`에 등록합니다. 별도 설정 파일 수정 불필요.

## 7. PipelineExecutor

### 동작 방식

멀티스텝 데이터 수집 파이프라인을 순차 실행하며, 이전 step의 결과를 다음 step의 파라미터로 주입합니다.

```mermaid
graph LR
    S1["Step 1: get_pokemon_list<br/>params: {limit: 151, sort_by: attack}<br/>extract: pokemon[0].name"]
    S2["Step 2: get_pokemon_detail<br/>params: {name_or_id: '{step1.extract}'}"]

    S1 -->|"extracted: 'mewtwo'"| S2
    S2 -->|"최종 결과"| R[PipelineResult]
```

1. 각 step의 `params`에서 `{stepN.extract}` 참조를 이전 결과로 치환
2. `get_tool_name()`으로 MCP Tool명 변환
3. `MCPClient.call_tool()` 실행
4. `extract` 경로로 결과에서 값 추출
5. 마지막 step의 raw 결과를 `PipelineResult.data`로 반환

### extract 경로 문법

| 문법 | 설명 | 예시 |
|---|---|---|
| `key.subkey` | 중첩 객체 접근 | `pokemon.name` |
| `key[N]` | 배열 인덱스 | `pokemon[0]` |
| `key[-1]` | 마지막 항목 | `pokemon[-1]` |
| `key[max:field]` | 필드 최대값 항목 | `pokemon[max:stats.attack].name` |
| `key[min:field]` | 필드 최소값 항목 | `pokemon[min:stats.speed].name` |

### 집계 연산

`[max:field]`와 `[min:field]`는 배열에서 특정 필드 값이 최대/최소인 항목을 선택합니다. 중첩 필드도 지원합니다 (예: `stats.attack`).

내부적으로 `_aggregate_select()` 함수가 유효한 숫자 값을 가진 항목만 필터링한 후 `max()`/`min()`으로 선택합니다.

## 8. 프롬프트 구조

### 외부화된 프롬프트 파일

프롬프트는 코드에 하드코딩하지 않고 `.txt` 파일로 외부화되어 있습니다. `PromptLoader`가 파일 로드, 캐싱, 플레이스홀더 치환을 담당합니다.

#### api/prompts/ (IntentAnalyzer, Orchestrator용)

| 파일 | 용도 |
|---|---|
| `intent_base.txt` | IntentAnalyzer 시스템 프롬프트 |
| `edit_type_classification.txt` | 수정 유형 분류 (TYPE1/TYPE2/TYPE3) |
| `section_revision.txt` | 부분 재생성 (TYPE2) 프롬프트 |
| `slot_definitions/*.txt` | 슬롯별 정의 (data_source, template, visualization_changes 등) |
| `examples/*.txt` | 선택적 예시 (키워드 매칭으로 로드) |

#### unified-mcp-reporter/prompts/ (Reporter용)

| 파일 | 용도 |
|---|---|
| `base_system.txt` | 보고서 생성 시스템 프롬프트 |
| `analytical_report.txt` | 분석형 보고서 유저 프롬프트 |
| `document_report.txt` | 문서형 보고서 유저 프롬프트 |
| `section_structure.txt` | 섹션별 분할 생성 시 구조 프롬프트 |
| `section_content.txt` | 섹션별 분할 생성 시 내용 프롬프트 |
| `visualization_rules.txt` | 시각화 규칙 (analytical만) |
| `prohibition_rules.txt` | 금지 규칙 (remove_types 기반) |
| `revision.txt` | 보고서 수정 프롬프트 |

### 동적 주입 방식

`PromptLoader.load(filename, **kwargs)`가 `{placeholder}` 형식의 플레이스홀더를 치환합니다.

```python
# 예시: base_system.txt 로드
system_prompt = self.prompt_loader.load(
    "base_system.txt",
    template_name=template['name'],
    report_type_label="분석형 (데이터 분석, 차트/표/이미지 포함)",
    visualization_system_rules=viz_rules,
    # ... 기타 변수
)
```

누락된 키는 `_PreserveDict`에 의해 원본 `{key}` 형태로 유지됩니다 (에러 방지).

파일 수정 시간(mtime) 기반 캐싱이 적용되어, 서버 재시작 없이 프롬프트 파일 수정이 반영됩니다.

### 선택적 예시 로드 로직

`IntentAnalyzer._select_examples()`가 사용자 메시지의 키워드를 분석하여 관련 예시만 선택적으로 로드합니다.

```mermaid
graph TD
    A[사용자 메시지] --> B{키워드 매칭}
    B -->|"차트, 그래프"| C[examples/visualization.txt]
    B -->|"길이, 분량"| D[examples/length.txt]
    B -->|"템플릿 선택 대기"| E[examples/template.txt]
    B -->|"항상 포함"| F[examples/greeting.txt]
    C & D & E & F --> G[결합된 예시 문자열]
```

## 9. 보고서 타입

### analytical vs document

```mermaid
graph TD
    A[보고서 요청] --> B{report_type}
    B -->|analytical| C[분석형]
    B -->|document| D[문서형]

    C --> C1[템플릿 기반 섹션 구조]
    C --> C2[차트/표/이미지 포함]
    C --> C3[analytical_report.txt 프롬프트]
    C --> C4[템플릿 선택 필요]

    D --> D1[LLM 자유 섹션 구성]
    D --> D2[텍스트 중심, 차트 없음]
    D --> D3[document_report.txt 프롬프트]
    D --> D4[템플릿 선택 건너뜀]
    D --> D5[level 1 + level 2 계층 구조]
```

| 항목 | analytical | document |
|---|---|---|
| 섹션 구조 | 템플릿 JSON에서 로드 | LLM이 주제 기반 자유 생성 |
| 시각화 | 차트, 표, 이미지 포함 | 텍스트 중심 (표만 허용) |
| 계층 구조 | level 1만 | level 1 + level 2 (children) |
| 템플릿 선택 | 필수 (default/executive/technical/trend/custom) | 건너뜀 (template_id: "document") |
| 프롬프트 | `analytical_report.txt` | `document_report.txt` |
| 후처리 | `_enforce_prohibition_rules` | `_strip_visual_elements_for_document` |

### 처리 분기 포인트

1. `_should_skip_template_selection(request)`: document 타입이면 `True` → 템플릿 선택 UI 건너뜀
2. `generate_report_handler()`: document 타입이면 빈 섹션 템플릿 생성 → LLM 자유 구성
3. `_build_prompts()`: report_type에 따라 프롬프트 파일 분기, 시각화 규칙 분기
4. `_get_section_json_schema(is_document)`: document 타입이면 children 포함 JSON 스키마
5. `trigger_report_generation()`: template_id 결정 시 report_type fallback 적용

## 10. 디렉토리 구조

```
mcp-reporter/
├── api/                              # Layer 2: FastAPI Backend
│   ├── main.py                       # FastAPI 앱, WebSocket 엔드포인트, report_store
│   ├── mcp_client.py                 # MCPClient - MCP 서버와 stdio/SSE 통신
│   ├── conversation_manager.py       # (레거시) 대화 관리
│   ├── pyproject.toml                # Python 패키지 설정
│   │
│   ├── core/                         # 핵심 비즈니스 로직
│   │   ├── orchestrator.py           # Orchestrator - 상태머신 기반 대화 흐름 제어
│   │   ├── edit_analyzer.py          # EditAnalyzer - LLM 기반 수정 유형 분류/부분 재생성
│   │   ├── state.py                  # ConversationState, ReportRequestState, VisualizationSettings
│   │   ├── session.py                # SessionManager - 세션별 상태/컨텍스트 관리
│   │   ├── pipeline_executor.py      # PipelineExecutor - 멀티스텝 데이터 수집
│   │   ├── tool_registry.py          # ToolRegistry - 동적 Tool 등록/조회
│   │   ├── template_selector.py      # 템플릿 추천/선택/호환성 검증
│   │   ├── prompt_builder.py         # ReportRequestState → LLM 프롬프트 변환
│   │   └── prompt_loader.py          # 프롬프트 파일 로드/캐싱/치환
│   │
│   ├── analyzers/
│   │   └── intent_analyzer.py        # IntentAnalyzer - LLM 기반 의도/슬롯 추출
│   │
│   ├── interpreters/                 # 상태별 사용자 입력 해석기
│   │   ├── base.py                   # BaseInterpreter
│   │   ├── completed_interpreter.py  # COMPLETED 상태 해석 (download/edit/new_report)
│   │   ├── template_interpreter.py   # 템플릿 선택 해석
│   │   ├── format_interpreter.py     # 출력 형식 선택 해석
│   │   ├── customize_interpreter.py  # 커스텀 구성 해석
│   │   ├── revision_interpreter.py   # 수정 요청 해석
│   │   └── file_ready_interpreter.py # 파일 준비 상태 해석
│   │
│   ├── llm/
│   │   └── llm_factory.py            # LLMFactory - LangChain LLM 인스턴스 생성
│   │
│   └── prompts/                      # 외부화된 프롬프트 파일
│       ├── intent_base.txt
│       ├── edit_type_classification.txt
│       ├── section_revision.txt
│       ├── slot_definitions/         # 슬롯별 정의
│       │   ├── data_source.txt
│       │   ├── template.txt
│       │   ├── visualization_changes.txt
│       │   ├── custom_config.txt
│       │   └── other_slots.txt
│       └── examples/                 # 선택적 예시
│           ├── greeting.txt
│           ├── data_source.txt
│           ├── data_source_multistep.txt
│           ├── template.txt
│           ├── visualization.txt
│           ├── visualization_advanced.txt
│           ├── length.txt
│           └── custom_config.txt
│
├── unified-mcp-reporter/            # Layer 3: MCP Server
│   ├── server.py                     # MCP 서버 진입점, Tool 스키마 등록
│   ├── config.py                     # 환경 설정 (API 키, 모델, 임계값)
│   ├── pyproject.toml
│   │
│   ├── core/                         # 핵심 모듈
│   │   ├── reporter.py               # Reporter - LLM 호출 → 보고서 JSON 생성
│   │   ├── plugin_base.py            # BasePlugin, ToolDefinition
│   │   ├── registry.py               # PluginRegistry - 플러그인/Tool 중앙 관리
│   │   ├── loader.py                 # PluginLoader - 플러그인 자동 발견/로드
│   │   ├── prompt_loader.py          # PromptLoader (MCP 서버용)
│   │   ├── template_loader.py        # 템플릿 JSON 로드
│   │   ├── image_manager.py          # ImageManager - 이미지 생성 파이프라인
│   │   ├── llm_base.py               # LLM Provider 베이스 클래스
│   │   ├── llm_loader.py             # LLM Provider 자동 로드
│   │   └── llm_registry.py           # LLM Provider 레지스트리
│   │
│   ├── plugins/                      # 데이터 수집 플러그인
│   │   ├── pokeapi_plugin.py         # PokeAPI (포켓몬 데이터)
│   │   ├── hackernews_plugin.py      # Hacker News API
│   │   └── openlibrary_plugin.py     # Open Library API
│   │
│   ├── exporters/                    # 파일 Export
│   │   ├── base.py                   # BaseExporter
│   │   ├── export_tool.py            # export_report MCP Tool
│   │   ├── pdf_exporter.py           # PDF (ReportLab)
│   │   ├── docx_exporter.py          # DOCX (python-docx)
│   │   ├── xlsx_exporter.py          # XLSX (openpyxl)
│   │   ├── md_exporter.py            # Markdown
│   │   └── chart_generator.py        # ChartGenerator (matplotlib)
│   │
│   ├── llm/                          # LLM Provider 구현
│   │   ├── anthropic_provider.py
│   │   ├── openai_provider.py
│   │   └── gemini_provider.py
│   │
│   ├── image_providers/              # 이미지 생성 Provider
│   │   ├── base.py
│   │   ├── dalle_provider.py         # DALL-E
│   │   └── imagen_provider.py        # Google Imagen
│   │
│   ├── models/
│   │   └── schema.py                 # ReportSection, NormalizedDataset 등 데이터 모델
│   │
│   ├── prompts/                      # 보고서 생성 프롬프트
│   │   ├── base_system.txt
│   │   ├── analytical_report.txt
│   │   ├── document_report.txt
│   │   ├── section_structure.txt
│   │   ├── section_content.txt
│   │   ├── visualization_rules.txt
│   │   ├── prohibition_rules.txt
│   │   └── revision.txt
│   │
│   └── templates/                    # 보고서 템플릿 JSON
│       ├── default.json
│       ├── executive.json
│       ├── technical.json
│       └── trend.json
│
└── fonts/
    └── NanumGothic.ttf               # 한글 폰트 (PDF/차트용)
```
