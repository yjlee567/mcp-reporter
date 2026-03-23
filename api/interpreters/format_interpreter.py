"""
Format Interpreter - FORMAT_SELECTION 상태 해석기
"""
from langchain_core.prompts import ChatPromptTemplate
from .base import BaseInterpreter


class FormatInterpreter(BaseInterpreter):
    """FORMAT_SELECTION 상태에서 사용자 입력 해석"""
    
    async def interpret(self, user_input: str, context: dict) -> dict:
        """
        사용자가 선택한 파일 형식 해석
        
        Args:
            user_input: 사용자 입력
            context: {} (필요 없음)
        
        Returns:
            {
                "actions": [{"type": "select_format", "format": "md"}],
                "reason": "..."
            }
        """
        # 프롬프트
        prompt = ChatPromptTemplate.from_messages([
            ("system", """사용자가 파일 형식을 선택하는 중입니다.
사용자 입력이 어떤 형식을 의미하는지 판단하여
반드시 JSON으로만 응답: {{"actions": [{{"type": "select_format", "format": "형식"}}], "reason": "판단 이유"}}

형식 추출 규칙:
- "1", "md", "마크다운", "markdown" → "md"
- "2", "docx", "워드", "word" → "docx"
- "3", "xlsx", "엑셀", "excel" → "xlsx"
- "4", "pdf", "피디에프" → "pdf"
- 판단 불가 → "unknown"

actions 배열 형식:
- 형식 선택 성공: {{"actions": [{{"type": "select_format", "format": "md"}}], "reason": "..."}}
- 판단 불가: {{"actions": [], "reason": "판단 불가"}}
"""),
            ("human", """선택 가능한 형식: md, docx, xlsx, pdf

사용자 입력: {user_input}

판단 불가 시: {{"actions": [], "reason": "판단 불가"}}""")
        ])
        
        chain = prompt | self.llm
        
        response = await chain.ainvoke({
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
            if action_type == "select_format":
                format_value = action.get("format", "unknown")
                # 형식 검증
                valid_formats = ["md", "docx", "xlsx", "pdf"]
                if format_value in valid_formats:
                    validated_actions.append({
                        "type": "select_format",
                        "format": format_value
                    })
        
        return {
            "actions": validated_actions,
            "reason": result.get("reason", "")
        }
