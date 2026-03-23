"""
EditHandler - 보고서 수정(Edit) 관련 로직

Orchestrator에서 분리된 보고서 수정, 후처리, 저장 관련 메서드.
"""
import sys
import json
import uuid
import copy
from datetime import datetime

from ..state import GeneratedReportState
from ..utils import (
    apply_remove_types,
    flatten_length_config,
    clean_custom_config,
    build_revision_prompt,
)


class EditHandler:
    """
    보고서 수정 관련 메서드를 담당합니다.

    handle_edit_action, save_edit_result, execute_revise,
    process_visualization_changes 을 포함합니다.
    """

    def __init__(self, session_manager, mcp_client, edit_analyzer):
        """
        Args:
            session_manager: SessionManager 인스턴스
            mcp_client: MCP 클라이언트 (Tool 호출용)
            edit_analyzer: EditAnalyzer 인스턴스
        """
        self.session_manager = session_manager
        self.mcp_client = mcp_client
        self.edit_analyzer = edit_analyzer

    async def process_visualization_changes(
        self,
        session_id: str,
        report_data: dict,
        special_instructions: dict,
        llm_provider: str,
        collected_data: str
    ) -> dict:
        """
        시각화 요소 추가/제거를 후처리로 처리 (LLM 재생성 없이).
        """
        try:
            modified_report = copy.deepcopy(report_data)

            # 1. remove_types 처리
            apply_remove_types(modified_report, special_instructions)

            # 2. add_types 처리
            add_types = special_instructions.get("add_types", [])
            if add_types:
                print(f"[EditHandler] 시각화 요소 추가: {add_types}", file=sys.stderr)

                for add_item in add_types:
                    add_type = add_item.get("type")
                    section_name = add_item.get("section")

                    if add_type == "image":
                        print(f"[EditHandler] 이미지 추가 요청은 reporter.py에 위임: {section_name}", file=sys.stderr)
                        continue

                    target_section = None
                    if section_name:
                        for section in modified_report.get("sections", []):
                            section_title = section.get("title") or section.get("heading") or section.get("name", "")
                            if section_name in section_title or section_title in section_name:
                                target_section = section
                                break

                    if not target_section and modified_report.get("sections"):
                        target_section = modified_report["sections"][0]

                    if target_section:
                        if add_type == "chart":
                            if "charts" not in target_section:
                                target_section["charts"] = []
                            chart_data = {
                                "id": f"chart_{len(target_section['charts']) + 1}",
                                "type": "bar",
                                "title": f"{section_name} 차트" if section_name else "데이터 차트",
                                "data": [],
                                "description": "데이터 시각화"
                            }
                            target_section["charts"].append(chart_data)
                            if "elements" not in target_section:
                                target_section["elements"] = []
                            target_section["elements"].append({
                                "type": "chart",
                                "index": len(target_section["charts"]) - 1
                            })
                            print(f"[EditHandler] 차트 추가: {section_name}", file=sys.stderr)

                        elif add_type == "table":
                            if "tables" not in target_section:
                                target_section["tables"] = []
                            table_data = {
                                "id": f"table_{len(target_section['tables']) + 1}",
                                "title": f"{section_name} 표" if section_name else "데이터 표",
                                "headers": ["항목", "값"],
                                "rows": [],
                                "description": "데이터 요약"
                            }
                            target_section["tables"].append(table_data)
                            if "elements" not in target_section:
                                target_section["elements"] = []
                            target_section["elements"].append({
                                "type": "table",
                                "index": len(target_section["tables"]) - 1
                            })
                            print(f"[EditHandler] 표 추가: {section_name}", file=sys.stderr)

            return modified_report

        except Exception as e:
            print(f"[EditHandler] 시각화 후처리 실패: {str(e)}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            raise Exception(f"시각화 후처리 중 오류 발생: {str(e)}")

    def save_edit_result(
        self,
        session_id: str,
        report_id: str,
        report_store: dict,
        report_json: dict,
        existing_title: str,
        current_report=None,
    ) -> dict:
        """
        수정된 보고서를 session과 report_store에 새 버전으로 저장합니다.

        Returns:
            {"new_report_id": str, "version": int}
        """
        new_title = report_json.get("title", existing_title)
        new_report_id = str(uuid.uuid4())
        version = (current_report.version + 1) if current_report else 1

        old_entry = report_store.get(report_id, {})
        report_store[new_report_id] = {
            "report_data": report_json,
            "filename": old_entry.get("filename", "report"),
            "title": new_title,
            "format": old_entry.get("format", "md"),
            "version": version,
            "created_at": datetime.now().isoformat(),
        }

        context = self.session_manager.get_context(session_id)
        context["report_id"] = new_report_id
        context["current_report_id"] = new_report_id

        if current_report:
            new_report = GeneratedReportState(
                report_id=new_report_id,
                title=new_title,
                report_data=report_json,
                format=current_report.format,
                filename=current_report.filename,
                version=version,
                template_id=current_report.template_id,
            )
            self.session_manager.add_generated_report(session_id, new_report)
            print(f"[EditHandler] _save_edit_result - 새 버전 저장: v{version}, new_report_id: {new_report_id}", file=sys.stderr)

        return {"new_report_id": new_report_id, "version": version}

    async def _regenerate_report(
        self,
        revision_prompt: str,
        existing_title: str,
        template_id: str,
        report_type: str,
        llm_provider: str,
        accumulated_special: dict,
        custom_config: dict = None,
    ) -> dict:
        """
        LLM 전체 재생성 공통 로직.

        Args:
            revision_prompt: 수정용 프롬프트
            existing_title: 기존 보고서 제목
            template_id: 템플릿 ID
            report_type: 보고서 유형
            llm_provider: LLM 프로바이더
            accumulated_special: 누적된 특수 지시사항
            custom_config: 커스텀 설정 (없으면 None)

        Returns:
            {"report_json": dict} — 성공 시 파싱된 보고서 JSON

        Raises:
            Exception: 생성 실패 또는 파싱 실패 시
        """
        report_params = {
            "data": revision_prompt,
            "title": existing_title,
            "template_id": template_id,
            "report_type": report_type,
            "llm_provider": llm_provider,
        }
        if custom_config:
            report_params["custom_config"] = custom_config

        report_result = await self.mcp_client.call_tool("generate_report", report_params)

        if not report_result or (isinstance(report_result, str) and not report_result.strip()):
            raise ValueError("generate_report가 빈 응답을 반환했습니다")

        report_data = json.loads(report_result)

        if report_data.get("status") != "success":
            raise Exception(report_data.get("message", "보고서 재생성 실패"))

        report_json = report_data.get("report", {})

        if not report_json or not isinstance(report_json, dict):
            raise Exception("보고서 데이터가 올바르지 않습니다")

        if "title" not in report_json:
            report_json["title"] = existing_title

        apply_remove_types(report_json, accumulated_special)

        return {"report_json": report_json}

    async def _run_regeneration(
        self,
        session_id: str,
        instruction: str,
        existing_report: dict,
        existing_title: str,
        template_id: str,
        report_id: str,
        report_store: dict,
        accumulated_special: dict,
        current_report=None,
        custom_config: dict = None,
    ) -> dict:
        """
        build_revision_prompt → _regenerate_report → save_edit_result 공통 흐름.

        handle_edit_action(TYPE1)과 execute_revise()에서 공통으로 사용합니다.

        Args:
            session_id: 세션 ID
            instruction: 사용자 수정 지시사항
            existing_report: 기존 보고서 데이터
            existing_title: 기존 보고서 제목
            template_id: 템플릿 ID
            report_id: 기존 보고서 ID (report_store 키)
            report_store: 보고서 저장소
            accumulated_special: 누적된 특수 지시사항
            current_report: GeneratedReportState (없으면 None)
            custom_config: 정리된 custom_config (없으면 None)

        Returns:
            {"report_json": dict, "new_report_id": str, "version": int}

        Raises:
            Exception: 재생성 또는 저장 실패 시
        """
        context = self.session_manager.get_context(session_id)
        collected_data = context.get("collected_data", "")
        llm_provider = context.get("llm_provider", "anthropic")
        report_type = context.get("report_type", "analytical")

        revision_prompt = build_revision_prompt(
            instruction=instruction,
            existing_report=existing_report,
            collected_data=collected_data,
            accumulated_special=accumulated_special,
        )

        result = await self._regenerate_report(
            revision_prompt=revision_prompt,
            existing_title=existing_title,
            template_id=template_id,
            report_type=report_type,
            llm_provider=llm_provider,
            accumulated_special=accumulated_special,
            custom_config=custom_config,
        )
        report_json = result["report_json"]

        save_result = self.save_edit_result(
            session_id, report_id, report_store,
            report_json, existing_title, current_report,
        )

        print(f"[EditHandler] _run_regeneration 완료 - new_report_id: {save_result['new_report_id']}", file=sys.stderr)

        return {
            "report_json": report_json,
            "new_report_id": save_result["new_report_id"],
            "version": save_result["version"],
        }

    async def handle_edit_action(
        self,
        session_id: str,
        action: dict,
        report_store: dict,
        context: dict,
        report_id: str,
    ) -> dict:
        """
        보고서 수정 action 통합 처리 (edit / content_revision 공통).

        처리 흐름:
        1. special_instructions / visualization_changes 누적
        2. LLM 기반 수정 유형 분류 (TYPE1/TYPE2/TYPE3)
        3. TYPE3 → 후처리 (LLM 스킵)
        4. TYPE2 → 대상 섹션만 LLM 재생성
        5. TYPE1 → 전체 LLM 재생성 (_run_regeneration)
        """
        messages: list = []
        action_type = action.get("type", "edit")

        # --- 1. instruction 추출 ---
        instruction = action.get("instruction", "")
        if not instruction:
            raise ValueError("수정 지시사항이 없습니다.")

        print(f"[EditHandler] handle_edit_action - instruction: {instruction[:100]}...", file=sys.stderr)

        # --- 2. special_instructions / visualization_changes 누적 ---
        special_instructions = (
            action.get("visualization_changes")
            or action.get("slots", {}).get("visualization_changes")
            or action.get("special_instructions")
            or {}
        )
        if not isinstance(special_instructions, dict):
            special_instructions = {}

        if special_instructions:
            self.session_manager.update_visualization_settings(session_id, special_instructions)
            print(f"[EditHandler] handle_edit_action - visualization_settings 업데이트: {special_instructions}", file=sys.stderr)

        # --- 3. 현재 보고서 가져오기 ---
        current_report = self.session_manager.get_current_report(session_id)

        if current_report:
            existing_report = current_report.report_data
            existing_title = current_report.title
            template_id = current_report.template_id or context.get("selected_template_id", "default")
        elif report_id and report_id in report_store:
            existing_report = report_store[report_id]["report_data"]
            existing_title = report_store[report_id]["title"]
            template_id = context.get("selected_template_id", "default")
        else:
            raise ValueError("수정할 보고서를 찾을 수 없습니다.")

        print(f"[EditHandler] handle_edit_action - template_id: {template_id}", file=sys.stderr)

        # --- 4. 공통 변수 준비 ---
        viz_settings = self.session_manager.get_visualization_settings(session_id)
        accumulated_special = viz_settings.to_legacy_accumulated()

        add_types = accumulated_special.get("add_types", [])
        if add_types and existing_report:
            sections = existing_report.get("sections", [])
            if sections:
                last_section_name = (
                    sections[-1].get("heading")
                    or sections[-1].get("title")
                    or sections[-1].get("name", "")
                )
                for item in add_types:
                    if isinstance(item, dict) and item.get("section") is None and last_section_name:
                        item["section"] = last_section_name
                        print(f"[EditHandler] add_types section null → 마지막 섹션으로 대체: {last_section_name}", file=sys.stderr)

        llm_provider = context.get("llm_provider", "anthropic")
        collected_data = context.get("collected_data", "")

        print(f"[EditHandler] handle_edit_action - viz_settings: {viz_settings.to_dict()}", file=sys.stderr)

        messages.append({
            "type": "loading",
            "message": "보고서를 수정하고 있습니다..."
        })

        # --- 5. LLM 기반 수정 유형 분류 ---
        current_custom_config = context.get("custom_config") if context else None

        classification = await self.edit_analyzer.classify_edit_type(
            session_id=session_id,
            instruction=instruction,
            visualization_changes=accumulated_special,
            custom_config=current_custom_config,
            existing_report=existing_report,
        )

        edit_type = classification["edit_type"]
        target_sections = classification.get("target_sections", [])

        print(
            f"[EditHandler] handle_edit_action - 수정 유형: {edit_type}, "
            f"근거: {classification.get('reason', '')}, "
            f"대상 섹션: {target_sections}",
            file=sys.stderr,
        )

        # --- 6. TYPE3: 후처리 (LLM 스킵) ---
        if edit_type == "TYPE3":
            try:
                modified_report = await self.process_visualization_changes(
                    session_id, existing_report, accumulated_special,
                    llm_provider, collected_data,
                )
                save_result = self.save_edit_result(
                    session_id, report_id, report_store,
                    modified_report, existing_title, current_report,
                )
                print(f"[EditHandler] handle_edit_action - TYPE3 후처리 완료", file=sys.stderr)
                return {
                    "success": True, "messages": messages, "last_action": action_type,
                    "new_report_id": save_result["new_report_id"],
                    "version": save_result["version"],
                }
            except Exception as e:
                print(f"[EditHandler] handle_edit_action - TYPE3 후처리 실패: {e}, TYPE1 전체 재생성으로 폴백", file=sys.stderr)
                edit_type = "TYPE1"

        # --- 7. TYPE4: 이미지 추가만 (경량 처리) ---
        if edit_type == "TYPE4":
            try:
                modified_report = copy.deepcopy(existing_report)

                # add_types에서 image 타입만 추출
                image_add_types = [
                    item for item in add_types
                    if isinstance(item, dict) and item.get("type") == "image"
                ]

                if not image_add_types:
                    print(f"[EditHandler] TYPE4이지만 image add_types 없음, TYPE1로 폴백", file=sys.stderr)
                    edit_type = "TYPE1"
                else:
                    for add_item in image_add_types:
                        section_name = add_item.get("section")

                        # 대상 섹션 찾기
                        target_section = None
                        if section_name:
                            for section in modified_report.get("sections", []):
                                section_title = (
                                    section.get("title")
                                    or section.get("heading")
                                    or section.get("name", "")
                                )
                                if section_name in section_title or section_title in section_name:
                                    target_section = section
                                    break

                        if not target_section and modified_report.get("sections"):
                            target_section = modified_report["sections"][-1]
                            section_name = (
                                target_section.get("title")
                                or target_section.get("heading")
                                or target_section.get("name", "")
                            )

                        if not target_section:
                            print(f"[EditHandler] TYPE4 - 대상 섹션 없음, 건너뜀", file=sys.stderr)
                            continue

                        # 섹션 content 추출
                        section_heading = (
                            target_section.get("heading")
                            or target_section.get("title")
                            or target_section.get("name", "")
                        )
                        section_content = target_section.get("content", "")

                        # 경량 LLM 호출로 이미지 프롬프트 생성
                        prompt_result = await self.edit_analyzer.generate_image_prompt(
                            session_id=session_id,
                            section_heading=section_heading,
                            section_content=section_content,
                        )
                        image_prompt = prompt_result.get("prompt", "")

                        if not image_prompt:
                            print(f"[EditHandler] TYPE4 - 이미지 프롬프트 생성 실패: {section_heading}", file=sys.stderr)
                            continue

                        print(f"[EditHandler] TYPE4 - 이미지 프롬프트: {image_prompt[:100]}...", file=sys.stderr)

                        # MCP Tool로 이미지 생성
                        generate_result = await self.mcp_client.call_tool(
                            "generate_image",
                            {"prompt": image_prompt, "section": section_name},
                        )

                        # 결과 파싱
                        image_data = json.loads(generate_result) if isinstance(generate_result, str) else generate_result
                        image_url = image_data.get("url")

                        if not image_url:
                            error_msg = image_data.get("error", "알 수 없는 오류")
                            print(f"[EditHandler] TYPE4 - 이미지 생성 실패: {error_msg}", file=sys.stderr)
                            continue

                        print(f"[EditHandler] TYPE4 - 이미지 생성 성공: {image_url[:80]}...", file=sys.stderr)

                        # 섹션 images 배열에 추가
                        if "images" not in target_section:
                            target_section["images"] = []
                        img_index = len(target_section["images"])
                        target_section["images"].append({
                            "url": image_url,
                            "caption": add_item.get("caption", f"{section_heading} 이미지"),
                            "prompt": image_prompt,
                        })

                        # 섹션 elements에 이미지 참조 추가
                        if "elements" not in target_section:
                            target_section["elements"] = []
                        target_section["elements"].append({
                            "type": "image",
                            "url": image_url,
                            "index": img_index,
                        })

                        # artifacts 배열에도 추가
                        if "artifacts" not in modified_report:
                            modified_report["artifacts"] = []
                        modified_report["artifacts"].append({
                            "type": "image",
                            "section": section_heading,
                            "url": image_url,
                            "prompt": image_prompt,
                            "caption": add_item.get("caption", f"{section_heading} 이미지"),
                        })

                    # 저장
                    save_result = self.save_edit_result(
                        session_id, report_id, report_store,
                        modified_report, existing_title, current_report,
                    )
                    print(f"[EditHandler] handle_edit_action - TYPE4 이미지 추가 완료", file=sys.stderr)
                    return {
                        "success": True, "messages": messages, "last_action": action_type,
                        "new_report_id": save_result["new_report_id"],
                        "version": save_result["version"],
                    }

            except Exception as e:
                print(f"[EditHandler] handle_edit_action - TYPE4 처리 실패: {e}, TYPE1 전체 재생성으로 폴백", file=sys.stderr)
                edit_type = "TYPE1"

        # --- 8. TYPE2: 부분 재생성 ---
        if edit_type == "TYPE2" and target_sections:
            try:
                modified_report = await self.edit_analyzer.partial_regenerate(
                    session_id=session_id,
                    existing_report=existing_report,
                    instruction=instruction,
                    target_sections=target_sections,
                    collected_data=collected_data,
                    accumulated_special=accumulated_special,
                )

                apply_remove_types(modified_report, accumulated_special)

                save_result = self.save_edit_result(
                    session_id, report_id, report_store,
                    modified_report, existing_title, current_report,
                )
                print(f"[EditHandler] handle_edit_action - TYPE2 부분 재생성 완료", file=sys.stderr)
                return {
                    "success": True, "messages": messages, "last_action": action_type,
                    "new_report_id": save_result["new_report_id"],
                    "version": save_result["version"],
                }
            except Exception as e:
                print(f"[EditHandler] handle_edit_action - TYPE2 부분 재생성 실패: {e}, TYPE1 전체 재생성으로 폴백", file=sys.stderr)
                edit_type = "TYPE1"

        # --- 9. TYPE1: 전체 재생성 ---
        request = self.session_manager.get_request(session_id)
        request_custom_config = request.custom_config if request else None
        action_custom_config = action.get("custom_config")

        custom_config_for_revision = {
            "special_instructions": accumulated_special,
            "base_template": template_id,
        }

        _LENGTH_FIELDS = ("style", "max_chars", "paragraphs_per_section", "section_lengths")

        if request_custom_config and isinstance(request_custom_config, dict):
            merged = request_custom_config.copy()
            flatten_length_config(merged)
            for field in _LENGTH_FIELDS:
                if field in merged and merged[field] is not None:
                    custom_config_for_revision[field] = merged[field]
                    print(f"[EditHandler] handle_edit_action - {field} 병합 (request): {merged[field]}", file=sys.stderr)

        if action_custom_config and isinstance(action_custom_config, dict):
            action_merged = action_custom_config.copy()
            flatten_length_config(action_merged)
            for field in _LENGTH_FIELDS:
                if field in action_merged and action_merged[field] is not None:
                    custom_config_for_revision[field] = action_merged[field]
                    print(f"[EditHandler] handle_edit_action - {field} 병합 (action, 우선): {action_merged[field]}", file=sys.stderr)

            if request:
                updated_config = (request_custom_config or {}).copy()
                updated_config.update(action_custom_config)
                self.session_manager.update_slot(session_id, "custom_config", updated_config)
                print(f"[EditHandler] handle_edit_action - request.custom_config 업데이트 완료", file=sys.stderr)

        cleaned_custom_config = clean_custom_config(
            custom_config_for_revision, current_template_id=template_id,
        )

        print(f"[EditHandler] handle_edit_action - 보고서 재생성 시작", file=sys.stderr)

        try:
            regen_result = await self._run_regeneration(
                session_id=session_id,
                instruction=instruction,
                existing_report=existing_report,
                existing_title=existing_title,
                template_id=template_id,
                report_id=report_id,
                report_store=report_store,
                accumulated_special=accumulated_special,
                current_report=current_report,
                custom_config=cleaned_custom_config,
            )

            print(f"[EditHandler] handle_edit_action - 보고서 재생성 완료", file=sys.stderr)
            return {
                "success": True, "messages": messages, "last_action": action_type,
                "new_report_id": regen_result["new_report_id"],
                "version": regen_result["version"],
            }

        except Exception as e:
            print(f"[EditHandler] handle_edit_action - 보고서 재생성 실패: {e}", file=sys.stderr)
            messages.append({
                "type": "error",
                "content": f"❌ 보고서 수정 중 오류가 발생했습니다: {str(e)}"
            })
            raise

    async def execute_revise(
        self,
        session_id: str,
        instruction: str,
        report_store: dict
    ) -> list:
        """
        보고서 수정 실행 (revise action 전용).

        _run_regeneration()을 사용하여 재생성 + 저장을 일관되게 처리합니다.

        Returns:
            WebSocket 메시지 목록
        """
        messages = []
        context = self.session_manager.get_context(session_id)

        report_id = context.get("report_id")
        if not report_id or report_id not in report_store:
            messages.append({
                "type": "error",
                "content": "❌ 수정할 보고서를 찾을 수 없습니다."
            })
            return messages

        existing_report = report_store[report_id]["report_data"]
        existing_title = report_store[report_id]["title"]

        messages.append({
            "type": "status",
            "content": "🔄 보고서 수정 중..."
        })

        current_report = self.session_manager.get_current_report(session_id)
        if current_report and current_report.template_id:
            template_id = current_report.template_id
            print(f"[EditHandler] execute_revise - 현재 보고서의 template_id 사용: {template_id}", file=sys.stderr)
        else:
            template_id = context.get("selected_template_id", "default")
            print(f"[EditHandler] execute_revise - context에서 template_id 조회: {template_id}", file=sys.stderr)

        viz_settings = self.session_manager.get_visualization_settings(session_id)
        accumulated_special = viz_settings.to_legacy_accumulated()

        try:
            regen_result = await self._run_regeneration(
                session_id=session_id,
                instruction=instruction,
                existing_report=existing_report,
                existing_title=existing_title,
                template_id=template_id,
                report_id=report_id,
                report_store=report_store,
                accumulated_special=accumulated_special,
                current_report=current_report,
            )

            new_report_id = regen_result["new_report_id"]
            revised_version = regen_result["version"]

            print(f"[EditHandler] execute_revise 완료 - new_report_id: {new_report_id}", file=sys.stderr)

            revised_format = context.get("selected_format") or report_store.get(new_report_id, {}).get("format") or "md"
            revised_filename = report_store.get(new_report_id, {}).get("filename", "report")

            messages.append({
                "type": "report_revised",
                "report_id": new_report_id,
                "content": "✅ 보고서가 수정되었습니다.",
                "format": revised_format,
                "suggested_filename": revised_filename,
            })

            messages.append({
                "type": "file_ready",
                "report_id": new_report_id,
                "suggested_filename": revised_filename,
                "format": revised_format,
                "version": revised_version,
                "content": f"✅ {revised_format.upper()} 형식으로 파일이 준비되었습니다."
            })

        except Exception as e:
            print(f"[EditHandler] execute_revise 실패: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc(file=sys.stderr)
            messages.append({
                "type": "error",
                "content": f"❌ 보고서 수정 중 오류가 발생했습니다: {str(e)}"
            })

        return messages
