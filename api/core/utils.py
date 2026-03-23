"""
순수 유틸리티 함수 모음.

인스턴스 속성 없이 파라미터만으로 동작하는 함수들.
여러 핸들러/모듈에서 공통으로 사용됩니다.
"""
import sys
import re
import json
from datetime import datetime


# ════════════════════════════════════════════
# 보고서 JSON 후처리
# ════════════════════════════════════════════

def apply_remove_types(report_json: dict, accumulated_special: dict) -> None:
    """
    누적된 remove_types를 보고서 JSON에 적용합니다 (in-place).

    각 remove_item은 문자열 또는 dict 형태를 지원합니다.
    - 문자열: 해당 타입 전체 제거
    - dict: type, target, mode, sections, titles 키 지원
    """
    remove_types = accumulated_special.get("remove_types", [])
    if not remove_types:
        return

    TYPE_ARRAY_MAP = {
        "chart": "charts",
        "image": "images",
        "table": "tables",
        "text": "texts",
        "list": "lists",
    }

    def _remove_type_from_node(node: dict, remove_type: str) -> None:
        array_key = TYPE_ARRAY_MAP.get(remove_type)
        if array_key and array_key in node:
            node[array_key] = []
        if "elements" in node:
            node["elements"] = [
                elem for elem in node["elements"]
                if elem.get("type") != remove_type
            ]

    def _remove_by_title_from_node(node: dict, remove_type: str, titles: list) -> None:
        array_key = TYPE_ARRAY_MAP.get(remove_type)
        if not array_key or array_key not in node:
            return

        original_items = node[array_key]
        filtered_items = []
        removed_indices = []

        for idx, item in enumerate(original_items):
            item_title = item.get("title", "")
            if any(t in item_title or item_title in t for t in titles):
                removed_indices.append(idx)
                print(f"[utils] title 일치로 제거: {item_title}", file=sys.stderr)
            else:
                filtered_items.append(item)

        node[array_key] = filtered_items

        if "elements" in node and removed_indices:
            node["elements"] = [
                elem for elem in node["elements"]
                if not (elem.get("type") == remove_type and elem.get("index") in removed_indices)
            ]

    sections = report_json.get("sections", [])

    for remove_item in remove_types:
        if isinstance(remove_item, str):
            _remove_type_from_node(report_json, remove_item)
            for section in sections:
                _remove_type_from_node(section, remove_item)
            continue

        remove_type = remove_item.get("type")
        if not remove_type:
            continue

        target = remove_item.get("target", "section")
        mode = remove_item.get("mode", "all")
        target_sections = remove_item.get("sections", [])
        titles = remove_item.get("titles", [])

        if target == "title" and titles:
            for section in sections:
                _remove_by_title_from_node(section, remove_type, titles)
                section_title = section.get("title") or section.get("heading") or section.get("name", "")
                print(f"[utils] {section_title}에서 {remove_type} title 기준 제거: {titles}", file=sys.stderr)
        else:
            if mode == "all":
                _remove_type_from_node(report_json, remove_type)
                for section in sections:
                    _remove_type_from_node(section, remove_type)
                    section_title = section.get("title") or section.get("heading") or section.get("name", "")
                    print(f"[utils] {section_title}에서 {remove_type} 제거 (전체)", file=sys.stderr)
            elif mode == "exclude":
                for section in sections:
                    section_title = section.get("title") or section.get("heading") or section.get("name", "")
                    if not any(sec in section_title for sec in target_sections):
                        _remove_type_from_node(section, remove_type)
                        print(f"[utils] {section_title}에서 {remove_type} 제거 (제외 모드)", file=sys.stderr)
                    else:
                        print(f"[utils] {section_title}은(는) 제외 대상이므로 {remove_type} 유지", file=sys.stderr)
            elif mode == "include":
                for section in sections:
                    section_title = section.get("title") or section.get("heading") or section.get("name", "")
                    if any(sec in section_title for sec in target_sections):
                        _remove_type_from_node(section, remove_type)
                        print(f"[utils] {section_title}에서 {remove_type} 제거 (포함 모드)", file=sys.stderr)

    print(f"[utils] 후처리 remove_types 적용 완료: {remove_types}", file=sys.stderr)


# ════════════════════════════════════════════
# custom_config 처리
# ════════════════════════════════════════════

def flatten_length_config(custom_config: dict) -> None:
    """
    custom_config 내 length 딕셔너리를 최상위 필드로 평탄화합니다 (in-place).

    length 슬롯은 LLM이 {"style": "...", "max_chars": N, ...} 형태로 생성하며,
    reporter.py는 최상위 필드(style, max_chars 등)를 기대합니다.
    """
    if not custom_config or not isinstance(custom_config, dict):
        return

    length = custom_config.get("length")
    if not isinstance(length, dict):
        return

    length_style = length.get("style")
    if length_style:
        custom_config["style"] = length_style

    if "max_chars" in length:
        custom_config["max_chars"] = length["max_chars"]

    if "paragraphs_per_section" in length:
        custom_config["paragraphs_per_section"] = length["paragraphs_per_section"]

    section_lengths = length.get("section_lengths")
    if isinstance(section_lengths, list) and section_lengths:
        custom_config["section_lengths"] = section_lengths

    del custom_config["length"]
    print(f"[utils] length 슬롯 병합 완료: style={custom_config.get('style')}, max_chars={custom_config.get('max_chars')}, section_lengths={custom_config.get('section_lengths')}", file=sys.stderr)


def clean_custom_config(custom_config: dict, current_template_id: str = None) -> dict:
    """
    custom_config의 None 값을 적절한 기본값으로 치환.

    MCP Tool 스키마에서 string 타입으로 정의된 필드에 None이 들어가면
    validation error가 발생하므로 사전에 정리합니다.
    """
    if not custom_config or not isinstance(custom_config, dict):
        return {}

    cleaned = custom_config.copy()

    if cleaned.get("sections") is None:
        cleaned["sections"] = []
    elif not isinstance(cleaned.get("sections"), list):
        cleaned["sections"] = []

    if cleaned.get("mode") is None:
        cleaned["mode"] = "append"
    elif not isinstance(cleaned.get("mode"), str):
        cleaned["mode"] = "append"

    if cleaned.get("position") is None:
        cleaned["position"] = "end"
    elif not isinstance(cleaned.get("position"), str):
        cleaned["position"] = "end"

    if cleaned.get("style") is None:
        cleaned["style"] = "standard"
    elif not isinstance(cleaned.get("style"), str):
        cleaned["style"] = "standard"

    if cleaned.get("base_template") is None:
        if current_template_id:
            cleaned["base_template"] = current_template_id
            print(f"[utils] base_template을 current_template_id로 설정: {current_template_id}", file=sys.stderr)
        else:
            cleaned["base_template"] = "default"
    elif not isinstance(cleaned.get("base_template"), str):
        if current_template_id:
            cleaned["base_template"] = current_template_id
            print(f"[utils] base_template을 current_template_id로 설정: {current_template_id}", file=sys.stderr)
        else:
            cleaned["base_template"] = "default"

    if cleaned.get("special_instructions") is None:
        cleaned["special_instructions"] = ""
    elif isinstance(cleaned.get("special_instructions"), dict):
        cleaned["special_instructions"] = json.dumps(
            cleaned["special_instructions"], ensure_ascii=False
        )
    elif not isinstance(cleaned.get("special_instructions"), str):
        cleaned["special_instructions"] = str(cleaned["special_instructions"])

    if "section_lengths" in cleaned:
        if not isinstance(cleaned.get("section_lengths"), list):
            cleaned["section_lengths"] = []

    if "max_chars" in cleaned:
        if not isinstance(cleaned.get("max_chars"), (int, float)):
            del cleaned["max_chars"]
        else:
            cleaned["max_chars"] = int(cleaned["max_chars"])

    if "paragraphs_per_section" in cleaned:
        if not isinstance(cleaned.get("paragraphs_per_section"), (int, float)):
            del cleaned["paragraphs_per_section"]
        else:
            cleaned["paragraphs_per_section"] = int(cleaned["paragraphs_per_section"])

    print(f"[utils] custom_config 정리 완료: {cleaned}", file=sys.stderr)
    return cleaned


# ════════════════════════════════════════════
# 프롬프트 구성
# ════════════════════════════════════════════

def build_revision_prompt(
    instruction: str,
    existing_report: dict,
    collected_data: str,
    accumulated_special: dict = None,
) -> str:
    """
    보고서 수정용 프롬프트를 동적으로 구성합니다.

    Args:
        instruction: 사용자 수정 지시사항
        existing_report: 기존 보고서 JSON
        collected_data: 원본 수집 데이터
        accumulated_special: 누적된 특수 지시사항 (없으면 None)

    Returns:
        LLM에 전달할 revision prompt 문자열
    """
    sections: list[str] = []

    # 1) 절대 규칙 (항상 포함)
    sections.append(
        "기존 보고서를 수정해주세요.\n\n"
        "[절대 규칙 - 반드시 준수]\n"
        "1. 기존 보고서의 말투와 문체를 그대로 유지하세요\n"
        "2. 존댓말/반말, 문장 종결 형태(~입니다, ~됩니다, ~것으로 분석됩니다)를 기존 보고서와 동일하게 사용하세요\n"
        "3. 수정 요청에 명시적인 말투 변경 지시(\"반말로\", \"격식체로\" 등)가 있는 경우에만 말투 변경을 허용합니다\n"
        "4. 수정 요청이 없는 섹션: 기존 내용을 한 글자도 바꾸지 말고 그대로 복사하세요\n"
        "5. 수정 요청이 있는 섹션: 기존 텍스트 내용(content, elements의 text)은 그대로 유지하고, 표/차트/이미지만 추가하세요\n"
        "6. \"표 추가\", \"차트 추가\", \"이미지 추가\" 요청: 기존 텍스트를 절대 삭제하지 말고, 해당 요소만 추가하세요\n"
        "7. 섹션을 삭제하거나 내용을 비우는 것은 절대 금지입니다\n"
        "8. 기존 섹션의 content 필드와 elements 배열의 text 타입 요소는 반드시 원본 그대로 보존하세요"
    )

    # 2) 기존 보고서
    sections.append(
        f"기존 보고서:\n{json.dumps(existing_report, ensure_ascii=False, indent=2)}"
    )

    # 3) 사용자 수정 요청
    sections.append(f"사용자 수정 요청:\n{instruction}")

    # 4) 누적된 특수 지시사항 (있을 때만)
    if accumulated_special:
        sections.append(
            f"누적된 특수 지시사항:\n{json.dumps(accumulated_special, ensure_ascii=False, indent=2)}"
        )

    # 5) 원본 데이터
    sections.append(f"원본 데이터:\n{collected_data}")

    # 6) 작업 지침
    work_instructions = [
        "- 사용자가 요청한 부분만 수정하세요",
        "- 요청되지 않은 부분은 그대로 유지하세요",
        "- 데이터에 근거하여 수정하세요",
        "- 동일한 JSON 구조를 유지하세요",
    ]
    if accumulated_special:
        work_instructions.append("- 특수 지시사항(remove_types, add_types 등)을 반영하세요")

    sections.append("작업 지침:\n" + "\n".join(work_instructions))

    # 7) 최종 강조
    sections.append(
        "다시 한번 강조: 기존 텍스트 내용은 절대 삭제하지 마세요. "
        "표/차트/이미지 추가 시 기존 content와 text elements는 그대로 유지한 채로 "
        "tables/charts/images 배열에만 추가하세요."
    )

    return "\n\n".join(sections)


# ════════════════════════════════════════════
# 파일명 / 확장자 처리
# ════════════════════════════════════════════

def strip_extension(filename: str) -> str:
    """
    파일명에서 확장자를 제거합니다.

    Args:
        filename: 파일명 (확장자 포함 가능)

    Returns:
        확장자가 제거된 파일명
    """
    if "." in filename:
        return filename.rsplit(".", 1)[0]
    return filename


def determine_filename(request, report_json: dict, topic: str) -> str:
    """
    파일명 결정 (우선순위 적용).

    우선순위:
    1. 사용자 지정 (request.report_spec["filename"])
    2. LLM 제안 (report_json["suggested_filename"])
    3. 보고서 제목 (report_json["title"])
    4. topic 변환
    5. 날짜 기반 기본값

    Args:
        request: ReportRequestState
        report_json: 생성된 보고서 JSON
        topic: 보고서 주제

    Returns:
        최종 파일명 (확장자 제외)
    """
    # 1. 사용자 지정 확인
    user_filename = request.report_spec.get("filename")
    if user_filename:
        print(f"[utils] 사용자 지정 파일명 사용: {strip_extension(user_filename)}", file=sys.stderr)
        return strip_extension(user_filename)

    # 2. LLM 제안 확인
    llm_filename = report_json.get("suggested_filename")
    if llm_filename:
        print(f"[utils] LLM 제안 파일명 사용: {strip_extension(llm_filename)}", file=sys.stderr)
        return strip_extension(llm_filename)

    # 3. 보고서 제목 사용 (topic보다 우선)
    report_title = report_json.get("title")
    if report_title and report_title != topic:
        safe_title = re.sub(r'[^\w가-힣\s-]', '', report_title)
        safe_title = safe_title.replace(' ', '_').replace('-', '_')
        safe_title = re.sub(r'_+', '_', safe_title).strip('_')
        if safe_title:
            print(f"[utils] 보고서 제목 기반 파일명 사용: {safe_title}", file=sys.stderr)
            return safe_title

    # 4. topic 변환
    if topic and topic != "데이터 분석":
        safe_topic = re.sub(r'[^\w가-힣\s-]', '', topic)
        safe_topic = safe_topic.replace(' ', '_').replace('-', '_')
        safe_topic = re.sub(r'_+', '_', safe_topic).strip('_')
        if safe_topic:
            print(f"[utils] topic 기반 파일명 사용: {safe_topic}", file=sys.stderr)
            return safe_topic

    # 5. 날짜 기반 기본값
    date_str = datetime.now().strftime('%Y%m%d')
    default_filename = f"보고서_{date_str}"
    print(f"[utils] 날짜 기반 기본 파일명 사용: {default_filename}", file=sys.stderr)
    return default_filename


# ════════════════════════════════════════════
# 템플릿 관련
# ════════════════════════════════════════════

def resolve_template_id(request, context: dict) -> str:
    """
    template_id 결정 (우선순위 적용).

    우선순위:
    1. custom_config.base_template
    2. request.template
    3. context.selected_template_id
    4. report_type 기반 fallback
    5. "default"

    Args:
        request: ReportRequestState
        context: 세션 context dict

    Returns:
        결정된 template_id 문자열
    """
    template_id = None

    # 1순위: custom_config.base_template
    if request.custom_config and request.custom_config.get("base_template"):
        template_id = request.custom_config["base_template"]
        print(f"[utils] template_id from custom_config.base_template: {template_id}", file=sys.stderr)

    # 2순위: request.template
    if not template_id and request.template:
        template_id = request.template
        print(f"[utils] template_id from request.template: {template_id}", file=sys.stderr)

    # 3순위: context.selected_template_id (None 방어)
    if not template_id:
        selected = context.get("selected_template_id")
        if selected:
            template_id = selected
            print(f"[utils] template_id from context.selected_template_id: {template_id}", file=sys.stderr)

    # 4순위: report_type 기반 fallback
    if not template_id:
        report_type = context.get("report_type")
        if report_type and report_type != "analytical":
            template_id = report_type
            print(f"[utils] template_id from report_type fallback: {template_id}", file=sys.stderr)

    # 최종 fallback
    if not template_id:
        template_id = "default"
        print(f"[utils] template_id fallback to default", file=sys.stderr)

    return template_id


def should_skip_template_selection(request) -> bool:
    """
    report_type에 따라 템플릿 선택 UI를 건너뛸지 결정.

    document 타입은 LLM이 섹션을 자유 생성하므로 템플릿 선택이 불필요.
    향후 다른 report_type 추가 시 이 함수만 확장하면 됨.

    Args:
        request: ReportRequestState

    Returns:
        True이면 템플릿 선택 건너뜀
    """
    report_type = request.report_spec.get("report_type") if request.report_spec else None
    return report_type == "document"


# ════════════════════════════════════════════
# 시각화 추출
# ════════════════════════════════════════════

def extract_visualizations(report_data: dict) -> list:
    """
    보고서 데이터에서 시각화 목록(차트, 표, 이미지)을 추출합니다.

    Args:
        report_data: 보고서 JSON 데이터

    Returns:
        시각화 목록 (각 항목은 type, title/caption, section 포함)
    """
    visualizations = []

    for section in report_data.get("sections", []):
        section_title = section.get("title") or section.get("heading", "")

        # 차트 목록 추출
        for chart in section.get("charts", []):
            visualizations.append({
                "type": "chart",
                "title": chart.get("title", ""),
                "section": section_title
            })

        # 표 목록 추출
        for table in section.get("tables", []):
            visualizations.append({
                "type": "table",
                "title": table.get("title", ""),
                "section": section_title
            })

        # 이미지 목록 추출
        for image in section.get("images", []):
            visualizations.append({
                "type": "image",
                "caption": image.get("caption", ""),
                "section": section_title
            })

    return visualizations


# ════════════════════════════════════════════
# LLM 응답 파싱
# ════════════════════════════════════════════

def parse_report_result(report_result) -> dict:
    """
    report_result 유효성 검증 및 타입 변환.

    Args:
        report_result: MCP Tool 반환값 (dict, str, None 등)

    Returns:
        파싱된 dict 또는 에러 dict
    """
    print(f"[utils] report_result 타입: {type(report_result)}", file=sys.stderr)

    # 1. None 체크
    if report_result is None:
        error_msg = "generate_report Tool이 None을 반환했습니다"
        print(f"[utils] 에러: {error_msg}", file=sys.stderr)
        return {"status": "error", "message": error_msg, "final_intent": "error"}

    # 2. 빈 문자열 체크
    if isinstance(report_result, str) and not report_result.strip():
        error_msg = "generate_report Tool이 빈 문자열을 반환했습니다"
        print(f"[utils] 에러: {error_msg}", file=sys.stderr)
        return {"status": "error", "message": error_msg, "final_intent": "error"}

    # 3. 타입별 처리
    if isinstance(report_result, dict):
        print(f"[utils] report_result는 이미 dict 타입", file=sys.stderr)
        return report_result
    elif isinstance(report_result, str):
        print(f"[utils] report_result 앞 200자: {report_result[:200]}", file=sys.stderr)
        try:
            return json.loads(report_result)
        except json.JSONDecodeError as e:
            error_msg = f"JSON 파싱 실패: {str(e)}"
            print(f"[utils] 에러: {error_msg}", file=sys.stderr)
            print(f"[utils] report_result 전체 (처음 500자): {report_result[:500]}", file=sys.stderr)
            return {"status": "error", "message": f"보고서 생성 결과 파싱 실패: {str(e)}", "final_intent": "error"}
    else:
        error_msg = f"예상치 못한 report_result 타입: {type(report_result)}"
        print(f"[utils] 에러: {error_msg}", file=sys.stderr)
        print(f"[utils] report_result 값: {str(report_result)[:200]}", file=sys.stderr)
        return {"status": "error", "message": error_msg, "final_intent": "error"}


def parse_edit_type_response(content: str) -> dict:
    """
    수정 유형 분류 LLM 응답을 파싱합니다.

    Args:
        content: LLM 응답 문자열

    Returns:
        {"edit_type": str, "reason": str, "target_sections": list}
    """
    default = {"edit_type": "TYPE1", "reason": "파싱 실패, 안전한 방향으로 전체 재생성", "target_sections": []}

    clean = content.strip()

    # 마크다운 코드블록 제거
    if "```" in clean:
        match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', clean, re.DOTALL)
        if match:
            clean = match.group(1).strip()
        else:
            clean = re.sub(r'```(?:json)?\s*|\s*```', '', clean).strip()

    try:
        parsed = json.loads(clean)
        if isinstance(parsed, dict) and "edit_type" in parsed:
            edit_type = parsed["edit_type"]
            # 유효한 타입인지 검증
            if edit_type not in ("TYPE1", "TYPE2", "TYPE3", "TYPE4"):
                print(f"[utils] 유효하지 않은 edit_type: {edit_type}, TYPE1로 폴백", file=sys.stderr)
                parsed["edit_type"] = "TYPE1"
            parsed.setdefault("reason", "")
            parsed.setdefault("target_sections", [])
            return parsed
    except json.JSONDecodeError:
        pass

    # JSON 블록 추출 시도
    try:
        json_match = re.search(r'\{.*\}', clean, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group(0))
            if isinstance(parsed, dict) and "edit_type" in parsed:
                edit_type = parsed["edit_type"]
                if edit_type not in ("TYPE1", "TYPE2", "TYPE3", "TYPE4"):
                    parsed["edit_type"] = "TYPE1"
                parsed.setdefault("reason", "")
                parsed.setdefault("target_sections", [])
                return parsed
    except (json.JSONDecodeError, AttributeError):
        pass

    print(f"[utils] classify_edit_type 파싱 실패, TYPE1 폴백", file=sys.stderr)
    return default


def parse_section_revision_response(content: str, fallback_section: dict) -> dict:
    """
    섹션 수정 LLM 응답을 파싱합니다.

    Args:
        content: LLM 응답 문자열
        fallback_section: 파싱 실패 시 사용할 기존 섹션

    Returns:
        파싱된 섹션 dict
    """
    clean = content.strip()

    # 마크다운 코드블록 제거
    if "```" in clean:
        match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', clean, re.DOTALL)
        if match:
            clean = match.group(1).strip()
        else:
            clean = re.sub(r'```(?:json)?\s*|\s*```', '', clean).strip()

    _SECTION_DEFAULTS = {
        "heading": "",
        "level": 1,
        "content": "",
        "elements": [],
        "tables": [],
        "charts": [],
        "children": [],
    }

    def _apply_defaults(parsed: dict, fallback: dict) -> dict:
        for key, default_val in _SECTION_DEFAULTS.items():
            parsed.setdefault(key, fallback.get(key, default_val))
        return parsed

    try:
        parsed = json.loads(clean)
        if isinstance(parsed, dict) and ("heading" in parsed or "content" in parsed):
            return _apply_defaults(parsed, fallback_section)
    except json.JSONDecodeError:
        pass

    # JSON 블록 추출 시도
    try:
        json_match = re.search(r'\{.*\}', clean, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group(0))
            if isinstance(parsed, dict):
                return _apply_defaults(parsed, fallback_section)
    except (json.JSONDecodeError, AttributeError):
        pass

    # 파싱 실패 시 기존 섹션 반환
    print(f"[utils] _parse_section_revision_response 파싱 실패, 기존 섹션 유지", file=sys.stderr)
    return fallback_section


# ════════════════════════════════════════════
# 슬롯 → 세션 적용
# ════════════════════════════════════════════


def apply_slots_to_session(session_manager, session_id: str, slots: dict, caller: str = "") -> None:
    """
    추출된 슬롯을 세션에 적용하는 공통 함수.

    기본 슬롯 매핑 로직을 담당합니다:
    - topic/template/format/filename → report_spec
    - data_source → normalize 후 저장
    - report_type → context + report_spec
    - custom_config → slot 저장
    - 기타 → 범용 slot 저장

    Args:
        session_manager: SessionManager 인스턴스
        session_id: 세션 ID
        slots: 적용할 슬롯 딕셔너리
        caller: 로그용 호출자 이름 (예: "CompletedHandler")
    """
    from .pipeline_executor import normalize_data_source

    prefix = f"[{caller}] " if caller else ""

    for slot, value in slots.items():
        if value is None:
            continue

        if slot in ("topic", "template", "format", "filename"):
            session_manager.update_report_spec(session_id, **{slot: value})
        elif slot == "data_source":
            normalized = normalize_data_source(value)
            session_manager.update_slot(session_id, "data_source", normalized)
        elif slot == "report_type":
            session_manager.update_context(session_id, "report_type", value)
            session_manager.update_report_spec(session_id, report_type=value)
        elif slot == "custom_config":
            session_manager.update_slot(session_id, "custom_config", value)
        else:
            session_manager.update_slot(session_id, slot, value)

        print(f"{prefix}apply_slots_to_session: {slot} 적용", file=sys.stderr)
