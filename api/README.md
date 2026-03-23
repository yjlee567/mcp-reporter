# API 서버

AI Agent의 두뇌 역할을 담당하는 FastAPI 백엔드 서버

## 역할

- 사용자와의 대화 관리 (WebSocket)
- 대화 흐름 오케스트레이션 (Orchestrator)
- 세션 및 상태 관리
- MCP 서버와의 통신 (MCP Client)
- 보고서 다운로드 API 제공

## 폴더 구조

```
api/
├── main.py                      # FastAPI 앱 진입점, WebSocket 엔드포인트
├── mcp_client.py                # MCP 서버 통신 클라이언트
├── conversation_manager.py      # 대화 관리 (deprecated)
├── core/                        # 핵심 로직
│   ├── orchestrator.py          # 대화 오케스트레이션 (핵심)
│   ├── session.py               # 세션 관리
│   ├── state.py                 # 대화 상태 정의
│   ├── prompt_builder.py        # LLM 프롬프트 생성
│   ├── template_selector.py    # 템플릿 선택 로직
│   └── tool_registry.py         # MCP Tool 레지스트리
├── interpreters/                # 응답 해석기
│   ├── base.py                  # 기본 인터프리터
│   ├── template_interpreter.py  # 템플릿 선택 해석
│   ├── customize_interpreter.py # 커스터마이징 해석
│   ├── format_interpreter.py    # 포맷 선택 해석
│   ├── revision_interpreter.py  # 수정 요청 해석
│   ├── file_ready_interpreter.py # 파일 준비 해석
│   └── completed_interpreter.py # 완료 해석
├── analyzers/                   # 분석기
│   └── intent_analyzer.py       # 사용자 의도 분석
└── llm/                         # LLM 통신
    └── llm_factory.py           # LLM Provider 팩토리
```

## 주요 클래스/함수

### main.py

- `websocket_chat(session_id)` - WebSocket 채팅 엔드포인트
- `download_report(report_id)` - 보고서 다운로드 API
- `create_session()` - 세션 생성 API
- `get_session(session_id)` - 세션 조회 API

### core/orchestrator.py

- `Orchestrator` - 대화 흐름 오케스트레이션 핵심 클래스
  - `process(session_id, message, report_store)` - 메시지 처리 메인 함수
  - `_handle_state_*()` - 각 상태별 처리 함수
  - `_call_llm()` - LLM 호출
  - `_call_mcp_tool()` - MCP Tool 호출

### core/session.py

- `SessionManager` - 세션 관리
  - `create_session(session_id, llm_provider)` - 세션 생성
  - `get_context(session_id)` - 컨텍스트 조회
  - `update_context(session_id, key, value)` - 컨텍스트 업데이트

### core/state.py

- `ConversationState` - 대화 상태 Enum
  - `IDLE` - 대기 상태
  - `TEMPLATE_SELECTION` - 템플릿 선택
  - `CONTENT_REQUIREMENT` - 내용 요구사항 수집
  - `CUSTOMIZE` - 커스터마이징
  - `FORMAT_SELECTION` - 포맷 선택
  - `GENERATING` - 보고서 생성 중
  - `FILE_READY` - 파일 준비 완료
  - `CONTENT_REVISION` - 내용 수정
  - `COMPLETED` - 완료

### mcp_client.py

- `MCPClient` - MCP 서버 통신 클라이언트
  - `connect()` - MCP 서버 연결
  - `call_tool(tool_name, arguments)` - MCP Tool 호출
  - `list_tools()` - 사용 가능한 Tool 목록 조회

## WebSocket 엔드포인트

### `/ws/chat/{session_id}`

사용자와의 실시간 대화를 처리하는 WebSocket 엔드포인트

**메시지 형식 (클라이언트 → 서버)**

```json
{
  "content": "사용자 메시지",
  "llm_provider": "claude"  // optional: claude, gpt, gemini
}
```

**메시지 형식 (서버 → 클라이언트)**

```json
// 일반 메시지
{
  "type": "message",
  "role": "assistant",
  "content": "AI 응답"
}

// 로딩 메시지
{
  "type": "loading",
  "content": "보고서 생성 중..."
}

// 보고서 준비 완료
{
  "type": "report_ready",
  "report_id": "uuid",
  "filename": "report.pdf",
  "format": "pdf"
}

// 완료
{
  "type": "done"
}

// 에러
{
  "type": "error",
  "content": "에러 메시지"
}
```

## 환경변수

```env
# API 서버 설정
HOST=0.0.0.0
PORT=8000

# MCP 서버 연결
MCP_TRANSPORT=stdio
MCP_PYTHON_PATH=../unified-mcp-reporter/.venv/bin/python3
MCP_SERVER_PATH=../unified-mcp-reporter/server.py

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

## 실행 방법

```bash
# 가상환경 생성 및 활성화
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 의존성 설치
pip install -e .

# 서버 실행
python main.py
```

서버는 http://localhost:8000 에서 실행됩니다.

## API 엔드포인트

- `GET /` - API 정보
- `GET /api/health` - 헬스 체크
- `POST /api/sessions` - 세션 생성
- `GET /api/sessions/{session_id}` - 세션 조회
- `DELETE /api/sessions/{session_id}` - 세션 삭제
- `GET /api/report/{report_id}/download` - 보고서 다운로드
- `WS /ws/chat/{session_id}` - WebSocket 채팅

## 아키텍처 특징

- **Orchestrator 중심 설계**: 모든 대화 처리는 `Orchestrator.process()`로 통합
- **상태 기반 흐름 제어**: `ConversationState`로 대화 단계 관리
- **인터프리터 패턴**: 각 상태별 응답 해석기로 확장 가능
- **MCP 프로토콜**: 표준 MCP 프로토콜로 보고서 생성 엔진과 통신
