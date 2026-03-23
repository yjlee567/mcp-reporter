"""
Base Interpreter - 각 State별 사용자 입력 해석기 추상 클래스
"""
from abc import ABC, abstractmethod
import re
import json


class BaseInterpreter(ABC):
    """
    각 State별 사용자 입력 해석기 추상 클래스.
    새 State 추가 시 이 클래스를 상속해서 구현.
    """
    
    def __init__(self, llm):
        """
        Args:
            llm: LangChain LLM 인스턴스
        """
        self.llm = llm
    
    @abstractmethod
    async def interpret(self, user_input: str, context: dict) -> dict:
        """
        사용자 입력을 해석해서 intent와 파라미터 반환.
        
        중요: next_state는 반환하지 않음.
        State 전이는 TRANSITION_TABLE이 결정.
        
        Args:
            user_input: 사용자 입력
            context: 세션 컨텍스트 (필요한 정보 포함)
        
        Returns:
            {
                "intent": "문자열",
                "parameters": {},
                "reason": "판단 이유"
            }
        """
        pass
    
    def _extract_json(self, content: str) -> dict:
        """
        LLM 응답에서 JSON 추출 (공통 유틸)
        
        Args:
            content: LLM 응답 텍스트
        
        Returns:
            파싱된 JSON dict (actions 배열 검증 포함)
        
        Raises:
            ValueError: JSON 파싱 실패
        """
        # 1단계: 코드블록 제거
        if "```json" in content:
            match = re.search(r'```json\s*(\{.*?\})\s*```', content, re.DOTALL)
            if match:
                content = match.group(1)
        elif "```" in content:
            match = re.search(r'```\s*(\{.*?\})\s*```', content, re.DOTALL)
            if match:
                content = match.group(1)
        
        try:
            # 2단계: JSON 파싱 시도
            result = json.loads(content)
        except json.JSONDecodeError:
            # 3단계: 정규식으로 JSON 블록 추출 시도
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(0))
            else:
                raise ValueError(f"JSON 파싱 실패: {content[:200]}")
        
        # 4단계: actions 배열 기본 검증
        if "actions" in result:
            actions = result.get("actions", [])
            if not isinstance(actions, list):
                result["actions"] = []
            else:
                # type 필드 없는 action 제거
                validated_actions = []
                for action in actions:
                    if isinstance(action, dict) and "type" in action:
                        validated_actions.append(action)
                result["actions"] = validated_actions
        
        return result
