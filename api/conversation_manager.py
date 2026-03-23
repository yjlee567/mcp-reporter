"""
대화 관리자 - 하위 호환용 래퍼

main.py가 이 클래스를 그대로 사용 가능.
내부는 Orchestrator로 동작.
"""
from core.orchestrator import Orchestrator
from core.state import ConversationState


class ConversationManager(Orchestrator):
    """
    하위 호환용 래퍼.
    
    main.py가 이 클래스를 그대로 사용 가능.
    내부는 Orchestrator로 동작.
    
    역할:
    - 세션별 대화 맥락 유지 (LangChain Memory)
    - LLM 기반 의도 파악
    - 멀티턴 대화 상태 관리
    - MCP Tool 호출 결정
    """
    pass
