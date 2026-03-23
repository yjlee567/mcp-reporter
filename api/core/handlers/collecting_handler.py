"""
CollectingHandler - COLLECTING 상태 처리

Orchestrator에서 분리된 슬롯 수집 및 템플릿 선택 관련 로직.
"""
import sys
from typing import Optional, List, Tuple

from ..state import (
    ConversationState,
    ReportRequestState,
    is_ready_to_generate,
    get_missing_slots,
    add_requirement,
)
from ..pipeline_executor import PipelineExecutor, normalize_data_source
from ..utils import (
    should_skip_template_selection,
    apply_slots_to_session,
)


def create_template_selection_message(
    recommended_template: Optional[str] = None,
    reason: Optional[str] = None,
    topic: Optional[str] = None
) -> dict:
    """
    템플릿 선택 메시지 생성 (ChatWindow UI 컴포넌트용)

    Args:
        recommended_template: 추천 템플릿 ID (optional)
        reason: 추천 이유 (optional)
        topic: 보고서 주제 (optional)

    Returns:
        ChatWindow.tsx의 템플릿 선택 UI가 기대하는 메시지 구조
    """
    from ..template_selector import TEMPLATE_REGISTRY, TEMPLATE_COMMON_SECTIONS

    # TEMPLATE_REGISTRY (단일 소스)에서 템플릿 옵션 생성
    template_options = [
        {
            "id": t["id"],
            "name": t["name"],
            "description": t["description"],
            "sections": TEMPLATE_COMMON_SECTIONS.get(t["id"], []) or []
        }
        for t in TEMPLATE_REGISTRY
    ]

    # 메시지 텍스트 생성
    if topic:
        content = f"'{topic}' 보고서를 생성합니다.\n사용할 템플릿을 선택해주세요."
    else:
        content = "수집된 데이터를 분석했습니다.\n사용할 템플릿을 선택해주세요."

    # 메시지 구조 반환 (ChatWindow.tsx 호환)
    message = {
        "type": "template_selection",
        "content": content,
        "templateOptions": template_options
    }

    # 추천 템플릿 정보 추가
    if recommended_template:
        message["recommended"] = recommended_template

    if reason:
        message["recommendedReason"] = reason

    return message


def filter_templates_by_sections(request: ReportRequestState) -> Tuple[List[str], Optional[str]]:
    """
    섹션 요구사항을 기반으로 템플릿 필터링

    Args:
        request: ReportRequestState 인스턴스

    Returns:
        (filtered_templates, referenced_section)
        - filtered_templates: 필터링된 템플릿 ID 리스트
        - referenced_section: 참조된 섹션 이름 (없으면 None)
    """
    from ..template_selector import check_section_support

    # 모든 사용 가능한 템플릿
    all_templates = ["default", "executive", "technical", "trend", "custom"]

    # content_requirements에서 섹션 참조 추출
    referenced_sections = set()
    for req in request.content_requirements:
        if req.section and req.status == "active":
            referenced_sections.add(req.section)

    # operations에서 섹션 참조 추출
    for op in request.operations:
        if op.section and op.status != "cancelled":
            referenced_sections.add(op.section)

    # custom_config.sections에서 섹션 참조 추출
    if request.custom_config:
        custom_sections = request.custom_config.get("sections", [])
        if custom_sections:
            for section in custom_sections:
                referenced_sections.add(section)
            print(f"[CollectingHandler] custom_config.sections 추가: {custom_sections}", file=sys.stderr)

    # 섹션 참조가 없으면 필터링하지 않음
    if not referenced_sections:
        return all_templates, None

    # 첫 번째 참조된 섹션 사용 (로깅용)
    referenced_section = list(referenced_sections)[0]

    # 모든 참조된 섹션을 지원하는 템플릿만 필터링
    filtered_templates = []
    for template_id in all_templates:
        supports_all = all(
            check_section_support(template_id, section)
            for section in referenced_sections
        )
        if supports_all:
            filtered_templates.append(template_id)

    return filtered_templates, referenced_section


class CollectingHandler:
    """
    COLLECTING 상태 처리 - 슬롯 수집 및 템플릿 선택 로직.

    Orchestrator에서 분리된 COLLECTING 상태 관련 메서드를 담당합니다.
    """

    def __init__(self, session_manager, mcp_client, intent_analyzer_getter):
        """
        Args:
            session_manager: SessionManager 인스턴스
            mcp_client: MCP 클라이언트 (Tool 호출용)
            intent_analyzer_getter: 세션별 IntentAnalyzer를 반환하는 콜백 (session_id) -> IntentAnalyzer
        """
        self.session_manager = session_manager
        self.mcp_client = mcp_client
        self.get_intent_analyzer = intent_analyzer_getter

    async def handle(
        self,
        session_id: str,
        message: str,
        request: ReportRequestState,
        report_store: dict
    ) -> dict:
        """
        COLLECTING State 처리 - 슬롯 채우기.

        Args:
            session_id: 세션 ID
            message: 사용자 메시지
            request: 현재 보고서 요청 상태
            report_store: 보고서 저장소

        Returns:
            {
                "messages": [WebSocket 메시지 목록],
                "final_intent": "최종 intent",
                "next_state": "다음 상태"
            }
        """
        session = self.session_manager.get(session_id)
        llm = session["llm"]
        context = session["context"]
        history = session["message_history"].messages

        # 템플릿 선택 대기 중인지 확인 (document 타입은 템플릿 선택 불필요)
        awaiting_template = (
            request.data is not None
            and request.template is None
            and not should_skip_template_selection(request)
        )

        # TEMPLATE_REGISTRY (단일 소스)에서 사용 가능한 템플릿 목록 생성
        from ..template_selector import TEMPLATE_REGISTRY
        templates_list = [{"id": t["id"], "name": t["name"]} for t in TEMPLATE_REGISTRY]

        # 1. IntentAnalyzer로 슬롯 추출 (context 전달) - 세션별 캐시 사용
        analyzer = self.get_intent_analyzer(session_id)
        result = await analyzer.analyze(
            message=message,
            state=ConversationState.COLLECTING.value,
            context={
                **context,
                "awaiting_template_selection": awaiting_template,
                "available_templates": templates_list,
                "current_slots": {
                    "data_source": request.data_source,
                    "format": request.format,
                    "topic": request.topic
                }
            },
            history=history
        )

        slots = result.get("slots", {})
        intent = result.get("intent", "generate")

        print(f"[CollectingHandler] 추출된 슬롯: {slots}", file=sys.stderr)
        print(f"[CollectingHandler] intent: {intent}", file=sys.stderr)

        # greeting/out_of_scope/ask_for_info 처리
        if intent in ["greeting", "out_of_scope", "ask_for_info"]:
            return {
                "messages": [{
                    "type": "message",
                    "role": "assistant",
                    "content": result.get("clarification_question", "어떤 보고서를 만들어드릴까요?")
                }],
                "final_intent": intent,
                "next_state": ConversationState.COLLECTING.value
            }

        # 2. 슬롯 업데이트
        self._update_slots(session_id, slots)

        # 3. 업데이트된 request 조회
        request = self.session_manager.get_request(session_id)

        # 4. custom_config가 있으면 섹션 기반 템플릿 매칭 시도
        result_msg = self._try_custom_config_template_matching(session_id, request)
        if result_msg is not None:
            return result_msg
        request = self.session_manager.get_request(session_id)

        # 5. 템플릿 추천 및 섹션 기반 필터링 (데이터 수집 전에 수행)
        if not request.template and request.data and not should_skip_template_selection(request):
            result_msg = self._recommend_template(request)
            if result_msg is not None:
                return result_msg
            request = self.session_manager.get_request(session_id)

        # 5.5. 템플릿 호환성 검증 (템플릿이 선택된 경우)
        if request.template:
            from ..template_selector import auto_resolve_compatibility

            resolved_template, resolution_msg = auto_resolve_compatibility(request.template, request)

            if resolution_msg:
                self.session_manager.update_slot(session_id, "template", resolved_template)
                request = self.session_manager.get_request(session_id)
                print(f"[CollectingHandler] 템플릿 호환성 문제 해결: {request.template} → {resolved_template}", file=sys.stderr)
                print(f"[CollectingHandler] 해결 메시지: {resolution_msg}", file=sys.stderr)

        # 6. 데이터 수집 (템플릿 선택 후 수행)
        if slots.get("data_source") and not request.data:
            result_msg = await self._collect_data(session_id, request)
            if result_msg is not None:
                return result_msg
            request = self.session_manager.get_request(session_id)

        # 7. 업데이트된 request 조회
        request = self.session_manager.get_request(session_id)

        # 8. 모든 필수 슬롯 채워졌으면 GENERATING으로 전환
        if is_ready_to_generate(request):
            # 템플릿이 없으면 보고서 생성 불가 (document 타입 제외)
            if not request.template and not should_skip_template_selection(request):
                result_msg = self._handle_missing_template(session_id, request)
                if result_msg is not None:
                    return result_msg
                request = self.session_manager.get_request(session_id)

        # 8. custom 템플릿 선택 시 섹션 구성 확인
        if request.template == "custom" and not request.custom_config:
            print(f"[CollectingHandler] custom 템플릿 선택됨, 섹션 구성 질문 필요", file=sys.stderr)

            return {
                "messages": [{
                    "type": "template_customize",
                    "content": "원하는 보고서 구성을 말씀해주세요.\n\n예시:\n• '차트 빼고 표 위주로, 섹션은 개요/매출분석/결론으로 구성해줘'\n• '기본 템플릿에 리스크 분석 추가해줘'\n• '경영진용으로 핵심 요약 중심으로'\n\n입력 후 바로 보고서 생성이 시작됩니다."
                }],
                "final_intent": "awaiting_custom_config",
                "next_state": ConversationState.COLLECTING.value
            }

        # 9. 생성 준비 확인
        if is_ready_to_generate(request):
            print(f"[CollectingHandler] 모든 슬롯 채워짐, GENERATING으로 전환", file=sys.stderr)
            self.session_manager.update_state(session_id, ConversationState.GENERATING)
            return {
                "messages": [],
                "final_intent": "slot_filled",
                "next_state": ConversationState.GENERATING.value,
                "continue_processing": True,
            }

        # 10. 부족한 슬롯 질문
        missing = get_missing_slots(request)
        print(f"[CollectingHandler] 부족한 슬롯: {missing}", file=sys.stderr)

        missing_messages = {
            "data_source": "어떤 데이터를 분석하시겠습니까?",
            "data": "데이터를 수집 중입니다...",
            "template": "어떤 템플릿으로 보고서를 생성하시겠습니까?"
        }

        clarification = missing_messages.get(missing[0], "추가 정보가 필요합니다.")

        return {
            "messages": [{
                "type": "message",
                "role": "assistant",
                "content": clarification
            }],
            "final_intent": "clarification",
            "next_state": ConversationState.COLLECTING.value
        }

    def _update_slots(self, session_id: str, slots: dict) -> None:
        """슬롯 값들을 session_manager에 업데이트.

        COLLECTING 고유 확장 슬롯(visualization_changes, content_requirements,
        custom_config→template 자동 설정)을 먼저 처리하고,
        기본 슬롯은 공통 함수 apply_slots_to_session()에 위임합니다.
        """
        # COLLECTING 고유 확장 슬롯 분리
        extended_slots = ("visualization_changes", "content_requirements")
        base_slots = {}

        for slot, value in slots.items():
            if value is None:
                continue

            if slot == "visualization_changes":
                self.session_manager.update_visualization_settings(session_id, value)
                print(f"[CollectingHandler] visualization_changes → visualization_settings 업데이트: {value}", file=sys.stderr)
            elif slot == "content_requirements":
                request = self.session_manager.get_request(session_id)
                for req_data in value:
                    req_type = req_data.get("type")
                    req_section = req_data.get("section")
                    req_params = req_data.get("params", {})
                    if req_type:
                        added_req = add_requirement(request, req_type, req_params, req_section)
                        print(f"[CollectingHandler] 콘텐츠 요구사항 추가: {req_type} (section={req_section}, id={added_req.id})", file=sys.stderr)
            else:
                base_slots[slot] = value

        # 기본 슬롯은 공통 함수에 위임
        if base_slots:
            apply_slots_to_session(self.session_manager, session_id, base_slots, caller="CollectingHandler")

        # custom_config가 설정됐는데 template이 없으면 자동으로 "custom" 설정
        if "custom_config" in slots and slots["custom_config"] is not None:
            request = self.session_manager.get_request(session_id)
            if not request.template:
                self.session_manager.update_report_spec(session_id, template="custom")
                print(f"[CollectingHandler] custom_config 감지로 template='custom' 자동 설정", file=sys.stderr)

    def _try_custom_config_template_matching(self, session_id: str, request: ReportRequestState):
        """custom_config가 있으면 섹션 기반 템플릿 매칭 시도. 반환값이 None이면 계속 진행."""
        if not request.custom_config or request.template:
            return None

        custom_sections = request.custom_config.get("sections", [])

        if custom_sections:
            print(f"[CollectingHandler] custom_config.sections 감지: {custom_sections}, 템플릿 매칭 시도", file=sys.stderr)

            filtered_templates, referenced_section = filter_templates_by_sections(request)
            filtered_templates_without_custom = [t for t in filtered_templates if t != "custom"]

            if len(filtered_templates_without_custom) == 1:
                selected_template = filtered_templates_without_custom[0]
                self.session_manager.update_slot(session_id, "template", selected_template)
                print(f"[CollectingHandler] 섹션 매칭으로 템플릿 자동 선택: {selected_template} (섹션: {custom_sections})", file=sys.stderr)
            elif len(filtered_templates_without_custom) > 1:
                print(f"[CollectingHandler] 섹션 '{referenced_section}' 지원 템플릿 여러 개: {filtered_templates_without_custom}, 사용자 선택 필요", file=sys.stderr)
            else:
                self.session_manager.update_slot(session_id, "template", "custom")
                print(f"[CollectingHandler] 섹션 '{referenced_section}'을 지원하는 기존 템플릿 없음, template='custom' 설정", file=sys.stderr)
        else:
            self.session_manager.update_slot(session_id, "template", "custom")
            print(f"[CollectingHandler] custom_config 감지 (섹션 지정 없음), template='custom' 자동 설정", file=sys.stderr)

        return None

    def _build_template_recommendation(self, request: ReportRequestState):
        """
        섹션 기반 필터링 + 템플릿 추천 공통 로직.

        Returns:
            - {"action": "auto_select", "template": str, "section": str|None}
              → 필터 결과가 1개일 때 (호출자가 session_manager로 저장)
            - {"action": "user_select", "message": dict}
              → 사용자 선택이 필요할 때 (호출자가 메시지 반환)
        """
        from ..template_selector import recommend_templates

        filtered_templates, referenced_section = filter_templates_by_sections(request)
        topic = request.report_spec.get("topic", "")

        # 필터 결과가 1개 → 자동 선택
        if len(filtered_templates) == 1:
            return {
                "action": "auto_select",
                "template": filtered_templates[0],
                "section": referenced_section,
            }

        # 필터 결과가 여러 개 또는 0개 → 추천 후 사용자 선택
        recommended_templates, reason = recommend_templates(topic, request.data)
        recommended_template = recommended_templates[0] if recommended_templates else None

        if filtered_templates and recommended_template not in filtered_templates:
            recommended_template = filtered_templates[0]
            if referenced_section:
                reason = f"{referenced_section} 섹션을 포함하고 있습니다"
            else:
                reason = "데이터 분석에 적합합니다"

        print(f"[CollectingHandler] 템플릿 추천: {recommended_template} (이유: {reason})", file=sys.stderr)

        selection_message = create_template_selection_message(
            recommended_template=recommended_template,
            reason=reason,
            topic=topic,
        )

        return {
            "action": "user_select",
            "message": {
                "messages": [selection_message],
                "final_intent": "slot_filled",
                "next_state": ConversationState.COLLECTING.value,
            },
        }

    def _recommend_template(self, request: ReportRequestState):
        """템플릿 추천 및 섹션 기반 필터링. 사용자 선택이 필요하면 메시지 dict 반환, 아니면 None."""
        result = self._build_template_recommendation(request)

        if result["action"] == "auto_select":
            # 자동 선택은 호출자(handle)가 session_manager로 저장
            return None

        return result["message"]

    async def _collect_data(self, session_id: str, request: ReportRequestState):
        """데이터 수집 실행. 템플릿 선택이 필요하면 메시지 dict 반환, 아니면 None."""
        data_source_steps = request.data_source

        print(f"[CollectingHandler] 데이터 수집 시작: {len(data_source_steps)}단계", file=sys.stderr)

        try:
            pipeline = PipelineExecutor(self.mcp_client)
            pipeline_result = await pipeline.execute(data_source_steps)
            data = pipeline_result.data
            self.session_manager.update_slot(session_id, "data", data)
            self.session_manager.update_context(session_id, "collected_data", data)

            print(f"[CollectingHandler] 데이터 수집 완료", file=sys.stderr)

            # 데이터 수집 후 템플릿이 없으면 섹션 기반 필터링 및 추천
            request = self.session_manager.get_request(session_id)
            if not request.template and not should_skip_template_selection(request):
                result = self._build_template_recommendation(request)

                if result["action"] == "auto_select":
                    self.session_manager.update_slot(session_id, "template", result["template"])
                    print(f"[CollectingHandler] 템플릿 자동 선택 (데이터 수집 후): {result['template']} (섹션: {result['section']})", file=sys.stderr)
                else:
                    return result["message"]

        except Exception as e:
            print(f"[CollectingHandler] 데이터 수집 실패: {e}", file=sys.stderr)
            return {
                "messages": [{
                    "type": "error",
                    "content": f"데이터 수집 중 오류가 발생했습니다: {str(e)}"
                }],
                "final_intent": "error",
                "next_state": ConversationState.COLLECTING.value
            }

        return None

    def _handle_missing_template(self, session_id: str, request: ReportRequestState):
        """템플릿 미선택 시 추천/선택 요청. 메시지 dict 반환 또는 None."""
        print(f"[CollectingHandler] 템플릿 선택 필요", file=sys.stderr)

        result = self._build_template_recommendation(request)

        if result["action"] == "auto_select":
            self.session_manager.update_slot(session_id, "template", result["template"])
            print(f"[CollectingHandler] 템플릿 자동 선택 (생성 전): {result['template']} (섹션: {result['section']})", file=sys.stderr)
            return None

        return result["message"]
