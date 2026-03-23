"""
Orchestrator - 전체 대화 흐름 조율
"""
import sys

from .state import ConversationState
from .session import SessionManager
from .prompt_loader import PromptLoader
from .edit_analyzer import EditAnalyzer
from .handlers.generating_handler import GeneratingHandler
from .handlers.collecting_handler import CollectingHandler
from .handlers.edit_handler import EditHandler
from .handlers.completed_handler import CompletedHandler
from analyzers.intent_analyzer import IntentAnalyzer


class Orchestrator:
    """
    전체 대화 흐름 조율.
    
    핵심 원칙:
    - LLM은 intent + tool + parameters만 반환
    - State 전이는 TRANSITION_TABLE만 사용
    - LLM의 next_state는 존재하지 않음
    """
    
    def __init__(self, mcp_client=None):
        """
        Args:
            mcp_client: MCP 클라이언트 (Tool 호출용)
        """
        self.session_manager = SessionManager()
        self.mcp_client = mcp_client
        self._intent_analyzers = {}  # 세션별 IntentAnalyzer 캐시
        self.prompt_loader = PromptLoader()
        self.edit_analyzer = EditAnalyzer(self.session_manager, self.prompt_loader)
        self.generating_handler = GeneratingHandler(self.session_manager, self.mcp_client)
        self.collecting_handler = CollectingHandler(
            self.session_manager, self.mcp_client,
            intent_analyzer_getter=self.get_intent_analyzer,
        )
        self.edit_handler = EditHandler(
            self.session_manager, self.mcp_client,
            self.edit_analyzer,
        )
        self.completed_handler = CompletedHandler(
            self.session_manager, self.mcp_client,
            self.edit_handler,
            intent_analyzer_getter=self.get_intent_analyzer,
        )
    
    def get_intent_analyzer(self, session_id: str) -> 'IntentAnalyzer':
        """
        세션별 IntentAnalyzer 가져오기 (캐시)
        
        세션마다 IntentAnalyzer 인스턴스를 캐시하여 재사용합니다.
        이를 통해 MCP 서버 호출을 세션당 1회로 줄입니다.
        
        Args:
            session_id: 세션 ID
        
        Returns:
            IntentAnalyzer 인스턴스 (캐시된 것 또는 새로 생성)
        """
        if session_id not in self._intent_analyzers:
            session = self.session_manager.get(session_id)
            llm = session["llm"]
            self._intent_analyzers[session_id] = IntentAnalyzer(llm, self.mcp_client)
            print(f"[Orchestrator] 세션 {session_id[:8]}... IntentAnalyzer 생성 및 캐시", file=sys.stderr)
        else:
            print(f"[Orchestrator] 세션 {session_id[:8]}... IntentAnalyzer 캐시 재사용", file=sys.stderr)
        
        return self._intent_analyzers[session_id]
    
    def clear_intent_analyzer_cache(self, session_id: str = None):
        """
        IntentAnalyzer 캐시 정리
        
        Args:
            session_id: 특정 세션의 캐시만 정리 (None이면 전체 정리)
        """
        if session_id is None:
            self._intent_analyzers.clear()
            print(f"[Orchestrator] 전체 IntentAnalyzer 캐시 정리", file=sys.stderr)
        elif session_id in self._intent_analyzers:
            del self._intent_analyzers[session_id]
            print(f"[Orchestrator] 세션 {session_id[:8]}... IntentAnalyzer 캐시 정리", file=sys.stderr)
    
    async def process(
        self,
        session_id: str,
        message: str,
        report_store: dict = None
    ) -> dict:
        """
        슬롯 기반 메시지 처리 메인 로직.
        
        흐름:
        1. 현재 State 확인
        2. COLLECTING: 슬롯 채우기
        3. GENERATING: 보고서 자동 생성
        4. COMPLETED: 다운로드/수정/새 보고서
        
        Args:
            session_id: 세션 ID
            message: 사용자 메시지
            report_store: 보고서 저장소
        
        Returns:
            {
                "messages": [WebSocket 메시지 목록],
                "final_intent": "최종 intent",
                "next_state": "다음 상태"
            }
        """
        # 1. 세션 조회
        try:
            session = self.session_manager.get(session_id)
        except KeyError as e:
            raise ValueError(str(e))
        
        current_state = session["state"]
        request = self.session_manager.get_request(session_id)
        
        print(f"[Orchestrator] 현재 상태: {current_state.value}", file=sys.stderr)
        print(f"[Orchestrator] 사용자 입력: {message[:50]}...", file=sys.stderr)
        
        # 2. State별 처리
        if current_state == ConversationState.COLLECTING:
            result = await self.collecting_handler.handle(session_id, message, request, report_store)
        
        elif current_state == ConversationState.GENERATING:
            result = await self.generating_handler.handle(session_id, request, report_store)
        
        elif current_state == ConversationState.COMPLETED:
            result = await self.completed_handler.handle(session_id, message, report_store)
        
        else:
            # 예상치 못한 상태
            print(f"[Orchestrator] 예상치 못한 상태: {current_state.value}", file=sys.stderr)
            return {
                "messages": [{
                    "type": "error",
                    "content": f"예상치 못한 상태입니다: {current_state.value}"
                }],
                "final_intent": "error",
                "next_state": current_state.value
            }

        # 3. 연쇄 처리: 핸들러가 다음 상태로 전환을 요청한 경우
        #    orchestrator가 중재자로서 다음 핸들러를 호출
        if result.get("continue_processing"):
            next_state = result.get("next_state")
            accumulated_messages = result.get("messages", [])
            result.pop("continue_processing", None)

            request = self.session_manager.get_request(session_id)

            if next_state == ConversationState.GENERATING.value:
                print(f"[Orchestrator] 연쇄 처리: → GENERATING", file=sys.stderr)
                next_result = await self.generating_handler.handle(session_id, request, report_store)
                next_result["messages"] = accumulated_messages + next_result.get("messages", [])
                return next_result

            elif next_state == ConversationState.COLLECTING.value:
                print(f"[Orchestrator] 연쇄 처리: → COLLECTING", file=sys.stderr)
                next_result = await self.collecting_handler.handle(
                    session_id, message, request, report_store
                )
                next_result["messages"] = accumulated_messages + next_result.get("messages", [])

                # COLLECTING 결과가 다시 연쇄 처리를 요청하는 경우 (예: COLLECTING → GENERATING)
                if next_result.get("continue_processing"):
                    chained_next_state = next_result.get("next_state")
                    chained_messages = next_result.get("messages", [])
                    next_result.pop("continue_processing", None)

                    request = self.session_manager.get_request(session_id)

                    if chained_next_state == ConversationState.GENERATING.value:
                        print(f"[Orchestrator] 연쇄 처리: → COLLECTING → GENERATING", file=sys.stderr)
                        gen_result = await self.generating_handler.handle(session_id, request, report_store)
                        gen_result["messages"] = chained_messages + gen_result.get("messages", [])
                        return gen_result

                return next_result

        return result


