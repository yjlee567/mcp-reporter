"""
Prompt Builder - 새로운 request state 구조를 LLM 프롬프트로 변환
"""
from typing import List, Dict, Any, Optional


def build_content_requirement_instructions(content_requirements: List) -> str:
    """
    활성 콘텐츠 요구사항을 LLM 지시사항으로 변환
    
    Args:
        content_requirements: ContentRequirement 객체 리스트
    
    Returns:
        LLM 프롬프트에 포함할 지시사항 문자열
    
    Example:
        >>> reqs = [ContentRequirement(type="image", section="결론", params={"count": 2})]
        >>> instructions = build_content_requirement_instructions(reqs)
    """
    if not content_requirements:
        return ""
    
    # status가 "active"인 요구사항만 필터링
    active_reqs = [req for req in content_requirements if getattr(req, 'status', 'active') == 'active']
    
    if not active_reqs:
        return ""
    
    instructions = ["\n\n[콘텐츠 요구사항]"]
    instructions.append("다음 콘텐츠를 보고서에 포함하세요:")
    
    for req in active_reqs:
        req_type = getattr(req, 'type', 'unknown')
        req_section = getattr(req, 'section', None)
        req_params = getattr(req, 'params', {})
        
        # 기본 지시사항 생성
        instruction = _build_single_requirement_instruction(req_type, req_section, req_params)
        instructions.append(f"- {instruction}")
    
    return "\n".join(instructions)


def _build_single_requirement_instruction(
    req_type: str,
    section: Optional[str],
    params: Dict[str, Any]
) -> str:
    """
    단일 콘텐츠 요구사항을 지시사항 문자열로 변환
    
    Args:
        req_type: 콘텐츠 타입 (image, chart, table, etc.)
        section: 섹션 이름 (optional)
        params: 파라미터 딕셔너리
    
    Returns:
        지시사항 문자열
    """
    # 타입별 한국어 이름
    type_names = {
        "image": "이미지",
        "chart": "차트",
        "table": "표",
        "heatmap": "히트맵",
        "diagram": "다이어그램",
        "visualization": "시각화"
    }
    
    type_name = type_names.get(req_type, req_type)
    
    # scope 파라미터 처리 (all_sections)
    scope = params.get("scope")
    if scope == "all_sections":
        # 모든 섹션에 적용
        count = params.get("count", 1)
        count_text = f"{count}개씩 " if count > 1 else "하나씩 "
        instruction = f'모든 섹션에 {type_name}를 {count_text}포함하세요'
        
        # artifacts 배열 생성 지시
        instruction += f'\n  artifacts 배열에 각 섹션마다 {type_name} artifact를 생성하세요'
        instruction += f'\n  각 artifact의 section 필드는 해당 섹션의 heading과 정확히 일치해야 합니다'
        
        return instruction
    
    # 개수 파라미터 처리
    count = params.get("count", 1)
    count_text = f"{count}개의 " if count > 1 else ""
    
    # 섹션 지정 여부에 따른 지시사항
    if section:
        instruction = f'"{section}" 섹션에 {count_text}{type_name}를 포함하세요'
    else:
        instruction = f'{count_text}{type_name}를 적절한 섹션에 포함하세요'
    
    # 추가 파라미터 처리
    param_instructions = []
    
    # 스타일 파라미터
    if "style" in params:
        style = params["style"]
        param_instructions.append(f"스타일: {style}")
    
    # 차트 타입 파라미터
    if "chart_type" in params:
        chart_type = params["chart_type"]
        chart_type_names = {
            "bar": "막대 차트",
            "line": "선 차트",
            "pie": "파이 차트",
            "area": "영역 차트",
            "scatter": "산점도"
        }
        chart_name = chart_type_names.get(chart_type, chart_type)
        param_instructions.append(f"타입: {chart_name}")
    
    # 데이터 필드 파라미터
    if "data_field" in params:
        data_field = params["data_field"]
        param_instructions.append(f"데이터 필드: {data_field}")
    
    # 컬럼 파라미터 (테이블용)
    if "columns" in params:
        columns = params["columns"]
        if isinstance(columns, list) and columns:
            columns_str = ", ".join(columns)
            param_instructions.append(f"컬럼: {columns_str}")
    
    # 기타 파라미터 (확장 가능, scope는 제외)
    for key, value in params.items():
        if key not in ["count", "scope", "style", "chart_type", "data_field", "columns"]:
            param_instructions.append(f"{key}: {value}")
    
    # 파라미터 지시사항 추가
    if param_instructions:
        instruction += f" ({', '.join(param_instructions)})"
    
    return instruction


def build_operation_instructions(operations: List) -> str:
    """
    활성 작업을 LLM 지시사항으로 변환
    
    Args:
        operations: Operation 객체 리스트
    
    Returns:
        LLM 프롬프트에 포함할 지시사항 문자열
    
    Example:
        >>> ops = [Operation(type="edit_section", section="결론", instruction="expand")]
        >>> instructions = build_operation_instructions(ops)
    """
    if not operations:
        return ""
    
    # status가 "pending" 또는 "active"인 작업만 필터링
    active_ops = [
        op for op in operations 
        if getattr(op, 'status', 'pending') in ['pending', 'active']
    ]
    
    if not active_ops:
        return ""
    
    instructions = ["\n\n[수정 지시사항]"]
    instructions.append("다음 수정사항을 반영하세요:")
    
    for op in active_ops:
        op_type = getattr(op, 'type', 'unknown')
        op_section = getattr(op, 'section', None)
        op_instruction = getattr(op, 'instruction', '')
        op_params = getattr(op, 'params', {})
        
        # 작업 타입별 지시사항 생성
        instruction = _build_single_operation_instruction(
            op_type, op_section, op_instruction, op_params
        )
        instructions.append(f"- {instruction}")
    
    return "\n".join(instructions)


def _build_single_operation_instruction(
    op_type: str,
    section: Optional[str],
    instruction: str,
    params: Dict[str, Any]
) -> str:
    """
    단일 작업을 지시사항 문자열로 변환
    
    Args:
        op_type: 작업 타입 (edit_section, add_content, etc.)
        section: 섹션 이름 (optional)
        instruction: 사용자 지시사항
        params: 파라미터 딕셔너리
    
    Returns:
        지시사항 문자열
    """
    # 작업 타입별 처리
    if op_type == "edit_section":
        if section:
            return f'"{section}" 섹션을 수정하세요: {instruction}'
        else:
            return f'보고서를 수정하세요: {instruction}'
    
    elif op_type == "add_content":
        content_type = params.get("content_type", "콘텐츠")
        if section:
            return f'"{section}" 섹션에 {content_type}를 추가하세요: {instruction}'
        else:
            return f'{content_type}를 추가하세요: {instruction}'
    
    elif op_type == "remove_content":
        if section:
            return f'"{section}" 섹션에서 콘텐츠를 제거하세요: {instruction}'
        else:
            return f'콘텐츠를 제거하세요: {instruction}'
    
    elif op_type == "reorder":
        return f'섹션 순서를 조정하세요: {instruction}'
    
    else:
        # 알 수 없는 타입 - 지시사항 그대로 사용
        if section:
            return f'"{section}" 섹션: {instruction}'
        else:
            return instruction


def build_report_spec_context(report_spec: Dict[str, Any]) -> str:
    """
    report_spec을 LLM 컨텍스트 문자열로 변환
    
    Args:
        report_spec: 보고서 설정 딕셔너리
    
    Returns:
        LLM 프롬프트에 포함할 컨텍스트 문자열
    
    Example:
        >>> spec = {"topic": "인기글 분석", "format": "pdf"}
        >>> context = build_report_spec_context(spec)
    """
    if not report_spec:
        return ""
    
    context_parts = []
    
    # 주제
    if "topic" in report_spec:
        context_parts.append(f"보고서 주제: {report_spec['topic']}")
    
    # 템플릿
    if "template" in report_spec:
        context_parts.append(f"템플릿: {report_spec['template']}")
    
    # 형식
    if "format" in report_spec:
        format_names = {
            "pdf": "PDF",
            "docx": "워드 문서",
            "xlsx": "엑셀",
            "md": "마크다운"
        }
        format_name = format_names.get(report_spec["format"], report_spec["format"])
        context_parts.append(f"출력 형식: {format_name}")
    
    # 파일명
    if "filename" in report_spec:
        context_parts.append(f"파일명: {report_spec['filename']}")
    
    # 기타 커스텀 필드
    for key, value in report_spec.items():
        if key not in ["topic", "template", "format", "filename", "custom_config", "special_instructions"]:
            context_parts.append(f"{key}: {value}")
    
    if context_parts:
        return "\n\n[보고서 설정]\n" + "\n".join(context_parts)
    
    return ""


def build_enhanced_prompt_instructions(request_state) -> str:
    """
    ReportRequestState에서 모든 지시사항을 추출하여 통합 프롬프트 생성
    
    Args:
        request_state: ReportRequestState 인스턴스
    
    Returns:
        LLM 프롬프트에 추가할 통합 지시사항 문자열
    
    Example:
        >>> instructions = build_enhanced_prompt_instructions(request)
        >>> system_prompt += instructions
    """
    instructions = []
    
    # 1. report_spec 컨텍스트
    if hasattr(request_state, 'report_spec'):
        spec_context = build_report_spec_context(request_state.report_spec)
        if spec_context:
            instructions.append(spec_context)
    
    # 2. 콘텐츠 요구사항
    if hasattr(request_state, 'content_requirements'):
        content_instructions = build_content_requirement_instructions(
            request_state.content_requirements
        )
        if content_instructions:
            instructions.append(content_instructions)
    
    # 3. 작업 지시사항
    if hasattr(request_state, 'operations'):
        operation_instructions = build_operation_instructions(
            request_state.operations
        )
        if operation_instructions:
            instructions.append(operation_instructions)
    
    return "\n".join(instructions)
