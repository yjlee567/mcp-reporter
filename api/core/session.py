"""
Session Manager - 세션 CRUD 및 LLM 인스턴스 관리
"""
import sys
from typing import Any, Dict, List
from datetime import datetime
from langchain_community.chat_message_histories import ChatMessageHistory
from .state import ConversationState, ReportRequestState, GeneratedReportState, VisualizationSettings
from llm.llm_factory import LLMFactory


class SessionManager:
    """세션 CRUD 및 LLM 인스턴스 관리"""
    
    def __init__(self):
        """세션 매니저 초기화"""
        self._sessions: Dict[str, Dict[str, Any]] = {}

    @property
    def sessions(self) -> Dict[str, Dict[str, Any]]:
        """현재 활성 세션 딕셔너리 (읽기 전용 접근)"""
        return self._sessions

    def create(self, session_id: str, llm_provider: str = "anthropic") -> dict:
        """
        세션 생성
        
        Args:
            session_id: 세션 ID
            llm_provider: LLM Provider (anthropic, openai, gemini)
        
        Returns:
            생성된 세션 dict
        """
        # LLM 초기화
        llm = LLMFactory.create(llm_provider)
        
        # Message History 생성
        message_history = ChatMessageHistory()
        
        self._sessions[session_id] = {
            "id": session_id,
            "state": ConversationState.COLLECTING,
            "message_history": message_history,
            "llm": llm,
            "llm_provider": llm_provider,
            "request": ReportRequestState(),  # 현재 진행 중인 보고서 요청 슬롯
            "reports": [],  # 생성된 보고서 목록 (GeneratedReportState)
            "current_report_id": None,  # 현재 활성 보고서 ID
            "context": {  # 기존 호환성을 위한 context 유지
                "reports": [],
                "current_report_id": None
            },
            "created_at": datetime.now().isoformat()
        }
        
        return self._sessions[session_id]
    
    def get(self, session_id: str) -> dict:
        """
        세션 조회
        
        Args:
            session_id: 세션 ID
        
        Returns:
            세션 dict
        
        Raises:
            KeyError: 세션이 존재하지 않음
        """
        if session_id not in self._sessions:
            raise KeyError(f"세션을 찾을 수 없습니다: {session_id}")
        
        return self._sessions[session_id]
    
    def delete(self, session_id: str):
        """
        세션 삭제
        
        Args:
            session_id: 세션 ID
        """
        if session_id in self._sessions:
            del self._sessions[session_id]

    def reset_session(self, session_id: str):
        """
        세션 request만 초기화 (reports는 유지)

        Args:
            session_id: 세션 ID
        """
        if session_id in self._sessions:
            # request만 초기화
            self._sessions[session_id]["request"] = ReportRequestState()
            self._sessions[session_id]["current_report_id"] = None
            
            # COLLECTING으로 State 전환
            self.update_state(session_id, ConversationState.COLLECTING)
            
            # context 초기화 (이전 보고서 설정 제거)
            context = self.get_context(session_id)
            context["current_report_id"] = None
            context["report_id"] = None
            context["selected_template_id"] = None
            context["custom_config"] = None
            context["selected_format"] = None
            context["filename"] = None
            context["collected_data"] = None
            context["special_instructions"] = {}
            context["report_type"] = None
            context["visualization_settings"] = None
            
            # reports 배열은 유지
            print(f"[SessionManager] 세션 초기화 완료 (reports 유지): {session_id}")
        else:
            # 세션이 없으면 새로 생성
            self.create(session_id)
            print(f"[SessionManager] 세션 생성 (초기화): {session_id}")
    
    def update_state(self, session_id: str, new_state: ConversationState):
        """
        State 업데이트
        
        Args:
            session_id: 세션 ID
            new_state: 새로운 상태
        """
        if session_id in self._sessions:
            self._sessions[session_id]["state"] = new_state
    
    def update_context(self, session_id: str, key: str, value: Any):
        """
        컨텍스트 업데이트
        
        Args:
            session_id: 세션 ID
            key: 컨텍스트 키
            value: 컨텍스트 값
        """
        if session_id in self._sessions:
            self._sessions[session_id]["context"][key] = value
            
            # llm_provider가 업데이트되면 LLM 인스턴스도 재생성
            if key == "llm_provider" and value != self._sessions[session_id]["llm_provider"]:
                print(f"🔄 LLM Provider 업데이트: {self._sessions[session_id]['llm_provider']} → {value}")
                try:
                    self._sessions[session_id]["llm"] = LLMFactory.create(value)
                    self._sessions[session_id]["llm_provider"] = value
                except Exception as e:
                    print(f"⚠️  LLM Provider 업데이트 실패: {e}")
    
    def update_llm_provider(self, session_id: str, provider: str):
        """
        LLM Provider 변경
        
        Args:
            session_id: 세션 ID
            provider: 새로운 LLM Provider (anthropic, openai, gemini)
        
        Raises:
            KeyError: 세션이 존재하지 않음
            ValueError: 지원하지 않는 Provider
        """
        if session_id not in self._sessions:
            raise KeyError(f"세션을 찾을 수 없습니다: {session_id}")
        
        try:
            # LLM 인스턴스 재생성
            new_llm = LLMFactory.create(provider)
            self._sessions[session_id]["llm"] = new_llm
            self._sessions[session_id]["llm_provider"] = provider
            self._sessions[session_id]["context"]["llm_provider"] = provider
            print(f"✅ LLM Provider 변경 완료: {provider}")
        except Exception as e:
            print(f"❌ LLM Provider 변경 실패: {e}")
            raise
    
    def get_context(self, session_id: str) -> dict:
        """
        컨텍스트 조회
        
        Args:
            session_id: 세션 ID
        
        Returns:
            컨텍스트 dict (세션이 없으면 빈 dict)
        """
        if session_id in self._sessions:
            return self._sessions[session_id]["context"]
        return {}
    
    def get_state(self, session_id: str) -> ConversationState:
        """
        State 조회
        
        Args:
            session_id: 세션 ID
        
        Returns:
            현재 상태 (세션이 없으면 IDLE)
        """
        if session_id in self._sessions:
            return self._sessions[session_id]["state"]
        return ConversationState.IDLE
    
    def update_slot(self, session_id: str, slot_name: str, value: Any):
        """
        슬롯 업데이트
        
        Args:
            session_id: 세션 ID
            slot_name: 슬롯 이름
            value: 슬롯 값
        """
        if session_id not in self._sessions:
            return
        
        session = self._sessions[session_id]
        request = session["request"]
        
        if hasattr(request, slot_name):
            setattr(request, slot_name, value)
    
    def update_report_spec(self, session_id: str, **fields):
        """
        report_spec 필드 업데이트 (명시적으로 제공된 필드만)
        
        Args:
            session_id: 세션 ID
            **fields: 업데이트할 필드 (topic, template, format, filename 등)
        
        Example:
            >>> session_manager.update_report_spec(session_id, topic="인기글 분석")
            >>> session_manager.update_report_spec(session_id, format="pdf", filename="report.pdf")
        """
        from .state import update_report_spec
        
        if session_id not in self._sessions:
            return
        
        request = self._sessions[session_id]["request"]
        update_report_spec(request, **fields)
    
    def get_request(self, session_id: str) -> ReportRequestState:
        """
        현재 보고서 요청 상태 조회
        
        Args:
            session_id: 세션 ID
        
        Returns:
            ReportRequestState 인스턴스
        """
        if session_id not in self._sessions:
            return ReportRequestState()
        
        return self._sessions[session_id]["request"]
    
    def reset_request(self, session_id: str):
        """
        보고서 요청 상태 초기화
        
        Args:
            session_id: 세션 ID
        """
        if session_id in self._sessions:
            self._sessions[session_id]["request"] = ReportRequestState()
            print(f"[SessionManager] request 초기화: {session_id}")
    
    def add_generated_report(self, session_id: str, report: GeneratedReportState):
        """
        생성된 보고서 추가
        
        Args:
            session_id: 세션 ID
            report: 생성된 보고서 상태
        """
        if session_id not in self._sessions:
            return
        
        session = self._sessions[session_id]
        session["reports"].append(report)
        session["current_report_id"] = report.report_id
        
        # 기존 context도 업데이트 (호환성)
        context = session["context"]
        context["reports"].append({
            "report_id": report.report_id,
            "title": report.title,
            "created_at": report.created_at
        })
        context["current_report_id"] = report.report_id
        context["report_id"] = report.report_id
    
    def get_current_report(self, session_id: str) -> GeneratedReportState | None:
        """
        현재 활성 보고서 조회
        
        Args:
            session_id: 세션 ID
        
        Returns:
            GeneratedReportState 또는 None
        """
        if session_id not in self._sessions:
            return None
        
        session = self._sessions[session_id]
        current_id = session["current_report_id"]
        
        if not current_id:
            return None
        
        return next((r for r in session["reports"] if r.report_id == current_id), None)
    
    def find_report_by_keyword(self, session_id: str, keyword: str) -> GeneratedReportState | None:
        """
        키워드로 보고서 검색 (최신순)
        
        Args:
            session_id: 세션 ID
            keyword: 검색 키워드
        
        Returns:
            GeneratedReportState 또는 None
        """
        if session_id not in self._sessions:
            return None
        
        session = self._sessions[session_id]
        keyword = keyword.lower()
        
        for report in reversed(session["reports"]):
            if keyword in report.title.lower():
                print(f"[SessionManager] 보고서 발견: {report.report_id} - {report.title}")
                return report
        
        print(f"[SessionManager] 키워드 '{keyword}'로 보고서를 찾을 수 없음")
        return None
    
    def get_conversation_history(self, session_id: str) -> List[Dict[str, str]]:
        """
        대화 히스토리 조회
        
        Args:
            session_id: 세션 ID
        
        Returns:
            대화 히스토리 리스트 (세션이 없으면 빈 리스트)
        """
        if session_id in self._sessions:
            messages = self._sessions[session_id]["message_history"].messages
            return [
                {"role": msg.type, "content": msg.content}
                for msg in messages
            ]
        return []
    
    def add_message(self, session_id: str, role: str, content: str):
        """
        대화 히스토리에 메시지 추가
        
        Args:
            session_id: 세션 ID
            role: 역할 (user, ai)
            content: 메시지 내용
        """
        if session_id in self._sessions:
            message_history = self._sessions[session_id]["message_history"]
            if role == "user":
                message_history.add_user_message(content)
            elif role == "ai":
                message_history.add_ai_message(content)
    
    def add_special_instructions(self, session_id: str, new_instructions: dict):
        """
        하위 호환성 래퍼: update_visualization_settings로 위임합니다.
        """
        self.update_visualization_settings(session_id, new_instructions)

    def update_visualization_settings(self, session_id: str, visualization_changes: dict):
        """
        VisualizationSettings DTO를 통해 시각화 설정을 업데이트합니다.

        Args:
            session_id: 세션 ID
            visualization_changes: IntentAnalyzer가 추출한 변경 사항
                {"add_types": [...], "remove_types": [...]}
        """
        if session_id not in self._sessions:
            return

        context = self._sessions[session_id]["context"]

        # 기존 VisualizationSettings 복원 또는 새로 생성
        existing_data = context.get("visualization_settings")
        if isinstance(existing_data, dict):
            settings = VisualizationSettings.from_dict(existing_data)
        else:
            settings = VisualizationSettings()

        # DTO의 update 메서드로 변경 적용
        settings.update(visualization_changes)

        # 직렬화하여 context에 저장
        context["visualization_settings"] = settings.to_dict()

        # 하위 호환성: 기존 special_instructions 형식도 동기화
        context["special_instructions"] = settings.to_legacy_accumulated()

        print(f"[SessionManager] visualization_settings 업데이트: {settings.to_dict()}", file=sys.stderr)
        print(f"[SessionManager] legacy special_instructions 동기화: {context['special_instructions']}", file=sys.stderr)
    
    def get_special_instructions(self, session_id: str) -> dict:
        """
        누적된 special_instructions 조회 (하위 호환성)
        VisualizationSettings에서 legacy 형식으로 변환하여 반환합니다.

        Returns:
            {"remove_types": [...], "add_types": [...]}
        """
        if session_id not in self._sessions:
            return {}

        context = self._sessions[session_id]["context"]

        # VisualizationSettings가 있으면 그것에서 변환
        vs_data = context.get("visualization_settings")
        if isinstance(vs_data, dict):
            settings = VisualizationSettings.from_dict(vs_data)
            return settings.to_legacy_accumulated()

        # 폴백: 기존 special_instructions 반환
        return context.get("special_instructions", {})

    def get_visualization_settings(self, session_id: str) -> VisualizationSettings:
        """
        VisualizationSettings DTO를 직접 반환합니다.

        Returns:
            VisualizationSettings 인스턴스
        """
        if session_id not in self._sessions:
            return VisualizationSettings()

        context = self._sessions[session_id]["context"]
        vs_data = context.get("visualization_settings")

        if isinstance(vs_data, dict):
            return VisualizationSettings.from_dict(vs_data)

        return VisualizationSettings()

    def add_report(self, session_id: str, report_id: str, title: str):
        """
        보고서를 reports 배열에 추가하고 current_report_id 업데이트

        Args:
            session_id: 세션 ID
            report_id: 보고서 ID
            title: 보고서 제목
        """
        context = self.get_context(session_id)
        reports = context.get("reports", [])

        reports.append({
            "report_id": report_id,
            "title": title,
            "created_at": datetime.now().isoformat()
        })

        context["reports"] = reports
        context["current_report_id"] = report_id
        context["report_id"] = report_id  # 기존 호환성 유지

    def find_report_by_title(self, session_id: str, keyword: str) -> dict | None:
        """
        title 키워드로 보고서 검색 (최신순)

        Args:
            session_id: 세션 ID
            keyword: 검색 키워드

        Returns:
            찾은 보고서 dict 또는 None
        """
        context = self.get_context(session_id)
        reports = context.get("reports", [])
        keyword = keyword.lower()

        # 키워드 포함된 보고서 찾기 (최신순)
        for report in reversed(reports):
            if keyword in report["title"].lower():
                print(f"[SessionManager] 보고서 발견: {report['report_id']} - {report['title']}")
                return report

        print(f"[SessionManager] 키워드 '{keyword}'로 보고서를 찾을 수 없음")
        return None

