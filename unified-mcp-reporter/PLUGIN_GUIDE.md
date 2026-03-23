# 플러그인 개발 가이드

## 새 프로젝트 추가하기 (3단계)

### 1단계: 플러그인 파일 생성

`plugins/` 디렉토리에 새 파일 생성 (예: `your_project_plugin.py`)

### 2단계: 플러그인 클래스 작성

```python
"""
당신의 프로젝트 플러그인
"""
import httpx
from core.plugin_base import BasePlugin, ToolDefinition
from config import Config


class YourProjectPlugin(BasePlugin):
    """당신의 프로젝트 설명"""
    
    def __init__(self):
        super().__init__()
        self.api_url = Config.YOUR_API_URL  # config.py에 추가
        self.api_key = Config.YOUR_API_KEY
        self.client = None
    
    async def initialize(self):
        """플러그인 초기화 (선택사항)"""
        self.client = httpx.AsyncClient(
            base_url=self.api_url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=30.0
        )
        print(f"  🔗 API 연결: {self.api_url}")
    
    async def cleanup(self):
        """플러그인 정리 (선택사항)"""
        if self.client:
            await self.client.aclose()
    
    def get_tools(self) -> list[ToolDefinition]:
        """제공하는 Tool 목록 (필수)"""
        return [
            ToolDefinition(
                name="your_tool_name",
                description="AI가 이 설명을 보고 언제 사용할지 판단합니다. 명확하게 작성하세요!",
                input_schema={
                    "type": "object",
                    "properties": {
                        "param1": {
                            "type": "string",
                            "description": "파라미터 설명"
                        },
                        "param2": {
                            "type": "integer",
                            "default": 10,
                            "description": "선택적 파라미터"
                        }
                    },
                    "required": ["param1"]
                },
                handler=self.your_tool_handler
            )
        ]
    
    async def your_tool_handler(self, arguments: dict) -> str:
        """Tool 실행 함수 (필수)"""
        param1 = arguments["param1"]
        param2 = arguments.get("param2", 10)
        
        try:
            # API 호출
            response = await self.client.get(
                "/api/endpoint",
                params={"param1": param1, "param2": param2}
            )
            response.raise_for_status()
            data = response.json()
            
            # 결과 포맷팅
            result = f"결과:\n{data}"
            return result
        
        except Exception as e:
            return f"❌ 오류: {str(e)}"
```

### 3단계: 환경변수 추가

`config.py`에 API 설정 추가:

```python
# 당신의 프로젝트 API
YOUR_API_URL = os.getenv("YOUR_API_URL", "https://your-api.example.com")
YOUR_API_KEY = os.getenv("YOUR_API_KEY", "")
```

`.env` 파일에 값 설정:

```bash
YOUR_API_URL=https://your-api.example.com
YOUR_API_KEY=your-api-key
```

## 끝!

서버를 재시작하면 자동으로 플러그인이 로드되고 Tool이 등록됩니다.

```bash
python server.py
```

출력 예시:
```
🔍 플러그인 스캔 중: /path/to/plugins
  ✅ sales_plugin.SalesPlugin
  ✅ customer_plugin.CustomerPlugin
  ✅ marketing_plugin.MarketingPlugin
  ✅ reporter_plugin.ReporterPlugin
  ✅ your_project_plugin.YourProjectPlugin  ← 새로 추가됨!

📦 총 5개 플러그인 로드 완료

  🔗 매출 API 연결: https://sales-api.example.com
  🔗 고객 API 연결: https://crm-api.example.com
  🔗 마케팅 API 연결: https://marketing-api.example.com
  🔗 보고서 엔진 연결: http://localhost:8001
  🔗 API 연결: https://your-api.example.com  ← 새로 추가됨!

📋 등록된 플러그인:
  • SalesPlugin
    - get_sales_data
    - get_top_products
  • CustomerPlugin
    - get_customer_data
    - get_customer_satisfaction
  • MarketingPlugin
    - get_marketing_data
  • ReporterPlugin
    - generate_report_from_file
    - generate_report_from_data
    - generate_integrated_report
  • YourProjectPlugin  ← 새로 추가됨!
    - your_tool_name  ← 새로 추가됨!

✅ 총 9개 Tool 사용 가능
```

## 핵심 원칙

1. **파일 하나 = 프로젝트 하나**: 각 플러그인은 독립적인 파일
2. **자동 발견**: 서버가 자동으로 플러그인을 찾아 로드
3. **재사용성**: 다른 플러그인에 영향 없이 추가/제거 가능
4. **확장성**: 무한대로 프로젝트 추가 가능

## Tool 작성 팁

### 1. Description은 명확하게

AI가 이 설명을 보고 언제 사용할지 판단합니다.

❌ 나쁜 예:
```python
description="데이터를 가져옵니다"
```

✅ 좋은 예:
```python
description="매출 프로젝트 API에서 판매 데이터를 가져옵니다. 매출, 수익, 판매량, 제품별 판매 현황 관련 질문에 사용하세요."
```

### 2. Input Schema는 상세하게

각 파라미터에 명확한 설명을 추가하세요.

```python
input_schema={
    "type": "object",
    "properties": {
        "start_date": {
            "type": "string",
            "description": "시작 날짜 (YYYY-MM-DD 형식)"  # 형식 명시
        },
        "limit": {
            "type": "integer",
            "default": 10,  # 기본값 제공
            "description": "조회할 항목 수 (최대 100)"  # 제약 조건 명시
        }
    },
    "required": ["start_date"]  # 필수 파라미터 명시
}
```

### 3. 에러 처리는 친절하게

사용자가 이해할 수 있는 에러 메시지를 반환하세요.

```python
try:
    response = await self.client.get("/api/data")
    response.raise_for_status()
    return format_result(response.json())
except httpx.HTTPStatusError as e:
    return f"❌ API 호출 실패 ({e.response.status_code}): {e.response.text}"
except httpx.TimeoutException:
    return f"❌ API 응답 시간 초과. 잠시 후 다시 시도해주세요."
except Exception as e:
    return f"❌ 예상치 못한 오류: {str(e)}"
```

### 4. 결과는 읽기 쉽게

이모지와 포맷팅을 활용하세요.

```python
result = f"📊 매출 데이터 ({start_date} ~ {end_date})\n\n"
result += f"총 매출: {total:,}원\n"  # 천 단위 구분
result += f"전월 대비: {growth:+.1f}%\n"  # 부호 표시
```

## 고급 기능

### 여러 Tool 제공

하나의 플러그인이 여러 Tool을 제공할 수 있습니다.

```python
def get_tools(self) -> list[ToolDefinition]:
    return [
        ToolDefinition(name="tool1", ...),
        ToolDefinition(name="tool2", ...),
        ToolDefinition(name="tool3", ...),
    ]
```

### 플러그인 간 통신

레지스트리를 통해 다른 플러그인의 Tool을 호출할 수 있습니다.

```python
from core.registry import registry

async def my_handler(self, arguments: dict) -> str:
    # 다른 플러그인의 Tool 호출
    other_tool = registry.get_tool("other_tool_name")
    if other_tool:
        result = await other_tool.handler({"param": "value"})
    return result
```

### 캐싱

자주 사용되는 데이터는 캐싱하여 성능을 향상시킬 수 있습니다.

```python
class MyPlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self._cache = {}
    
    async def my_handler(self, arguments: dict) -> str:
        cache_key = str(arguments)
        if cache_key in self._cache:
            return self._cache[cache_key]
        
        result = await fetch_data()
        self._cache[cache_key] = result
        return result
```

## 문제 해결

### 플러그인이 로드되지 않음

1. 파일명이 `_plugin.py`로 끝나는지 확인
2. `BasePlugin`을 상속했는지 확인
3. `get_tools()` 메서드를 구현했는지 확인
4. 서버 로그에서 에러 메시지 확인

### Tool이 호출되지 않음

1. Tool의 `description`이 명확한지 확인
2. `input_schema`가 올바른지 확인
3. `handler` 함수가 `async`인지 확인
4. 에러가 발생하면 문자열로 반환하는지 확인

### API 연결 실패

1. `.env` 파일에 API URL과 키가 설정되었는지 확인
2. `initialize()` 메서드에서 연결 테스트 추가
3. 네트워크 연결 상태 확인
