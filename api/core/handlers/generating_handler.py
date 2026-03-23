"""
GeneratingHandler - GENERATING 상태 처리 및 보고서 생성

Orchestrator에서 분리된 보고서 생성 관련 로직.
"""
import sys
import json
import uuid
from datetime import datetime

from ..state import (
    ConversationState,
    GeneratedReportState,
    ReportRequestState,
)
from ..prompt_builder import build_enhanced_prompt_instructions
from ..utils import (
    determine_filename,
    resolve_template_id,
    parse_report_result,
    flatten_length_config,
    clean_custom_config,
    apply_remove_types,
)


class GeneratingHandler:
    """
    GENERATING 상태 처리 - 보고서 생성 로직.

    Orchestrator에서 분리된 보고서 생성 관련 메서드를 담당합니다.
    """

    def __init__(self, session_manager, mcp_client):
        """
        Args:
            session_manager: SessionManager 인스턴스
            mcp_client: MCP 클라이언트 (Tool 호출용)
        """
        self.session_manager = session_manager
        self.mcp_client = mcp_client

    async def handle(
        self,
        session_id: str,
        request: ReportRequestState,
        report_store: dict
    ) -> dict:
        """
        GENERATING State 처리 - 보고서 자동 생성.

        Args:
            session_id: 세션 ID
            request: 보고서 요청 상태
            report_store: 보고서 저장소

        Returns:
            {
                "messages": [WebSocket 메시지 목록],
                "final_intent": "최종 intent",
                "next_state": "다음 상태"
            }
        """
        print(f"[GeneratingHandler] 보고서 생성 시작", file=sys.stderr)

        # loading 메시지 먼저 반환
        messages = [{
            "type": "loading",
            "message": "보고서를 작성하고 있습니다..."
        }]

        # 보고서 생성 실행
        generation_result = await self.trigger_report_generation(session_id, report_store)

        if generation_result["status"] == "success":
            report_id = generation_result["report_id"]

            # template_id 결정 (우선순위: custom_config.base_template > request.template > context.selected_template_id > report_type fallback > "default")
            context = self.session_manager.get_context(session_id)

            template_id = resolve_template_id(request, context)

            # GeneratedReportState 생성 및 저장
            generated = GeneratedReportState(
                report_id=report_id,
                title=report_store[report_id]["title"],
                report_data=report_store[report_id]["report_data"],
                format=request.format,
                filename=request.filename,
                template_id=template_id
            )
            self.session_manager.add_generated_report(session_id, generated)

            print(f"[GeneratingHandler] 보고서 생성 완료 - template_id: {template_id}", file=sys.stderr)

            # format 미리 지정됐으면 바로 FILE 생성
            if request.format:
                print(f"[GeneratingHandler] format 미리 지정됨: {request.format}", file=sys.stderr)

                report_store[report_id]["format"] = request.format

                filename_base = report_store[report_id].get("filename", "report")
                if "." in filename_base:
                    filename_base = filename_base.rsplit(".", 1)[0]

                self.session_manager.update_state(session_id, ConversationState.COMPLETED)

                messages.append({
                    "type": "file_ready",
                    "report_id": report_id,
                    "suggested_filename": filename_base,
                    "format": request.format,
                    "version": 1,
                    "content": f"✅ {request.format.upper()} 형식으로 파일이 준비되었습니다."
                })

                return {
                    "messages": messages,
                    "final_intent": "report_complete",
                    "next_state": ConversationState.COMPLETED.value
                }

            # format 없으면 선택 안내
            self.session_manager.update_state(session_id, ConversationState.COMPLETED)

            messages.append({
                "type": "format_selection",
                "content": "보고서가 생성되었습니다! 어떤 형식으로 다운로드하시겠어요?",
                "report_id": report_id,
                "options": [
                    {"label": "마크다운 (.md)", "value": "md"},
                    {"label": "워드 (.docx)", "value": "docx"},
                    {"label": "엑셀 (.xlsx)", "value": "xlsx"},
                    {"label": "PDF (.pdf)", "value": "pdf"}
                ]
            })

            return {
                "messages": messages,
                "final_intent": "report_complete",
                "next_state": ConversationState.COMPLETED.value
            }

        else:
            # 생성 실패
            print(f"[GeneratingHandler] 보고서 생성 실패: {generation_result['message']}", file=sys.stderr)

            self.session_manager.update_state(session_id, ConversationState.COLLECTING)

            return {
                "messages": [{
                    "type": "error",
                    "content": f"❌ {generation_result['message']}"
                }],
                "final_intent": "error",
                "next_state": ConversationState.COLLECTING.value
            }

    async def trigger_report_generation(
        self,
        session_id: str,
        report_store: dict
    ) -> dict:
        """
        보고서 생성 자동 실행 (TEMPLATE_SELECTION/CUSTOMIZE 이후).

        Args:
            session_id: 세션 ID
            report_store: 보고서 저장소 (main.py에서 전달)

        Returns:
            {
                "status": "success|error",
                "report_id": "...",
                "message": "..."
            }
        """
        context = self.session_manager.get_context(session_id)
        request = self.session_manager.get_request(session_id)

        try:
            # generate_report Tool 호출
            collected_data = context.get("collected_data", "")

            # topic 결정 (우선순위: request.report_spec.topic > context.topic > 기본값)
            topic = None
            if request and request.report_spec:
                topic = request.report_spec.get("topic")
            if not topic:
                topic = context.get("topic")
            if not topic:
                topic = "데이터 분석"

            print(f"[GeneratingHandler] topic 결정: {topic}", file=sys.stderr)

            llm_provider = context.get("llm_provider", "anthropic")

            # template_id 결정
            template_id = resolve_template_id(request, context)

            # custom_config 우선순위: request.custom_config > context.custom_config
            custom_config = request.custom_config or context.get("custom_config")

            # length 슬롯에서 style/section_lengths 추출하여 custom_config에 병합
            if custom_config and isinstance(custom_config, dict):
                flatten_length_config(custom_config)

            # VisualizationSettings DTO에서 설정 조회
            viz_settings = self.session_manager.get_visualization_settings(session_id)
            accumulated_special = viz_settings.to_legacy_accumulated()

            # custom_config에 visualization_settings 직접 전달 (직렬화 불필요)
            if not custom_config:
                custom_config = {}

            if not viz_settings.is_empty():
                custom_config["special_instructions"] = accumulated_special
                print(f"[GeneratingHandler] custom_config에 visualization_settings 반영: {accumulated_special}", file=sys.stderr)

            # special_instructions 직렬화는 _clean_custom_config에서 일괄 처리

            # 새로운 request state 구조에서 지시사항 추출
            enhanced_instructions = build_enhanced_prompt_instructions(request)
            print(f"[GeneratingHandler] 향상된 프롬프트 지시사항 생성 완료", file=sys.stderr)

            # 프롬프트에 special_instructions 및 enhanced_instructions 포함
            data_with_instructions = collected_data

            instruction_parts = []

            if accumulated_special and accumulated_special.get("remove_types"):
                instruction_parts.append(f"""특수 지시사항:
{json.dumps(accumulated_special, ensure_ascii=False, indent=2)}""")

            if enhanced_instructions:
                instruction_parts.append(enhanced_instructions)

            if instruction_parts:
                data_with_instructions = f"""{collected_data}

{chr(10).join(instruction_parts)}

위 지시사항을 반영하여 보고서를 생성하세요."""

            # report_type 결정 (context에서 조회, 기본값 analytical)
            report_type = context.get("report_type", "analytical")

            report_params = {
                "data": data_with_instructions,
                "title": topic,
                "template_id": template_id,
                "report_type": report_type,
                "llm_provider": llm_provider
            }

            if custom_config:
                cleaned_custom_config = clean_custom_config(custom_config)
                report_params["custom_config"] = cleaned_custom_config

            report_result = await self.mcp_client.call_tool("generate_report", report_params)

            # report_result 유효성 검증 및 타입 처리
            report_data = parse_report_result(report_result)
            if report_data is None:
                return report_data  # 에러 dict가 반환됨

            if isinstance(report_data, dict) and report_data.get("status") == "error":
                return report_data

            if report_data.get("status") == "success":
                report_id = str(uuid.uuid4())
                report_json = report_data.get("report", {})

                # 후처리: 누적된 remove_types 적용
                apply_remove_types(report_json, accumulated_special)

                # report_data 유효성 검증
                if not report_json or not isinstance(report_json, dict):
                    raise Exception("보고서 데이터가 올바르지 않습니다")

                # 필수 필드 검증
                if "title" not in report_json:
                    print(f"[GeneratingHandler] 경고: title 필드 없음, 기본값 사용", file=sys.stderr)
                    report_json["title"] = topic

                print(f"[GeneratingHandler] report_data 유효성 검증 완료", file=sys.stderr)

                # 파일명 결정
                final_filename = determine_filename(request, report_json, topic)

                report_store[report_id] = {
                    "report_data": report_json,
                    "filename": final_filename,
                    "title": report_json.get("title", topic),
                    "format": "md",
                    "version": 1,
                    "created_at": datetime.now().isoformat()
                }

                # 보고서를 세션에 추가
                report_title = report_json.get("title", topic)
                self.session_manager.add_report(session_id, report_id, report_title)

                print(f"[GeneratingHandler] 보고서 생성 완료 - report_id: {report_id}", file=sys.stderr)

                return {
                    "status": "success",
                    "report_id": report_id,
                    "message": "보고서가 생성되었습니다",
                    "final_intent": "report_complete"
                }
            else:
                error_message = report_data.get("message", "보고서 생성 실패")
                print(f"[GeneratingHandler] 보고서 생성 실패: {error_message}", file=sys.stderr)

                return {
                    "status": "error",
                    "message": error_message,
                    "final_intent": "error"
                }

        except Exception as e:
            print(f"[GeneratingHandler] 보고서 생성 중 예외 발생: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc(file=sys.stderr)

            return {
                "status": "error",
                "message": f"보고서 생성 중 오류가 발생했습니다: {str(e)}",
                "final_intent": "error"
            }
