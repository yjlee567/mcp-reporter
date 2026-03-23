"""
CompletedHandler - COMPLETED 상태 처리

Orchestrator에서 분리된 다운로드/수정/새 보고서 관련 로직.
"""
import sys
import json

from ..state import ConversationState
from ..utils import extract_visualizations, strip_extension, apply_slots_to_session
from interpreters import CompletedInterpreter


class CompletedHandler:
    """
    COMPLETED 상태 처리 - 다운로드, 수정, 새 보고서.

    _handle_completed: 사용자 메시지 해석 → actions 실행 → State 전환
    _execute_actions: actions 배열 순차 실행
    _handle_download: 다운로드 공통 처리
    """

    def __init__(self, session_manager, mcp_client, edit_handler, intent_analyzer_getter):
        """
        Args:
            session_manager: SessionManager 인스턴스
            mcp_client: MCP 클라이언트 (Tool 호출용)
            edit_handler: EditHandler 인스턴스
            intent_analyzer_getter: 세션별 IntentAnalyzer를 반환하는 콜백 (session_id) -> IntentAnalyzer
        """
        self.session_manager = session_manager
        self.mcp_client = mcp_client
        self.edit_handler = edit_handler
        self.get_intent_analyzer = intent_analyzer_getter

    async def handle(
        self,
        session_id: str,
        message: str,
        report_store: dict
    ) -> dict:
        """
        COMPLETED State 처리 - 다운로드/수정/새 보고서.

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
        session = self.session_manager.get(session_id)
        llm = session["llm"]
        context = session["context"]

        # 현재 보고서의 시각화 목록 추출
        current_visualizations = []
        current_report = self.session_manager.get_current_report(session_id)

        if current_report and current_report.report_data:
            report_data = current_report.report_data
            current_visualizations = extract_visualizations(report_data)

            print(f"[CompletedHandler] 현재 보고서 시각화 목록 추출 완료: {len(current_visualizations)}개", file=sys.stderr)
            print(f"[DEBUG] current_visualizations: {json.dumps(current_visualizations, ensure_ascii=False)}", file=sys.stderr)

        # context에 시각화 목록 추가
        context_with_viz = {**context, "current_visualizations": current_visualizations}
        print(f"[DEBUG] CompletedInterpreter context에 current_visualizations 포함 여부: {'current_visualizations' in context_with_viz}", file=sys.stderr)

        # IntentAnalyzer 가져오기 (세션별 캐시 사용)
        intent_analyzer = self.get_intent_analyzer(session_id)

        # CompletedInterpreter에 IntentAnalyzer와 context 전달
        interpreter = CompletedInterpreter(llm, intent_analyzer)
        result = await interpreter.interpret(message, context_with_viz)

        print(f"[DEBUG] CompletedInterpreter 원본 반환값: {json.dumps(result, ensure_ascii=False)}", file=sys.stderr)

        actions = result.get("actions", [])
        print(f"[CompletedHandler] COMPLETED actions: {len(actions)}개", file=sys.stderr)

        if not actions:
            return {
                "messages": [{
                    "type": "message",
                    "role": "assistant",
                    "content": "무엇을 도와드릴까요?\n\n• 다운로드: 'pdf로 받고 싶어'\n• 내용 수정: '결론 더 자세히 써줘'\n• 새 보고서: '새 보고서 만들어줘'\n• 종료: '완료'"
                }],
                "final_intent": "unknown",
                "next_state": ConversationState.COMPLETED.value
            }

        # _execute_actions() 재사용
        execution_result = await self.execute_actions(session_id, actions, report_store)

        # State 전환 결정
        final_intent = execution_result.get("final_intent", "unknown")
        edit_succeeded = execution_result.get("success", False)

        if final_intent in ("edit", "content_revision", "revise"):
            if edit_succeeded:
                # 수정 완료 - COMPLETED로 전환 (다운로드/추가 수정 가능)
                self.session_manager.update_state(session_id, ConversationState.COMPLETED)
                next_state = ConversationState.COMPLETED.value
            else:
                # 수정 실패 - COMPLETED 유지 (재시도 가능)
                next_state = ConversationState.COMPLETED.value
        elif final_intent == "new_report":
            # 새 보고서 - execute_actions에서 이미 세션 초기화 + 슬롯 적용 완료
            next_state = ConversationState.COLLECTING.value

            # 슬롯이 함께 전달된 경우 → orchestrator가 COLLECTING 핸들러를 호출하도록 위임
            carried_slots = execution_result.get("carried_slots", {})
            if carried_slots:
                print(f"[CompletedHandler] new_report 슬롯 전달됨 → COLLECTING 자동 진행 요청", file=sys.stderr)
                return {
                    "messages": execution_result.get("messages", []),
                    "final_intent": final_intent,
                    "next_state": next_state,
                    "continue_processing": True,
                }

            print(f"[CompletedHandler] 새 보고서 요청 - 세션 초기화 완료", file=sys.stderr)
        elif final_intent == "done":
            # 종료 - 세션 초기화 및 COLLECTING으로 전환
            self.session_manager.reset_session(session_id)
            next_state = ConversationState.COLLECTING.value
            print(f"[CompletedHandler] 종료 요청 - 세션 초기화 완료", file=sys.stderr)
        else:
            # download, filename_change 등 - COMPLETED 유지
            next_state = ConversationState.COMPLETED.value

        return {
            "messages": execution_result.get("messages", []),
            "final_intent": final_intent,
            "next_state": next_state
        }

    async def handle_download(
        self,
        session_id: str,
        report_id: str,
        requested_format: str,
        report_store: dict
    ) -> dict:
        """
        다운로드 공통 처리 (FILE_READY, REVISION 공통).

        Args:
            session_id: 세션 ID
            report_id: 보고서 ID
            requested_format: 요청된 파일 형식 (md/docx/xlsx/pdf)
            report_store: 보고서 저장소 (main.py에서 전달)

        Returns:
            WebSocket 메시지 dict
        """
        if not report_id or report_id not in report_store:
            return {
                "type": "error",
                "content": "❌ 보고서를 찾을 수 없습니다."
            }

        # 파일명 업데이트 (format은 report_store에 덮어쓰지 않음)
        filename_base = strip_extension(report_store[report_id]["filename"])

        # 컨텍스트 업데이트
        self.session_manager.update_context(session_id, "selected_format", requested_format)
        self.session_manager.update_context(session_id, "suggested_filename", filename_base)

        print(f"[CompletedHandler] 파일 준비 완료: {filename_base}.{requested_format}", file=sys.stderr)

        # file_ready 메시지 반환
        version = report_store[report_id].get("version", 1)
        return {
            "type": "file_ready",
            "report_id": report_id,
            "suggested_filename": filename_base,
            "format": requested_format,
            "version": version,
            "content": f"✅ {requested_format.upper()} 형식으로 파일이 준비되었습니다.\n파일을 다운로드하거나 수정을 요청해주세요."
        }

    async def execute_actions(
        self,
        session_id: str,
        actions: list,
        report_store: dict
    ) -> dict:
        """
        actions 배열을 순서대로 실행.
        개별 action 실패 시에도 다음 action을 계속 실행.
        State 전환은 하지 않음 (handle()에서 처리).

        Args:
            session_id: 세션 ID
            actions: 실행할 action 목록
            report_store: 보고서 저장소

        Returns:
            {
                "final_intent": "마지막으로 성공한 action의 type",
                "messages": [WebSocket 메시지 목록],
                "success": bool
            }
        """
        messages = []
        context = self.session_manager.get_context(session_id)
        report_id = context.get("report_id")

        # action 실행 결과 추적
        action_results = []
        revise_failed = False
        original_report_data = None
        last_successful_action = None

        print(f"[CompletedHandler] actions 배열 순차 실행 시작: {len(actions)}개", file=sys.stderr)

        # new_report action 우선 처리
        has_new_report = any(a.get("type") == "new_report" for a in actions)
        if has_new_report:
            # new_report action에서 슬롯 추출
            new_report_action = next(a for a in actions if a.get("type") == "new_report")
            carried_slots = new_report_action.get("slots", {})

            print(f"[CompletedHandler] new_report action 감지 - 세션 초기화 및 COLLECTING 전환 (슬롯: {list(carried_slots.keys())})", file=sys.stderr)

            # 세션 초기화
            self.session_manager.reset_session(session_id)

            # COLLECTING으로 State 전환
            self.session_manager.update_state(session_id, ConversationState.COLLECTING)

            # 추출된 슬롯이 있으면 새 세션에 적용
            if carried_slots:
                apply_slots_to_session(self.session_manager, session_id, carried_slots, caller="CompletedHandler")
                print(f"[CompletedHandler] new_report 슬롯 적용 완료: {list(carried_slots.keys())}", file=sys.stderr)

            # 슬롯이 없으면 안내 메시지
            if not carried_slots:
                messages.append({
                    "type": "message",
                    "role": "assistant",
                    "content": "새 보고서를 시작합니다. 어떤 보고서를 만들어드릴까요?"
                })

            print(f"[CompletedHandler] new_report 처리 완료 - 이후 actions 실행 중단", file=sys.stderr)

            return {
                "final_intent": "new_report",
                "messages": messages,
                "success": True,
                "carried_slots": carried_slots
            }

        for idx, action in enumerate(actions):
            action_type = action.get("type")
            print(f"[CompletedHandler] Action {idx+1}/{len(actions)}: {action_type}", file=sys.stderr)

            result = {
                "type": action_type,
                "success": False,
                "error": None,
                "messages": []
            }

            try:
                if action_type == "revise":
                    # 보고서 수정 실행
                    if report_id and report_id in report_store:
                        original_report_data = report_store[report_id].copy()

                    instruction = action.get("instruction", "")
                    result["messages"] = await self.edit_handler.execute_revise(session_id, instruction, report_store)
                    result["success"] = True
                    last_successful_action = action_type

                    # revise 후 report_id가 변경되었을 수 있으므로 업데이트
                    context = self.session_manager.get_context(session_id)
                    report_id = context.get("report_id")

                    print(f"[CompletedHandler] revise 성공", file=sys.stderr)

                elif action_type == "download":
                    # 다운로드 실행
                    requested_format = action.get("format")

                    if requested_format and requested_format in ["md", "docx", "xlsx", "pdf"]:
                        # revise 실패 시 원본 데이터로 다운로드
                        if revise_failed and original_report_data:
                            print(f"[CompletedHandler] revise 실패로 원본 데이터로 다운로드 진행", file=sys.stderr)
                            temp_report_id = report_id or context.get("report_id")
                            if temp_report_id:
                                report_store[temp_report_id] = original_report_data

                            result["messages"].append({
                                "type": "message",
                                "role": "assistant",
                                "content": "수정에 실패하여 원본 버전으로 다운로드합니다."
                            })

                        # 형식이 명시된 경우 즉시 다운로드
                        file_ready_msg = await self.handle_download(
                            session_id, report_id, requested_format, report_store
                        )
                        result["messages"].append(file_ready_msg)
                        result["success"] = True
                        last_successful_action = action_type

                        print(f"[CompletedHandler] download 성공: {requested_format}", file=sys.stderr)
                    else:
                        # 형식이 없으면 FORMAT_SELECTION으로 전환 필요
                        result["messages"].append({
                            "type": "format_selection",
                            "content": "어떤 형식으로 받으시겠습니까?",
                            "options": [
                                {"label": "마크다운 (.md)", "value": "md"},
                                {"label": "워드 (.docx)", "value": "docx"},
                                {"label": "엑셀 (.xlsx)", "value": "xlsx"},
                                {"label": "PDF (.pdf)", "value": "pdf"}
                            ]
                        })
                        result["success"] = True
                        last_successful_action = "select_format"

                elif action_type == "filename_change":
                    # 파일명 변경
                    new_filename = action.get("filename", "")
                    if new_filename and report_id and report_id in report_store:
                        new_filename = strip_extension(new_filename)

                        report_store[report_id]["filename"] = new_filename

                        result["messages"].append({
                            "type": "message",
                            "role": "assistant",
                            "content": f"파일명이 '{new_filename}'으로 변경되었습니다."
                        })
                        result["success"] = True
                        last_successful_action = action_type

                        print(f"[CompletedHandler] filename_change 성공: {new_filename}", file=sys.stderr)
                    else:
                        raise ValueError("파일명 변경에 필요한 정보가 부족합니다.")

                elif action_type in ("content_revision", "edit"):
                    # 보고서 수정 통합 처리
                    edit_result = await self.edit_handler.handle_edit_action(
                        session_id, action, report_store, context, report_id,
                    )
                    result["messages"].extend(edit_result["messages"])
                    result["success"] = edit_result["success"]
                    last_successful_action = edit_result["last_action"]

                    # edit 후 new_report_id로 갱신
                    if edit_result.get("new_report_id"):
                        report_id = edit_result["new_report_id"]
                        result["new_report_id"] = report_id
                        result["version"] = edit_result.get("version", 1)
                        context = self.session_manager.get_context(session_id)

                    print(f"[CompletedHandler] {action_type} 성공", file=sys.stderr)

                elif action_type == "template_change":
                    # 템플릿 변경
                    new_template = action.get("template_id", "")
                    if new_template:
                        context["selected_template_id"] = new_template
                        self.session_manager.update_context(session_id, "selected_template_id", new_template)

                        result["messages"].append({
                            "type": "message",
                            "role": "assistant",
                            "content": f"템플릿이 '{new_template}'으로 변경되었습니다."
                        })
                        result["success"] = True
                        last_successful_action = action_type

                        print(f"[CompletedHandler] template_change 성공: {new_template}", file=sys.stderr)
                    else:
                        raise ValueError("변경할 템플릿이 지정되지 않았습니다.")

                elif action_type in ["new_report", "done"]:
                    result["success"] = True
                    last_successful_action = action_type

            except Exception as e:
                error_msg = str(e)
                result["success"] = False
                result["error"] = error_msg

                print(f"[CompletedHandler] Action {action_type} 실패: {error_msg}", file=sys.stderr)

                if action_type == "revise":
                    revise_failed = True
                    result["messages"].append({
                        "type": "message",
                        "role": "assistant",
                        "content": f"보고서 수정 중 오류가 발생했습니다: {error_msg}"
                    })
                elif action_type == "download":
                    result["messages"].append({
                        "type": "message",
                        "role": "assistant",
                        "content": f"다운로드 중 오류가 발생했습니다: {error_msg}\n다시 시도하시겠습니까?"
                    })
                elif action_type == "template_change":
                    result["messages"].append({
                        "type": "message",
                        "role": "assistant",
                        "content": f"템플릿 변경 중 오류가 발생했습니다: {error_msg}\n기존 템플릿을 유지합니다."
                    })
                else:
                    result["messages"].append({
                        "type": "message",
                        "role": "assistant",
                        "content": f"{action_type} 실행 중 오류가 발생했습니다: {error_msg}"
                    })

            # 결과 저장 및 메시지 추가
            action_results.append(result)
            messages.extend(result["messages"])

        # 부분 성공 처리
        success_count = sum(1 for r in action_results if r["success"])
        total_count = len(action_results)

        if success_count < total_count:
            failed_actions = [r["type"] for r in action_results if not r["success"]]
            print(f"[CompletedHandler] 일부 action 실패: {failed_actions}", file=sys.stderr)

            if success_count > 0:
                messages.append({
                    "type": "message",
                    "role": "assistant",
                    "content": f"일부 작업이 완료되었습니다. ({success_count}/{total_count} 성공)\n실패한 작업: {', '.join(failed_actions)}"
                })
        else:
            print(f"[CompletedHandler] 모든 action 성공", file=sys.stderr)

        # 마지막에 file_ready 카드 한 번만 전송
        has_download_action = any(r["type"] == "download" and r["success"] for r in action_results)
        has_revise_action = any(r["type"] == "revise" and r["success"] for r in action_results)

        if not has_download_action and not has_revise_action and report_id and report_id in report_store:
            print(f"[CompletedHandler] download action 없음, file_ready 카드 생성", file=sys.stderr)

            filename_base = strip_extension(report_store[report_id].get("filename", "report"))

            # format 우선순위: 세션 selected_format > report_store format > 기본값
            selected_format = (
                context.get("selected_format")
                or report_store[report_id].get("format")
                or "md"
            )

            # version 정보 (edit action에서 전파된 경우)
            version = report_store[report_id].get("version", 1)

            messages.append({
                "type": "file_ready",
                "report_id": report_id,
                "suggested_filename": filename_base,
                "format": selected_format,
                "version": version,
                "content": f"✅ {selected_format.upper()} 형식으로 파일이 준비되었습니다."
            })

            print(f"[CompletedHandler] file_ready 카드 추가 완료 (report_id: {report_id}, version: v{version})", file=sys.stderr)

        print(f"[CompletedHandler] actions 배열 실행 완료: {len(messages)}개 메시지 생성", file=sys.stderr)
        print(f"[CompletedHandler] 마지막 성공 action: {last_successful_action}", file=sys.stderr)

        return {
            "final_intent": last_successful_action,
            "messages": messages,
            "success": success_count > 0
        }
