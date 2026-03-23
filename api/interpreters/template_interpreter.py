"""
Template Interpreter - TEMPLATE_SELECTION 상태 해석기
"""
from typing import List, Dict
from langchain_core.prompts import ChatPromptTemplate
from .base import BaseInterpreter


class TemplateInterpreter(BaseInterpreter):
    """TEMPLATE_SELECTION 상태에서 사용자 입력 해석"""
    
    async def interpret(self, user_input: str, context: dict) -> dict:
        """
        사용자가 선택한 템플릿 해석
        
        Args:
            user_input: 사용자 입력
            context: {"available_templates": [{"id": "...", "name": "..."}]}
        
        Returns:
            {
                "actions": [{"type": "select_template", "template_id": "default"}],
                "reason": "..."
            }
        """
        available_templates = context.get("available_templates", [])
        
        # 템플릿 목록 문자열 생성
        template_list = "\n".join([
            f"{i+1}. {t['id']} ({t['name']})"
            for i, t in enumerate(available_templates)
        ])
        
        # 프롬프트
        prompt = ChatPromptTemplate.from_messages([
            ("system", """사용자가 템플릿을 선택하는 중입니다.
아래 보기 중 사용자의 입력이 어떤 템플릿을 의미하는지 판단하여 template_id를 반환하세요.
반드시 JSON으로만 응답: {{"actions": [{{"type": "select_template", "template_id": "id값"}}], "reason": "판단 이유"}}

actions 배열 형식:
- 템플릿 선택 성공: {{"actions": [{{"type": "select_template", "template_id": "default"}}], "reason": "..."}}
- 판단 불가: {{"actions": [], "reason": "판단 불가"}}
"""),
            ("human", """선택 가능한 템플릿:
{template_list}

사용자 입력: {user_input}

위 중 어떤 템플릿을 선택한 것인지 판단하세요.
판단 불가 시: {{"actions": [], "reason": "판단 불가"}}""")
        ])
        
        chain = prompt | self.llm
        
        response = await chain.ainvoke({
            "template_list": template_list,
            "user_input": user_input
        })
        
        result = self._extract_json(response.content)
        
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
            if action_type == "select_template":
                template_id = action.get("template_id")
                if template_id:
                    validated_actions.append({
                        "type": "select_template",
                        "template_id": template_id
                    })
        
        return {
            "actions": validated_actions,
            "reason": result.get("reason", "")
        }
