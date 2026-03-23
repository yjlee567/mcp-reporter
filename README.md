# MCP Reporter

AI 기반 대화형 보고서 생성 시스템

## 프로젝트 개요

MCP Reporter는 사용자와 자연어로 대화하며 외부 데이터를 수집하고, AI로 분석하여 전문 한국어 보고서를 자동 생성하는 시스템입니다.
[Model Context Protocol(MCP)](https://modelcontextprotocol.io/)을 활용한 플러그인 아키텍처로, 데이터 소스와 출력 형식을 유연하게 확장할 수 있습니다.

---

## 전체 아키텍처

```
┌──────────────────┐        WebSocket         ┌──────────────────────┐       MCP (stdio/SSE)      ┌───────────────────────────┐
│                  │  ◄──────────────────────► │                      │  ◄──────────────────────►  │                           │
│   Web (Frontend) │                           │    API (Backend)     │                            │  MCP Server (Report Engine)│
│                  │                           │                      │                            │                           │
│  React 18 + TS   │                           │  FastAPI + LangChain │                            │  Python MCP SDK           │
│  Zustand         │                           │  Orchestrator 패턴    │                            │  Plugin Architecture      │
│  TailwindCSS     │                           │  Session 관리         │                            │  Multi-LLM / Multi-Export │
└──────────────────┘                           └──────────────────────┘                            └───────────────────────────┘
```

시스템은 3개의 독립 컴포넌트로 구성됩니다:

| 컴포넌트 | 역할 | 기술 스택 |
|---------|------|----------|
| `web/` | 채팅 UI, 보고서 다운로드, 실시간 스트리밍 | React 18, TypeScript, Zustand, TailwindCSS |
| `api/` | 대화 오케스트레이션, 세션 관리, MCP 클라이언트 | FastAPI, LangChain, Python 3.11+ |
| `unified-mcp-reporter/` | 보고서 생성 엔진, 데이터 수집 플러그인, 파일 변환 | Python MCP SDK, asyncio |

---

## 실행 구조

API 서버를 실행하면 MCP 서버가 자동으로 함께 실행됩니다. MCP 서버를 별도로 실행할 필요가 없습니다.

```
사용자가 실행하는 것: API 서버 + Web 프론트엔드 (총 2개)

API 서버 (FastAPI) 시작
  └→ lifespan 이벤트에서 MCPClient.connect() 호출
       └→ unified-mcp-reporter/server.py를 자식 프로세스(subprocess)로 실행
            └→ stdin/stdout 파이프(stdio)로 MCP 프로토콜 통신
```

---

## 데이터 흐름 (End-to-End)

아래는 사용자가 "쇼핑몰 상품 현황 보고서 만들어줘"라고 입력했을 때의 전체 흐름입니다.

```
사용자 입력
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  Web (React)                                                                │
│                                                                             │
│  ChatWindow ──► useChatStore (Zustand) ──► useWebSocket ──► WebSocket 전송  │
└─────────────────────────────────────────────────────────────────────────────┘
    │ WebSocket (ws://localhost:8000/ws/chat/{session_id})
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  API (FastAPI)                                                              │
│                                                                             │
│  main.py (WebSocket 엔드포인트)                                              │
│    │                                                                        │
│    ▼                                                                        │
│  Orchestrator.process(session_id, message)                                  │
│    │                                                                        │
│    ├─ [COLLECTING] IntentAnalyzer ──► 슬롯 추출 (data_source, topic 등)      │
│    │    │                                                                   │
│    │    ├─ 데이터 수집 필요 → MCPClient.call_tool("get_products", {...})     │
│    │    ├─ 템플릿 선택 필요 → 사용자에게 선택 UI 전송                          │
│    │    └─ 모든 슬롯 충족 → GENERATING으로 전환                               │
│    │                                                                        │
│    ├─ [GENERATING] MCPClient.call_tool("generate_report", {...})            │
│    │    └─ 보고서 생성 완료 → COMPLETED로 전환                                │
│    │                                                                        │
│    └─ [COMPLETED] CompletedInterpreter                                      │
│         ├─ "다운로드" → MCPClient.call_tool("export_report", {...})          │
│         ├─ "수정해줘" → 보고서 재생성                                         │
│         └─ "새 보고서" → 세션 리셋 → COLLECTING                              │
└─────────────────────────────────────────────────────────────────────────────┘
    │ MCP Protocol (stdio pipe)
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  MCP Server (unified-mcp-reporter)                                          │
│                                                                             │
│  ┌─────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐  │
│  │  Plugins     │   │  Reporter    │   │  Exporters   │   │  LLM/Image   │  │
│  │             │   │              │   │              │   │  Providers   │  │
│  │ FakeStore   │   │ 템플릿 로드    │   │ Markdown     │   │ Anthropic    │  │
│  │ HackerNews  │   │ LLM 분석      │   │ DOCX         │   │ OpenAI       │  │
│  │ JSONPlace.. │   │ 보고서 구조화   │   │ XLSX         │   │ Gemini       │  │
│  │ DummyUser   │   │ 이미지 생성    │   │ PDF          │   │ DALL-E       │  │
│  └─────────────┘   └──────────────┘   └──────────────┘   └──────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 대화 상태 머신 (State Machine)

Orchestrator는 3개의 상태로 대화 흐름을 관리합니다.

```
                    ┌─────────────────────────────────────────────┐
                    │                                             │
                    ▼                                             │
             ┌─────────────┐                                     │
             │             │  슬롯 미충족 → 질문/선택 UI           │
     시작 ──►│  COLLECTING  │◄────────────────────┐               │
             │             │                      │               │
             └──────┬──────┘                      │               │
                    │                             │               │
          모든 슬롯 충족                            │               │
          (data + template)                       │               │
                    │                             │               │
                    ▼                             │               │
             ┌─────────────┐                      │               │
             │             │                      │               │
             │ GENERATING  │──── 생성 실패 ────────┘               │
             │             │                                      │
             └──────┬──────┘                                      │
                    │                                             │
              생성 완료                                            │
                    │                                             │
                    ▼                                             │
             ┌─────────────┐                                      │
             │             │  수정/다운로드/형식변환                  │
             │  COMPLETED  │◄─────────────────┐                   │
             │             │──────────────────┘                   │
             └──────┬──────┘                                      │
                    │                                             │
              "새 보고서"                                          │
                    │                                             │
                    └─────────────────────────────────────────────┘
```

### 슬롯 (Slots)

COLLECTING 상태에서 IntentAnalyzer가 사용자 입력으로부터 추출하는 정보:

| 슬롯 | 설명 | 예시 | 필수 |
|------|------|------|------|
| `data_source` | 데이터를 가져올 MCP Tool명 | `get_products`, `get_hn_top_stories` | ✅ |
| `data` | 수집된 원본 데이터 | (자동 수집) | ✅ |
| `topic` | 보고서 주제 | "쇼핑몰 상품 현황 분석" | ✅ |
| `template` | 보고서 템플릿 | `default`, `executive`, `technical`, `trend`, `custom` | ✅ |
| `format` | 출력 형식 | `pdf`, `docx`, `xlsx`, `md` | ❌ |
| `filename` | 파일명 | "상품_현황_보고서" | ❌ |
| `content_requirements` | 시각화 요구사항 | 이미지, 차트, 표 등 | ❌ |
| `custom_config` | 커스텀 섹션 구성 | `{sections: [...], style: "detailed"}` | ❌ |

---

## 컴포넌트 상세

### 1. Web Frontend (`web/`)

React 기반 채팅 인터페이스입니다.

```
web/src/
├── App.tsx                    # 앱 진입점, 세션 생성
├── components/
│   └── ChatWindow.tsx         # 채팅 UI (메시지, 선택지, 다운로드)
├── hooks/
│   └── useWebSocket.ts        # WebSocket 연결 관리 (싱글톤, 재연결)
├── stores/
│   └── chatStore.ts           # Zustand 상태 관리 (메시지, 세션, 스트리밍)
├── lib/
│   └── api.ts                 # REST/WebSocket API 클라이언트
└── types/
    └── index.ts               # TypeScript 타입 정의
```

주요 메시지 타입:
- `text` — 일반 대화
- `template_selection` — 템플릿 선택 카드 UI
- `format_selection` — 출력 형식 선택 버튼
- `file_ready` — 파일명 편집 + 다운로드 UI
- `report_revised` — 수정 완료 + 재다운로드

### 2. API Backend (`api/`)

대화 흐름의 두뇌 역할을 합니다. Orchestrator 패턴으로 상태 기반 대화를 관리합니다.

```
api/
├── main.py                    # FastAPI 앱, WebSocket/REST 엔드포인트
├── mcp_client.py              # MCP 서버 통신 (stdio/SSE)
├── conversation_manager.py    # Orchestrator 래퍼 (하위 호환)
├── core/
│   ├── orchestrator.py        # 핵심: 대화 흐름 조율 (State Machine)
│   ├── state.py               # 상태 Enum, ReportRequestState, 전이 테이블
│   ├── session.py             # 세션 CRUD, LLM 인스턴스 관리
│   ├── prompt_builder.py      # 콘텐츠 요구사항 → LLM 프롬프트 변환
│   ├── template_selector.py   # 템플릿 자동 추천/호환성 검증
│   └── tool_registry.py       # LLM tool 키 → MCP Tool명 매핑
├── analyzers/
│   └── intent_analyzer.py     # COLLECTING 상태 전용 슬롯 추출기
├── interpreters/              # 각 상태별 사용자 입력 해석기
│   ├── base.py                # 추상 클래스 (JSON 추출 유틸 포함)
│   ├── completed_interpreter.py
│   ├── revision_interpreter.py
│   ├── format_interpreter.py
│   ├── template_interpreter.py
│   ├── customize_interpreter.py
│   └── file_ready_interpreter.py
└── llm/
    └── llm_factory.py         # LLM 인스턴스 팩토리 (Claude/GPT/Gemini)
```

### 3. MCP Server (`unified-mcp-reporter/`)

보고서 생성 엔진입니다. 플러그인으로 데이터 소스를 확장하고, 다양한 형식으로 내보낼 수 있습니다.

```
unified-mcp-reporter/
├── server.py                  # MCP 서버 진입점 (stdio/SSE)
├── config.py                  # 환경변수 설정
├── core/
│   ├── plugin_base.py         # 플러그인 추상 클래스 (BasePlugin)
│   ├── registry.py            # 플러그인/Tool 중앙 레지스트리
│   ├── loader.py              # 플러그인 자동 발견 및 로드
│   ├── reporter.py            # 보고서 생성 핵심 (LLM 분석 + 구조화)
│   ├── template_loader.py     # 템플릿 JSON 로드
│   ├── llm_base.py            # LLM Provider 추상 클래스
│   ├── llm_loader.py          # LLM Provider 자동 로드
│   ├── llm_registry.py        # LLM Provider 레지스트리
│   └── image_manager.py       # AI 이미지 생성/관리 (병렬, retry)
├── plugins/                   # 데이터 수집 플러그인
│   ├── fakestore_plugin.py    # FakeStore API (상품, 장바구니)
│   ├── hackernews_plugin.py   # Hacker News API (인기글)
│   ├── jsonplaceholder_plugin.py  # JSONPlaceholder (게시글, 할일)
│   └── dummy_user_plugin.py   # DummyJSON (사용자 데이터)
├── exporters/                 # 파일 변환기
│   ├── base.py                # Exporter 추상 클래스
│   ├── md_exporter.py         # Markdown
│   ├── docx_exporter.py       # Word (python-docx)
│   ├── xlsx_exporter.py       # Excel (openpyxl)
│   ├── pdf_exporter.py        # PDF (reportlab)
│   └── export_tool.py         # MCP Tool 래퍼
├── llm/                       # LLM Provider 구현체
│   ├── anthropic_provider.py  # Claude
│   ├── openai_provider.py     # GPT
│   └── gemini_provider.py     # Gemini
├── image_providers/           # 이미지 생성 Provider
│   ├── dalle_provider.py      # DALL-E
│   └── imagen_provider.py     # Imagen
├── templates/                 # 보고서 템플릿 (JSON)
│   ├── default.json           # 기본 분석형
│   ├── executive.json         # 경영진 요약형
│   ├── technical.json         # 기술 분석형
│   └── trend.json             # 트렌드 분석형
└── models/
    └── schema.py              # 데이터 스키마 (NormalizedDataset 등)
```

---

## 플러그인 시스템

새로운 데이터 소스를 추가하려면 `BasePlugin`을 상속하여 `plugins/` 디렉토리에 파일을 추가하면 됩니다.
서버 시작 시 `PluginLoader`가 자동으로 발견하고 등록합니다.

```python
# plugins/my_plugin.py
from core.plugin_base import BasePlugin, ToolDefinition

class MyPlugin(BasePlugin):
    """내 데이터 소스 플러그인"""

    def get_tools(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(
                name="get_my_data",
                description="내 데이터를 가져옵니다",
                input_schema={
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer", "default": 10}
                    }
                },
                handler=self.fetch_data
            )
        ]

    async def fetch_data(self, arguments: dict) -> str:
        # 데이터 수집 로직
        import json
        return json.dumps({"source": "MyData", "items": [...]})
```

플러그인 추가 후 `api/core/tool_registry.py`에 Tool 매핑을 등록하면 Orchestrator가 자동으로 인식합니다.

---

## 실행 방법

### 사전 준비: 환경변수 설정

```bash
# MCP 서버 환경변수
cp unified-mcp-reporter/.env.example unified-mcp-reporter/.env

# Web 환경변수
cp web/.env.example web/.env
```

`api/.env`는 아래 환경변수 섹션을 참고하여 직접 생성합니다.

### 1. MCP 서버 의존성 설치 (최초 1회)

```bash
cd unified-mcp-reporter
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e .
deactivate
```

### 2. API 서버 실행

```bash
cd api
python -m venv .venv
source .venv/bin/activate
pip install -e .
python main.py
```

정상 실행 시:
```
🚀 API 서버 시작 중...
🔌 MCP 서버 연결 시도 (1/3)...
✅ MCP 서버 연결 완료
📋 사용 가능한 Tool: N개
```

### 3. Web 프론트엔드 실행

```bash
cd web
npm install
npm run dev
```

브라우저에서 http://localhost:5173 접속

### (선택) MCP 서버 단독 실행 (SSE 모드)

```bash
# unified-mcp-reporter/.env에서 MCP_TRANSPORT=sse로 변경
# api/.env에서도 MCP_TRANSPORT=sse, MCP_SSE_URL=http://localhost:8080/sse로 변경

cd unified-mcp-reporter
source .venv/bin/activate
python server.py
```

---

## 환경변수

### API 서버 (`api/.env`)

```env
# 서버 설정
HOST=0.0.0.0
PORT=8000

# MCP 서버 연결 (stdio 모드 - 기본값)
MCP_TRANSPORT=stdio
MCP_PYTHON_PATH=../unified-mcp-reporter/.venv/bin/python3
MCP_SERVER_PATH=../unified-mcp-reporter/server.py

# MCP 서버 연결 (SSE 모드 - 선택)
# MCP_TRANSPORT=sse
# MCP_SSE_URL=http://localhost:8080/sse

# CORS 설정
CORS_ORIGINS=http://localhost:5173,http://localhost:3000

# LLM Provider (대화 오케스트레이션용)
ANTHROPIC_API_KEY=your_key
ANTHROPIC_MODEL=claude-sonnet-4-6

OPENAI_API_KEY=your_key
OPENAI_MODEL=gpt-4o

GOOGLE_API_KEY=your_key
GEMINI_MODEL=gemini-2.5-flash
```

### MCP 서버 (`unified-mcp-reporter/.env`)

```env
# LLM Provider (보고서 생성용)
ANTHROPIC_API_KEY=your_key
OPENAI_API_KEY=your_key
GOOGLE_API_KEY=your_key

# 이미지 생성 Provider
IMAGE_PROVIDER=dalle
```

### Web 프론트엔드 (`web/.env`)

```env
VITE_API_URL=http://localhost:8000
VITE_WS_URL=ws://localhost:8000
VITE_LLM_PROVIDER=claude
```

---

## 주요 기능

- 대화형 보고서 생성 (자연어 대화로 보고서 요청/수정/다운로드)
- 다중 LLM 지원 (Claude, GPT, Gemini — 런타임 전환 가능)
- 플러그인 기반 데이터 수집 (새 API 추가 시 플러그인 파일 1개만 작성)
- 5종 템플릿 (기본/경영진/기술/트렌드/커스텀) + 자동 추천
- 4종 출력 형식 (PDF, DOCX, XLSX, Markdown)
- AI 이미지 생성 (DALL-E, Imagen) — 보고서 내 자동 삽입
- 실시간 WebSocket 스트리밍
- 보고서 수정 (섹션 편집, 시각화 추가/제거, 파일명 변경)

## 기술 스택

| 영역 | 기술 |
|------|------|
| Frontend | React 18, TypeScript, Zustand, TailwindCSS, Vite |
| Backend | FastAPI, LangChain, Python 3.11+ |
| MCP Server | Python MCP SDK, asyncio |
| AI | Anthropic Claude, OpenAI GPT, Google Gemini |
| Image | DALL-E, Imagen |
| Export | python-docx, reportlab, openpyxl, matplotlib |

## 라이선스

MIT
