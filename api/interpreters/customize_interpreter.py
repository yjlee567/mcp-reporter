"""
Customize Interpreter - TEMPLATE_CUSTOMIZE 상태 해석기
"""
import sys
from langchain_core.prompts import ChatPromptTemplate
from .base import BaseInterpreter


class CustomizeInterpreter(BaseInterpreter):
    """TEMPLATE_CUSTOMIZE 상태에서 사용자 입력 해석"""
    
    async def interpret(self, user_input: str, context: dict) -> dict:
        """
        사용자의 템플릿 커스터마이징 요청 해석
        
        Args:
            user_input: 사용자 입력
            context: {"base_template": "default|executive|..."}
        
        Returns:
            {
                "actions": [{
                    "type": "customize|use_base|use_recommended",
                    "custom_config": {...}
                }],
                "reason": "..."
            }
        """
        base_template = context.get("base_template", "default")
        
        print("[DEBUG] 커스터마이징 프롬프트 호출", file=sys.stderr)
        
        # 프롬프트
        prompt = ChatPromptTemplate.from_messages([
            ("system", """사용자가 보고서 섹션 구성을 요청합니다.
요청을 분석해서 아래 JSON으로 반환:

{{"actions": [{{"type": "customize|use_base|use_recommended", "custom_config": {{"sections": ["섹션1", "섹션2", ...], "mode": "append|replace", "position": "start|end|auto", "style": "summary|standard|detailed|chart_heavy|table_only", "base_template": "default|executive|technical|trend|null", "special_instructions": "추가 지시사항"}}}}], "reason": "판단 이유"}}

action type 분류:
- customize: 사용자가 구체적인 구성을 요청 (섹션, 스타일 등)
- use_base: "그냥 기본으로 해줘", "기본 템플릿으로" 등
- use_recommended: "추천대로 해줘", "알아서 해줘" 등

sections 추출 규칙:
- 사용자가 언급한 섹션명을 그대로 배열로 추출
- 예: "개요, 매출 분석, 트렌드, 결론" → ["개요", "매출 분석", "트렌드", "결론"]
- 예: "기본 템플릿에 리스크 분석 추가" → base_template="default", sections=["리스크 분석"]

mode 판단 규칙:
- "추가해줘", "넣어줘", "포함해줘", "더해줘" → mode: "append" (base_template 섹션 + sections 합치기)
- "이것만", "이걸로", "바꿔줘", "대신", "교체" → mode: "replace" (sections만 사용)
- 명확하지 않으면 → mode: "append" (기본값)

position 판단 규칙 (mode가 append일 때만 의미있음):
- "처음에", "맨 앞에", "시작에", "먼저" → position: "start" (base_template 섹션 앞에 추가)
- "마지막에", "맨 뒤에", "끝에", "나중에" → position: "end" (base_template 섹션 뒤에 추가)
- "중간에", "적절한 위치에", "알아서", "자연스럽게" → position: "auto" (LLM이 문맥상 적절한 위치 판단)
- 위치 언급 없으면 → position: "end" (기본값)

style 추출 규칙:
- detailed: 상세한 분석, 자세히
- summary: 요약, 간단히, 핵심만
- chart_heavy: 차트 중심, 시각화 중심
- table_only: 표 위주, 차트 빼고

base_template 추출 규칙:
- 사용자가 "기본 템플릿", "경영진용", "기술 분석형" 등을 언급하면 해당 템플릿 ID
- 언급 없으면 null

special_instructions:
- 위 필드로 표현되지 않는 추가 요청사항
- 예: "경영진용으로 핵심 요약 중심으로" → "경영진 대상, 핵심 요약 중심"

actions 배열 형식:
- customize: {{"actions": [{{"type": "customize", "custom_config": {{...}}}}], "reason": "..."}}
- use_base: {{"actions": [{{"type": "use_base"}}], "reason": "..."}}
- use_recommended: {{"actions": [{{"type": "use_recommended"}}], "reason": "..."}}
"""),
            ("human", """기반 템플릿: {base_template}

사용자 요청: {user_input}

위 요청을 분석하여 JSON으로 반환하세요.""")
        ])
        
        chain = prompt | self.llm
        
        response = await chain.ainvoke({
            "base_template": base_template,
            "user_input": user_input
        })
        
        result = self._extract_json(response.content)
        
        print(f"[DEBUG] 해석 결과 raw: {response.content}", file=sys.stderr)
        
        # actions 배열 검증
        actions = result.get("actions", [])
        if not isinstance(actions, list):
            actions = []
        
        # 각 action 검증 및 정규화
        validated_actions = []
        for action in actions:
            if not isinstance(action, dict):
                continue
            
            action_type = action.get("type")
            valid_types = ["customize", "use_base", "use_recommended"]
            
            if action_type in valid_types:
                validated_action = {"type": action_type}
                
                # customize인 경우 custom_config 처리
                if action_type == "customize":
                    config = action.get("custom_config", {})
                    
                    # None 값을 기본값으로 교체
                    if config.get("sections") is None:
                        config["sections"] = []
                    else:
                        config.setdefault("sections", [])
                    
                    if config.get("mode") is None:
                        config["mode"] = "append"
                    else:
                        config.setdefault("mode", "append")
                    
                    if config.get("position") is None:
                        config["position"] = "end"
                    else:
                        config.setdefault("position", "end")
                    
                    if config.get("style") is None:
                        config["style"] = "detailed"
                    else:
                        config.setdefault("style", "detailed")
                    
                    if config.get("base_template") is None:
                        config["base_template"] = base_template
                    else:
                        config.setdefault("base_template", base_template)
                    
                    if config.get("special_instructions") is None:
                        config["special_instructions"] = ""
                    else:
                        config.setdefault("special_instructions", "")
                    
                    # sections가 비어있으면 사용자 원본 입력을 special_instructions에 추가
                    if not config["sections"] and not config["special_instructions"]:
                        config["special_instructions"] = user_input
                    
                    validated_action["custom_config"] = config
                
                validated_actions.append(validated_action)
        
        return {
            "actions": validated_actions,
            "reason": result.get("reason", "")
        }
