"""
Intent Analyzer - COLLECTING 상태 전용 슬롯 추출기
"""
import json
import re
import sys
from typing import Optional, Dict, Any, List
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from core.tool_registry import list_tools, get_tool_name
from core.prompt_loader import PromptLoader


def _strip_trailing_commas(text: str) -> str:
    """
    JSON 문자열에서 trailing comma를 제거합니다.

    LLM이 배열/객체의 마지막 항목 뒤에 쉼표를 붙여 반환하는 경우
    json.loads() 파싱 실패를 방지합니다.

    예) [{"a": 1},]  → [{"a": 1}]
    예) {"a": 1,}    → {"a": 1}
    """
    text = re.sub(r',\s*]', ']', text)
    text = re.sub(r',\s*}', '}', text)
    return text


class IntentAnalyzer:
    """
    COLLECTING 상태 전용 슬롯 추출기.
    LLM 호출 → 슬롯 추출 + intent 반환.
    """
    
    def __init__(self, llm, mcp_client=None):
        """
        Args:
            llm: LangChain LLM 인스턴스
            mcp_client: MCP 클라이언트 (Tool 목록 조회용)
        """
        self.llm = llm
        self.mcp_client = mcp_client
        self._tools_cache = None
        self.prompt_loader = PromptLoader()
        
        # 템플릿 메타는 정적이므로 초기화 시 빌드
        self._template_meta = self._build_template_meta()
        # 데이터 소스 메타는 MCP 연결 후 동적 등록되므로 지연 빌드
        self._data_source_meta_cache = None

    @property
    def _data_source_meta(self) -> dict:
        """데이터 소스 메타 정보 (지연 빌드, Tool Registry 변경 시 자동 갱신)"""
        from core.tool_registry import get_data_source_tools

        current_tools = get_data_source_tools()
        current_names = frozenset(t["name"] for t in current_tools)

        # 캐시가 없거나 Tool 목록이 변경되었으면 재빌드
        if (
            self._data_source_meta_cache is None
            or self._data_source_meta_cache.get("_tool_names") != current_names
        ):
            meta = self._build_data_source_meta()
            meta["_tool_names"] = current_names
            self._data_source_meta_cache = meta

        return self._data_source_meta_cache
    
    @staticmethod
    def _build_data_source_meta() -> dict:
        """
        Tool Registry에서 데이터 소스 관련 메타 정보를 자동 생성합니다.
        플러그인 추가 시 자동 반영됩니다 (MCP 연결 시 동적 등록).

        Returns:
            {
                "values": "get_products | get_users | ...",
                "description": "- get_products: ...\n  params: ..."
            }
        """
        from core.tool_registry import get_data_source_tools

        data_tools = get_data_source_tools()

        if not data_tools:
            return {"values": "", "description": ""}

        values = " | ".join(t["name"] for t in data_tools)
        description_lines = []
        for tool in data_tools:
            desc = tool["description"].split("\n")[0].strip() if tool["description"] else tool["name"]
            description_lines.append(f"- {tool['name']}: {desc}")
            
            # input_schema에서 파라미터 정보 추출
            schema = tool.get("input_schema", {})
            properties = schema.get("properties", {})
            required = schema.get("required", [])
            
            if properties:
                param_parts = []
                for param_name, param_def in properties.items():
                    param_type = param_def.get("type", "string")
                    param_desc = param_def.get("description", "")
                    is_required = param_name in required
                    req_marker = "필수" if is_required else "선택"
                    param_parts.append(f"    - {param_name} ({param_type}, {req_marker}): {param_desc}")
                description_lines.append("  params:")
                description_lines.extend(param_parts)

        return {
            "values": values,
            "description": "\n".join(description_lines),
        }
    
    @staticmethod
    def _build_template_meta() -> dict:
        """
        템플릿 메타 정보를 생성합니다.
        TEMPLATE_REGISTRY (단일 소스)에서 파생합니다.
        
        UI에서 template ID를 직접 전송하므로 번호 매핑은 불필요.
        이름(별칭) 매핑만 유지하여 사용자가 텍스트로 입력하는 경우를 지원.
        
        Returns:
            {
                "values": "default | executive | ...",
                "name_mapping": "  - \"경영진\", \"executive\" → executive\n  ...",
            }
        """
        from core.template_selector import TEMPLATE_REGISTRY
        
        values = " | ".join(t["id"] for t in TEMPLATE_REGISTRY)
        name_lines = []
        for t in TEMPLATE_REGISTRY:
            names_str = ", ".join(f'"{n}"' for n in t["aliases"])
            name_lines.append(f"  - {names_str} → {t['id']}")
        
        return {
            "values": values,
            "name_mapping": "\n".join(name_lines),
        }
    
    # LangChain 런타임 변수 목록 (analyze() 호출 시 주입되는 변수)
    LANGCHAIN_RUNTIME_VARS = [
        "state", "context", "current_visualizations",
        "awaiting_template_selection", "available_templates",
        "available_tools", "tool_keys",
    ]
    
    # 예시 카테고리 정의: (파일명, 키워드 리스트)
    # 키워드가 메시지에 포함되면 해당 예시 파일을 로드
    # 키워드가 빈 리스트면 항상 로드
    EXAMPLE_CATEGORIES = [
        # 항상 포함
        ("examples/greeting.txt", []),
        ("examples/data_source.txt", []),
        ("examples/data_source_multistep.txt", []),
        # 조건부 포함 - 시각화 관련
        ("examples/visualization.txt", [
            "차트", "그래프", "표", "테이블", "이미지", "그림", "사진",
            "빼", "없애", "제거", "추가", "넣어", "포함", "삭제",
            "텍스트만", "시각",
        ]),
        ("examples/visualization_advanced.txt", [
            "차트", "그래프", "표", "테이블", "이미지", "그림", "사진",
            "빼", "없애", "제거", "추가", "넣어", "포함", "삭제",
            "텍스트만", "시각", "남기고", "제외", "유지",
        ]),
        # 조건부 포함 - 섹션 배치 관련
        ("examples/custom_config.txt", [
            "섹션", "앞에", "뒤에", "추가", "배치", "넣어", "번째",
            "인사이트", "핵심요약", "결론", "리스크", "요약",
            "교체", "대체", "만 넣", "만 포함",
        ]),
        # 조건부 포함 - 분량 관련
        ("examples/length.txt", [
            "짧게", "자세하게", "자세히", "요약", "상세",
            "문단", "글자", "자 내외", "자 이상", "자 이하",
            "분량", "길이", "길게",
        ]),
    ]

    def _select_examples(self, message: str, context: dict) -> str:
        """
        메시지와 context를 기반으로 관련 예시만 선택적으로 로드합니다.
        
        Args:
            message: 사용자 메시지
            context: 세션 컨텍스트
        
        Returns:
            결합된 예시 문자열
        """
        parts = []
        
        # 템플릿 선택 대기 중이면 template 예시 추가
        awaiting_template = context.get("awaiting_template_selection", False)
        if awaiting_template:
            try:
                template_examples = self.prompt_loader.load("examples/template.txt")
                parts.append(template_examples)
                print(f"[IntentAnalyzer] 예시 로드: template (템플릿 선택 대기)", file=sys.stderr)
            except FileNotFoundError:
                pass
        
        # 카테고리별 키워드 매칭
        for filename, keywords in self.EXAMPLE_CATEGORIES:
            # 키워드가 비어있으면 항상 포함
            if not keywords:
                try:
                    content = self.prompt_loader.load(
                        filename,
                        available_data_sources_description=self._data_source_meta["description"],
                    )
                    parts.append(content)
                except FileNotFoundError:
                    print(f"[IntentAnalyzer] 예시 파일 없음: {filename}", file=sys.stderr)
                continue
            
            # 키워드 매칭
            if any(kw in message for kw in keywords):
                try:
                    content = self.prompt_loader.load(
                        filename,
                        available_data_sources_description=self._data_source_meta["description"],
                    )
                    parts.append(content)
                    print(f"[IntentAnalyzer] 예시 로드: {filename} (키워드 매칭)", file=sys.stderr)
                except FileNotFoundError:
                    print(f"[IntentAnalyzer] 예시 파일 없음: {filename}", file=sys.stderr)
        
        result = "\n\n".join(parts)
        print(f"[IntentAnalyzer] 선택적 예시 로드 완료: {len(parts)}개 카테고리", file=sys.stderr)
        return result

    def _build_system_prompt(self, message: str = "", context: dict = None) -> str:
        """
        외부 프롬프트 파일을 로드하고 동적 값을 주입하여
        시스템 프롬프트를 조립합니다.

        빌드타임 슬롯 (PromptLoader 치환):
        - slot_definitions, examples, template_name_mapping 등

        런타임 슬롯 (LangChain 치환):
        - state, context, current_visualizations 등
        
        Args:
            message: 사용자 메시지 (예시 선택적 로드용)
            context: 세션 컨텍스트 (예시 선택적 로드용)
        """
        if context is None:
            context = {}
        
        # 슬롯 정의 파일들을 로드하여 결합
        slot_definitions = self.prompt_loader.load_directory(
            "slot_definitions",
            data_source_values=self._data_source_meta["values"],
            data_source_description=self._data_source_meta["description"],
            template_values=self._template_meta["values"],
        )

        # 예시 선택적 로드
        examples = self._select_examples(message, context)

        # 기본 프롬프트 조립 + LangChain 이스케이프
        system_prompt = self.prompt_loader.load_for_langchain(
            "intent_base.txt",
            langchain_vars=self.LANGCHAIN_RUNTIME_VARS,
            slot_definitions=slot_definitions,
            examples=examples,
            template_name_mapping=self._template_meta["name_mapping"],
            available_data_source_tools=self._data_source_meta["values"],
            template_values_or_null=self._template_meta["values"] + "|null",
        )

        return system_prompt
    
    async def analyze(
        self,
        message: str,
        state: str,
        context: dict,
        history: list
    ) -> dict:
        """
        사용자 의도 분석 및 슬롯 추출
        
        Args:
            message: 사용자 메시지
            state: 현재 상태 (문자열)
            context: 세션 컨텍스트
            history: 대화 히스토리 (LangChain Message 객체 리스트)
        
        Returns:
            {
                "slots": {
                    "data_source": str | None,
                    "template": str | None,
                    "custom_config": dict | None,
                    "format": str | None,
                    "filename": str | None,
                    "topic": str | None,
                    "special_instructions": str | None,
                    "visualization_changes": dict | None
                },
                "intent": str,
                "needs_clarification": bool,
                "clarification_question": str
            }
        """
        print(f"💭 슬롯 추출 시작")
        print(f"[DEBUG] analyze() 호출 - message: {message[:100]}...", file=sys.stderr)
        print(f"[DEBUG] analyze() 호출 - current_visualizations 존재: {'current_visualizations' in context}", file=sys.stderr)
        
        # 사용 가능한 Tool 목록 가져오기
        available_tools = await self._get_available_tools()
        
        # Tool Registry의 키 목록
        tool_keys = ", ".join(list_tools())
        
        # context에서 템플릿 선택 정보 추출
        awaiting_template_selection = context.get("awaiting_template_selection", False)
        available_templates = context.get("available_templates", [])
        current_visualizations = context.get("current_visualizations", [])
        
        print(f"[DEBUG] current_visualizations 개수: {len(current_visualizations)}", file=sys.stderr)
        
        # 시스템 프롬프트를 외부 파일에서 동적 조립 (메시지 기반 예시 선택적 로드)
        system_prompt_template = self._build_system_prompt(message, context)
        
        # ChatPromptTemplate 생성 (매 호출마다 동적 값 주입)
        intent_prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt_template),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{input}")
        ])
        
        # 프롬프트 체인 생성
        chain = intent_prompt | self.llm
        
        # LLM 호출
        print(f"🤖 LLM 호출 중...")
        response = await chain.ainvoke({
            "state": state,
            "context": json.dumps(context, ensure_ascii=False),
            "awaiting_template_selection": awaiting_template_selection,
            "available_templates": json.dumps(available_templates, ensure_ascii=False),
            "current_visualizations": json.dumps(current_visualizations, ensure_ascii=False),
            "available_tools": available_tools,
            "tool_keys": tool_keys,
            "history": history,
            "input": message
        })
        print(f"✅ LLM 응답 수신")
        print(f"[DEBUG] LLM 원본 응답: {response.content[:500]}...", file=sys.stderr)
        
        # 응답 파싱
        result = self._parse_response(response.content)
        
        print(f"[DEBUG] 파싱된 result: {json.dumps(result, ensure_ascii=False)}", file=sys.stderr)
        
        # 필수 필드 검증 및 기본값 설정
        if "slots" not in result:
            result["slots"] = {}
        if "intent" not in result:
            result["intent"] = "generate"
        
        result.setdefault("needs_clarification", False)
        result.setdefault("clarification_question", "")
        
        print(f"✅ 슬롯 추출 완료: {result['slots']}")
        print(f"[DEBUG] visualization_changes: {result['slots'].get('visualization_changes')}", file=sys.stderr)
        print(f"✅ Intent: {result['intent']}")
        
        return result
    
    async def _get_available_tools(self) -> str:
        """MCP 서버에서 사용 가능한 Tool 목록 가져오기 (캐시)"""
        if self._tools_cache:
            return self._tools_cache
        
        if not self.mcp_client or not self.mcp_client.is_connected():
            return "MCP 서버 연결 안 됨"
        
        try:
            tools = await self.mcp_client.session.list_tools()
            tool_descriptions = []
            for tool in tools.tools:
                tool_descriptions.append(f"- {tool.name}: {tool.description}")
            
            self._tools_cache = "\n".join(tool_descriptions)
            return self._tools_cache
        except Exception as e:
            return f"Tool 목록 조회 실패: {str(e)}"
    
    def _parse_response(self, content: str) -> dict:
        """
        LLM 응답 파싱 (4단계 파싱 로직 - 슬롯 추출 방식)
        
        Args:
            content: LLM 응답 텍스트
        
        Returns:
            파싱된 dict (slots 포함)
        
        Raises:
            ValueError: 파싱 실패
        """
        original_content = content
        result = None
        
        try:
            # 1단계: 코드블록 제거 후 바로 파싱 시도
            content = original_content
            
            # 코드블록 제거
            if "```json" in content:
                match = re.search(r'```json\s*(\{.*?\})\s*```', content, re.DOTALL)
                if match:
                    content = match.group(1)
            elif "```" in content:
                match = re.search(r'```\s*(\{.*?\})\s*```', content, re.DOTALL)
                if match:
                    content = match.group(1)
            
            # trailing comma 제거 후 파싱 시도
            content = _strip_trailing_commas(content)
            result = json.loads(content)
            print(f"✅ 1단계 파싱 성공 (코드블록 제거)", file=sys.stderr)
            
        except Exception as e1:
            print(f"⚠️  1단계 파싱 실패: {str(e1)}", file=sys.stderr)
            
            try:
                # 2단계: 문자열 정제 후 재시도
                content = original_content
                
                # 코드블록 제거
                if "```json" in content:
                    match = re.search(r'```json\s*(\{.*?\})\s*```', content, re.DOTALL)
                    if match:
                        content = match.group(1)
                elif "```" in content:
                    match = re.search(r'```\s*(\{.*?\})\s*```', content, re.DOTALL)
                    if match:
                        content = match.group(1)
                
                # 문자열 정제
                content = content.replace('\n', '\\n').replace('\r', '\\r')
                content = content.replace('\t', '\\t')
                content = re.sub(r'[\x00-\x1f\x7f]', '', content)
                
                # trailing comma 제거 후 파싱 시도
                content = _strip_trailing_commas(content)
                result = json.loads(content)
                print(f"✅ 2단계 파싱 성공 (문자열 정제)", file=sys.stderr)
                
            except Exception as e2:
                print(f"⚠️  2단계 파싱 실패: {str(e2)}", file=sys.stderr)
                
                try:
                    # 3단계: 정규식으로 전체 JSON 블록 추출 시도
                    json_match = re.search(r'\{.*\}', original_content, re.DOTALL)
                    if json_match:
                        content = _strip_trailing_commas(json_match.group(0))
                        result = json.loads(content)
                        print(f"✅ 3단계 파싱 성공 (JSON 블록 추출)", file=sys.stderr)
                    else:
                        raise ValueError("JSON 블록을 찾을 수 없음")
                        
                except Exception as e3:
                    print(f"⚠️  3단계 파싱 실패: {str(e3)}", file=sys.stderr)
                    print(f"⚠️  응답 내용: {original_content[:200]}", file=sys.stderr)
                    
                    # 4단계: 기본값 반환
                    print(f"⚠️  4단계: 기본값 반환", file=sys.stderr)
                    result = {
                        "slots": {},
                        "intent": "generate",
                        "needs_clarification": False,
                        "clarification_question": ""
                    }
        
        return result