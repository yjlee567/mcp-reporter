# Unified MCP Reporter

보고서 생성 엔진 - 플러그인 기반 MCP 서버

## 역할

- 데이터 수집 (플러그인 시스템)
- AI 기반 보고서 생성 (LLM 분석)
- 다양한 형식으로 변환 (PDF, DOCX, XLSX, Markdown)
- 이미지 생성 (DALL-E, Imagen)
- MCP 프로토콜 서버 제공

## 폴더 구조

```
unified-mcp-reporter/
├── server.py                    # MCP 서버 진입점
├── config.py                    # 환경변수 설정
├── core/                        # 핵심 프레임워크
│   ├── plugin_base.py           # 플러그인 기본 클래스
│   ├── loader.py                # 플러그인 로더
│   ├── registry.py              # 플러그인 레지스트리
│   ├── llm_base.py              # LLM Provider 기본 클래스
│   ├── llm_loader.py            # LLM Provider 로더
│   ├── llm_registry.py          # LLM Provider 레지스트리
│   ├── reporter.py              # 보고서 생성 핵심 로직
│   ├── image_manager.py         # 이미지 생성 및 관리
│   └── template_loader.py       # 템플릿 로드 및 관리
├── plugins/                     # 데이터 수집 플러그인
│   ├── fakestore_plugin.py      # Fake Store API 플러그인
│   ├── jsonplaceholder_plugin.py # JSONPlaceholder API 플러그인
│   ├── hackernews_plugin.py     # Hacker News API 플러그인
│   └── dummy_user_plugin.py     # 더미 사용자 데이터 플러그인
├── exporters/                   # 파일 변환 모듈
│   ├── base.py                  # Exporter 기본 클래스
│   ├── export_tool.py           # Export Tool (MCP Tool)
│   ├── chart_generator.py       # 차트 생성 (matplotlib)
│   ├── md_exporter.py           # Markdown 변환
│   ├── docx_exporter.py         # DOCX 변환
│   ├── xlsx_exporter.py         # XLSX 변환
│   └── pdf_exporter.py          # PDF 변환
├── llm/                         # LLM Provider 구현체
│   ├── anthropic_provider.py    # Anthropic Claude
│   ├── openai_provider.py       # OpenAI GPT
│   └── gemini_provider.py       # Google Gemini
├── image_providers/             # 이미지 생성 Provider
│   ├── base.py                  # 기본 클래스
│   ├── dalle_provider.py        # DALL-E
│   └── imagen_provider.py       # Google Imagen
├── templates/                   # 보고서 템플릿
│   ├── default.json             # 기본 템플릿
│   ├── executive.json           # 경영진 보고서
│   ├── technical.json           # 기술 보고서
│   └── trend.json               # 트렌드 분석
└── models/                      # 데이터 모델
    └── schema.py                # 공통 스키마
```

## 등록된 MCP Tool

### 내장 Tool

1. **list_templates** - 사용 가능한 보고서 템플릿 목록 조회
2. **generate_report** - 데이터를 분석하여 보고서 생성
3. **export_report** - 보고서를 지정된 형식으로 변환

### 플러그인 Tool

플러그인에 따라 자동으로 등록됩니다:

- **get_products** - Fake Store API에서 상품 데이터 수집
- **get_users** - JSONPlaceholder API에서 사용자 데이터 수집
- **get_posts** - JSONPlaceholder API에서 게시글 데이터 수집
- **get_todos** - JSONPlaceholder API에서 할일 데이터 수집
- **get_top_stories** - Hacker News 인기 스토리 수집
- **get_dummy_users** - 더미 사용자 데이터 생성

## 주요 클래스/함수

### core/reporter.py

- `Reporter` - 보고서 생성 핵심 클래스
  - `generate_report_handler(arguments)` - 보고서 생성 Tool 핸들러
  - `list_templates_handler(arguments)` - 템플릿 목록 조회 핸들러
  - `_load_template_with_config()` - 템플릿 로드 및 커스터마이징
  - `_build_prompts()` - LLM 프롬프트 생성
  - `_parse_llm_response()` - LLM 응답 파싱
  - `_enforce_prohibition_rules()` - 금지 규칙 적용

### core/image_manager.py

- `ImageManager` - 이미지 생성 및 관리
  - `generate_single_image()` - 단일 이미지 생성 (retry, timeout)
  - `generate_images_for_report()` - 보고서 이미지 병렬 생성
  - `enforce_image_limits()` - 이미지 개수 제한
  - `process_artifacts()` - artifacts 처리 및 섹션 삽입
  - `cleanup_failed_elements()` - 실패한 이미지 요소 정리

### core/template_loader.py

- `TemplateLoader` - 템플릿 로드 및 관리
  - `load_template(template_id)` - 템플릿 JSON 파일 로드
  - `list_available_templates()` - 사용 가능한 템플릿 목록 조회

### exporters/export_tool.py

- `export_report(arguments)` - Export Tool 핸들러
  - 보고서를 지정된 형식(md, docx, xlsx, pdf)으로 변환
  - Base64 인코딩하여 반환

### core/plugin_base.py

- `BasePlugin` - 플러그인 기본 클래스
  - `get_tools()` - 플러그인이 제공하는 Tool 목록
  - `initialize()` - 플러그인 초기화
  - `cleanup()` - 플러그인 정리

## 플러그인 추가 방법

### 1. 플러그인 파일 생성

`plugins/` 폴더에 새 파일 생성 (예: `my_plugin.py`)

```python
from core.plugin_base import BasePlugin, ToolDefinition
import httpx

class MyPlugin(BasePlugin):
    def __init__(self):
        super().__init__(name="my_plugin")
    
    def get_tools(self):
        return [
            ToolDefinition(
                name="my_tool",
                description="내 Tool 설명",
                input_schema={
                    "type": "object",
                    "properties": {
                        "param": {
                            "type": "string",
                            "description": "파라미터 설명"
                        }
                    },
                    "required": ["param"]
                },
                handler=self.my_tool_handler
            )
        ]
    
    async def my_tool_handler(self, arguments: dict) -> str:
        param = arguments["param"]
        
        # 데이터 수집 로직
        async with httpx.AsyncClient() as client:
            response = await client.get(f"https://api.example.com/{param}")
            data = response.json()
        
        # JSON 문자열로 반환
        import json
        return json.dumps(data, ensure_ascii=False)
```

### 2. 자동 로드

서버 시작 시 `plugins/` 폴더의 모든 플러그인이 자동으로 로드됩니다.

### 3. Tool 사용

MCP 클라이언트에서 `my_tool` Tool을 호출할 수 있습니다.

## 환경변수

```env
# LLM Provider (보고서 생성용)
ANTHROPIC_API_KEY=your_key
ANTHROPIC_MODEL=claude-sonnet-4-6

OPENAI_API_KEY=your_key
OPENAI_MODEL=gpt-4o

GOOGLE_API_KEY=your_key
GEMINI_MODEL=gemini-2.5-flash

# 이미지 생성 Provider
IMAGE_PROVIDER=dalle  # dalle 또는 imagen

# MCP 서버 설정 (SSE 모드 사용 시)
MCP_TRANSPORT=stdio  # stdio 또는 sse
MCP_HOST=0.0.0.0
MCP_PORT=8080
```

## 실행 방법

### stdio 모드 (기본)

```bash
# 가상환경 생성 및 활성화
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 의존성 설치
pip install -e .

# 서버 실행
python server.py
```

### SSE 모드 (HTTP)

```bash
# 환경변수 설정
export MCP_TRANSPORT=sse
export MCP_HOST=0.0.0.0
export MCP_PORT=8080

# 서버 실행
python server.py
```

SSE 모드에서는 http://localhost:8080/sse 로 접속 가능합니다.

## 보고서 생성 흐름

1. **데이터 수집**: 플러그인 Tool 호출 (예: `get_products`)
2. **보고서 생성**: `generate_report` Tool 호출
   - 템플릿 로드
   - LLM으로 데이터 분석
   - 보고서 JSON 생성
   - 이미지 생성 (선택적)
3. **파일 변환**: `export_report` Tool 호출
   - 지정된 형식으로 변환 (PDF, DOCX, XLSX, Markdown)
   - Base64 인코딩하여 반환

## 템플릿 구조

템플릿은 `templates/` 폴더의 JSON 파일로 정의됩니다.

```json
{
  "id": "default",
  "name": "기본 보고서",
  "description": "일반적인 데이터 분석 보고서",
  "sections": [
    {
      "heading": "개요",
      "level": 1,
      "description": "데이터의 전반적인 개요",
      "required": true,
      "include_table": false
    },
    {
      "heading": "상세 분석",
      "level": 1,
      "description": "데이터의 상세한 분석",
      "required": true,
      "include_table": true
    }
  ]
}
```

## 아키텍처 특징

- **플러그인 시스템**: 확장 가능한 데이터 수집
- **멀티 LLM 지원**: Claude, GPT, Gemini 동시 지원
- **템플릿 기반**: 다양한 보고서 구조 제공
- **모듈화**: 이미지 생성, 템플릿 로드, 보고서 생성 분리
- **MCP 표준**: 표준 MCP 프로토콜 준수
