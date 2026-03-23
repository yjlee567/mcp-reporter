"""
Template Selection Logic - 보고서 템플릿 자동 선택 및 추천
"""
from typing import Optional, Dict, Any, List, Tuple
from .state import ReportRequestState


# 템플릿 레지스트리 (단일 소스: 순서 = UI 표시 순서 = 번호 매핑)
# 모든 템플릿 관련 코드는 이 리스트를 참조해야 함
TEMPLATE_REGISTRY = [
    {"id": "default", "name": "기본 분석형", "aliases": ["기본", "default"], "description": "범용적인 데이터 분석에 적합"},
    {"id": "executive", "name": "경영진 요약형", "aliases": ["경영진", "executive"], "description": "핵심 요약 중심, 의사결정 지원"},
    {"id": "technical", "name": "기술 분석형", "aliases": ["기술", "technical"], "description": "상세한 기술 분석 및 인사이트"},
    {"id": "trend", "name": "트렌드 분석형", "aliases": ["트렌드", "trend"], "description": "시계열 데이터 및 추세 분석"},
    {"id": "custom", "name": "직접 구성하기", "aliases": ["직접", "custom", "커스텀"], "description": "원하는 섹션과 스타일 직접 지정"},
]

# TEMPLATE_REGISTRY에서 파생되는 상수들
AVAILABLE_TEMPLATES = [t["id"] for t in TEMPLATE_REGISTRY]


# 템플릿별 키워드 (확장 가능)
TEMPLATE_KEYWORDS = {
    "executive": [
        "경영진", "임원", "요약", "executive", "summary", "management",
        "비즈니스", "business", "전략", "strategy"
    ],
    "technical": [
        "기술", "분석", "technical", "detailed", "analysis", "상세",
        "심층", "deep", "데이터", "data"
    ],
    "trend": [
        "트렌드", "추세", "trend", "시계열", "time-series", "변화",
        "패턴", "pattern", "흐름", "flow"
    ],
    "default": [
        "기본", "일반", "default", "general", "standard"
    ],
    "custom": [
        "커스텀", "직접", "custom", "맞춤", "사용자정의"
    ]
}


def select_template(request: ReportRequestState) -> Tuple[Optional[str], bool, Optional[str]]:
    """
    보고서 요청에 적합한 템플릿 선택
    
    Args:
        request: ReportRequestState 인스턴스
    
    Returns:
        (template, needs_clarification, clarification_message)
        - template: 선택된 템플릿 ID 또는 None
        - needs_clarification: 사용자 확인 필요 여부
        - clarification_message: 확인 메시지 (needs_clarification=True일 때)
    
    Example:
        >>> template, needs_clarification, message = select_template(request)
        >>> if needs_clarification:
        ...     print(message)
        ... else:
        ...     print(f"Selected: {template}")
    """
    
    # 1. 이미 템플릿이 설정되어 있으면 그대로 사용
    if request.template:
        return request.template, False, None
    
    # 2. custom_config가 있으면 custom 템플릿 사용
    if request.custom_config:
        return "custom", False, None
    
    # 3. 주제와 콘텐츠 요구사항 기반으로 추론
    topic = request.report_spec.get("topic", "")
    content_reqs = request.get_active_requirements()
    
    # 템플릿 점수 계산
    scores = _calculate_template_scores(topic, content_reqs)
    
    # 4. 명확한 선택이 가능한지 확인
    if not scores:
        # 점수가 없으면 추론 불가 - 사용자에게 선택 요청
        return None, False, None
    
    # 점수 정렬
    sorted_templates = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    best_template, best_score = sorted_templates[0]
    
    # 5. 최고 점수가 명확하게 높으면 자동 선택
    if best_score >= 3:
        return best_template, False, None
    
    # 6. 두 번째 템플릿과 점수 차이가 작으면 사용자에게 확인
    if len(sorted_templates) > 1:
        second_template, second_score = sorted_templates[1]
        if best_score - second_score <= 1:
            # 모호함 - 사용자에게 선택 요청
            message = _create_clarification_message([best_template, second_template])
            return None, True, message
    
    # 7. 점수가 낮지만 최선의 선택
    if best_score > 0:
        return best_template, False, None
    
    # 8. 추론 실패 - None 반환 (orchestrator가 처리)
    return None, False, None


def _calculate_template_scores(topic: str, content_reqs: List) -> Dict[str, int]:
    """
    주제와 콘텐츠 요구사항을 기반으로 템플릿 점수 계산
    
    Args:
        topic: 보고서 주제
        content_reqs: 활성 콘텐츠 요구사항 목록
    
    Returns:
        템플릿별 점수 딕셔너리
    """
    scores = {}
    
    if not topic:
        return scores
    
    topic_lower = topic.lower()
    
    # 주제 기반 점수 계산
    for template, keywords in TEMPLATE_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            if keyword.lower() in topic_lower:
                score += 2  # 키워드 매칭 시 2점
        
        if score > 0:
            scores[template] = score
    
    # 콘텐츠 요구사항 기반 점수 조정
    if content_reqs:
        # 차트나 시각화가 많으면 technical 선호
        chart_count = sum(1 for req in content_reqs if req.type in ["chart", "heatmap", "diagram"])
        if chart_count >= 2:
            scores["technical"] = scores.get("technical", 0) + 1
        
        # 트렌드 관련 차트가 있으면 trend 선호
        for req in content_reqs:
            if req.type == "chart" and req.params.get("chart_type") in ["line", "area", "time-series"]:
                scores["trend"] = scores.get("trend", 0) + 2
    
    return scores


def _create_clarification_message(templates: List[str]) -> str:
    """
    템플릿 선택 확인 메시지 생성
    
    Args:
        templates: 추천 템플릿 목록
    
    Returns:
        확인 메시지
    """
    template_names = {
        "default": "기본 분석형",
        "executive": "경영진 요약형",
        "technical": "기술 분석형",
        "trend": "트렌드 분석형",
        "custom": "직접 구성하기"
    }
    
    options = []
    for i, template in enumerate(templates, 1):
        name = template_names.get(template, template)
        options.append(f"{i}. {name} ({template})")
    
    message = "어떤 템플릿으로 보고서를 생성하시겠습니까?\n\n"
    message += "\n".join(options)
    
    return message


def infer_template_from_topic(topic: str) -> Optional[str]:
    """
    주제만으로 템플릿 추론 (간단한 버전)
    
    Args:
        topic: 보고서 주제
    
    Returns:
        추론된 템플릿 ID 또는 None
    """
    if not topic:
        return None
    
    topic_lower = topic.lower()
    
    # 각 템플릿별 점수 계산
    best_template = None
    best_score = 0
    
    for template, keywords in TEMPLATE_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword.lower() in topic_lower)
        if score > best_score:
            best_score = score
            best_template = template
    
    # 점수가 충분히 높으면 반환
    if best_score >= 1:
        return best_template
    
    return None


def should_use_custom_template(request: ReportRequestState) -> bool:
    """
    custom 템플릿 사용 여부 판단
    
    Args:
        request: ReportRequestState 인스턴스
    
    Returns:
        custom 템플릿 사용 권장 여부
    """
    # custom_config가 있으면 무조건 custom
    if request.custom_config:
        return True
    
    # 특정 섹션을 명시한 콘텐츠 요구사항이 많으면 custom 권장
    content_reqs = request.get_active_requirements()
    sections_mentioned = set()
    
    for req in content_reqs:
        if req.section:
            sections_mentioned.add(req.section)
    
    # 3개 이상의 서로 다른 섹션이 명시되면 custom 권장
    if len(sections_mentioned) >= 3:
        return True
    
    return False


def get_template_info(template_id: str) -> Dict[str, Any]:
    """
    템플릿 정보 조회
    
    Args:
        template_id: 템플릿 ID
    
    Returns:
        템플릿 정보 딕셔너리
    """
    # TEMPLATE_REGISTRY에서 추가 메타 정보 매핑
    suitable_for_map = {
        "default": ["general", "standard", "basic"],
        "executive": ["management", "summary", "business"],
        "technical": ["analysis", "detailed", "technical"],
        "trend": ["trend", "time-series", "pattern"],
        "custom": ["custom", "flexible", "user-defined"],
    }
    
    # TEMPLATE_REGISTRY에서 검색
    for t in TEMPLATE_REGISTRY:
        if t["id"] == template_id:
            return {
                "id": t["id"],
                "name": t["name"],
                "description": t["description"],
                "suitable_for": suitable_for_map.get(t["id"], [])
            }
    
    return {
        "id": template_id,
        "name": template_id,
        "description": "Unknown template",
        "suitable_for": []
    }


def list_available_templates() -> List[Dict[str, Any]]:
    """
    사용 가능한 모든 템플릿 목록 반환
    
    Returns:
        템플릿 정보 리스트
    """
    return [get_template_info(template_id) for template_id in AVAILABLE_TEMPLATES]


# ============================================================================
# Template Compatibility Validation
# ============================================================================

# 템플릿별 일반적인 섹션 (확장 가능)
# 실제 섹션은 템플릿 파일에서 동적으로 로드되어야 하지만,
# 여기서는 일반적인 섹션을 정의
TEMPLATE_COMMON_SECTIONS = {
    "default": ["요약", "분석", "인사이트", "결론"],
    "executive": ["요약", "핵심 지표", "권장사항"],
    "technical": ["개요", "데이터 분석", "기술적 세부사항", "결론"],
    "trend": ["트렌드 개요", "시계열 분석", "패턴 분석", "예측"],
    "custom": None  # custom은 모든 섹션 허용
}


class ValidationResult:
    """템플릿 호환성 검증 결과"""
    
    def __init__(
        self,
        is_compatible: bool,
        action: str,
        message: Optional[str] = None,
        suggested_template: Optional[str] = None,
        conflicting_sections: Optional[List[str]] = None
    ):
        """
        Args:
            is_compatible: 호환 여부
            action: 권장 조치 ("compatible", "requires_template_change", "needs_user_confirmation")
            message: 사용자에게 표시할 메시지
            suggested_template: 권장 템플릿
            conflicting_sections: 충돌하는 섹션 목록
        """
        self.is_compatible = is_compatible
        self.action = action
        self.message = message
        self.suggested_template = suggested_template
        self.conflicting_sections = conflicting_sections or []


def validate_template_compatibility(
    template_id: str,
    request: ReportRequestState
) -> ValidationResult:
    """
    선택된 템플릿과 콘텐츠 요구사항의 호환성 검증
    
    Args:
        template_id: 선택된 템플릿 ID
        request: ReportRequestState 인스턴스
    
    Returns:
        ValidationResult 인스턴스
    
    Example:
        >>> result = validate_template_compatibility("executive", request)
        >>> if not result.is_compatible:
        ...     print(result.message)
        ...     if result.suggested_template:
        ...         print(f"Suggested: {result.suggested_template}")
    """
    
    # 1. custom 템플릿은 모든 섹션 허용
    if template_id == "custom":
        return ValidationResult(
            is_compatible=True,
            action="compatible",
            message=None
        )
    
    # 2. 활성 콘텐츠 요구사항 조회
    content_reqs = request.get_active_requirements()
    
    if not content_reqs:
        # 콘텐츠 요구사항 없으면 호환
        return ValidationResult(
            is_compatible=True,
            action="compatible",
            message=None
        )
    
    # 3. 섹션이 명시된 요구사항만 검증
    sections_with_requirements = []
    for req in content_reqs:
        if req.section:
            sections_with_requirements.append(req.section)
    
    if not sections_with_requirements:
        # 섹션 명시 없으면 호환 (템플릿이 자동 배치)
        return ValidationResult(
            is_compatible=True,
            action="compatible",
            message=None
        )
    
    # 4. 템플릿의 지원 섹션 조회
    supported_sections = TEMPLATE_COMMON_SECTIONS.get(template_id, [])
    
    if supported_sections is None:
        # None이면 모든 섹션 허용 (custom과 동일)
        return ValidationResult(
            is_compatible=True,
            action="compatible",
            message=None
        )
    
    # 5. 충돌하는 섹션 찾기
    conflicting_sections = []
    for section in set(sections_with_requirements):
        if section not in supported_sections:
            conflicting_sections.append(section)
    
    # 6. 충돌 없으면 호환
    if not conflicting_sections:
        return ValidationResult(
            is_compatible=True,
            action="compatible",
            message=None
        )
    
    # 7. 충돌 발견 - custom 템플릿 권장
    template_info = get_template_info(template_id)
    template_name = template_info.get("name", template_id)
    
    sections_str = ", ".join(f'"{s}"' for s in conflicting_sections)
    
    message = (
        f"선택된 템플릿 '{template_name}'은(는) 요청하신 섹션({sections_str})을(를) "
        f"지원하지 않을 수 있습니다.\n\n"
        f"유연한 섹션 구성을 위해 '직접 구성하기 (custom)' 템플릿을 권장합니다.\n\n"
        f"custom 템플릿으로 변경하시겠습니까?"
    )
    
    return ValidationResult(
        is_compatible=False,
        action="requires_template_change",
        message=message,
        suggested_template="custom",
        conflicting_sections=conflicting_sections
    )


def auto_resolve_compatibility(
    template_id: str,
    request: ReportRequestState
) -> Tuple[str, Optional[str]]:
    """
    호환성 문제를 자동으로 해결
    
    Args:
        template_id: 선택된 템플릿 ID
        request: ReportRequestState 인스턴스
    
    Returns:
        (resolved_template_id, resolution_message)
        - resolved_template_id: 해결된 템플릿 ID
        - resolution_message: 해결 메시지 (자동 변경 시)
    
    Example:
        >>> resolved_template, msg = auto_resolve_compatibility("executive", request)
        >>> if msg:
        ...     print(f"Auto-resolved: {msg}")
    """
    
    # 호환성 검증
    validation = validate_template_compatibility(template_id, request)
    
    if validation.is_compatible:
        # 호환 - 변경 없음
        return template_id, None
    
    # 호환 불가 - custom으로 자동 변경
    if validation.action == "requires_template_change":
        conflicting_sections = ", ".join(f'"{s}"' for s in validation.conflicting_sections)
        message = (
            f"요청하신 섹션({conflicting_sections})을(를) 지원하기 위해 "
            f"템플릿을 'custom'으로 자동 변경했습니다."
        )
        return "custom", message
    
    # 사용자 확인 필요 - 원래 템플릿 유지
    return template_id, None


def check_section_support(template_id: str, section: str) -> bool:
    """
    특정 템플릿이 특정 섹션을 지원하는지 확인
    
    Args:
        template_id: 템플릿 ID
        section: 섹션 이름
    
    Returns:
        지원 여부
    
    Example:
        >>> check_section_support("executive", "결론")
        False
        >>> check_section_support("custom", "결론")
        True
    """
    
    # custom은 모든 섹션 지원
    if template_id == "custom":
        return True
    
    supported_sections = TEMPLATE_COMMON_SECTIONS.get(template_id, [])
    
    # None이면 모든 섹션 지원
    if supported_sections is None:
        return True
    
    return section in supported_sections


def get_supported_sections(template_id: str) -> Optional[List[str]]:
    """
    템플릿이 지원하는 섹션 목록 반환
    
    Args:
        template_id: 템플릿 ID
    
    Returns:
        섹션 목록 또는 None (모든 섹션 지원)
    
    Example:
        >>> get_supported_sections("executive")
        ["요약", "핵심 지표", "권장사항"]
        >>> get_supported_sections("custom")
        None  # 모든 섹션 지원
    """
    return TEMPLATE_COMMON_SECTIONS.get(template_id)


# ============================================================================
# Template Recommendation (Topic-based)
# ============================================================================

def recommend_templates(topic: str, data: Optional[Any] = None) -> Tuple[List[str], Optional[str]]:
    """
    주제와 데이터를 기반으로 템플릿 추천
    
    Args:
        topic: 보고서 주제
        data: 수집된 데이터 (optional)
    
    Returns:
        (recommended_templates, reason)
        - recommended_templates: 추천 템플릿 ID 리스트 (우선순위 순)
        - reason: 추천 이유
    
    Example:
        >>> templates, reason = recommend_templates("트렌드 분석")
        >>> print(templates)  # ["trend", "default"]
        >>> print(reason)  # "시계열 데이터 분석에 적합합니다"
    """
    
    if not topic:
        return ["default"], "범용적인 데이터 분석에 적합합니다"
    
    topic_lower = topic.lower()
    candidates = []
    reason = None
    
    # 1. 주제 키워드 기반 추천
    # Executive 템플릿
    if any(keyword in topic_lower for keyword in ["경영진", "임원", "요약", "executive", "summary"]):
        candidates.append("executive")
        reason = "경영진 보고용 요약 중심 템플릿이 적합합니다"
    
    # Technical 템플릿
    if any(keyword in topic_lower for keyword in ["기술", "분석", "technical", "detailed", "상세"]):
        candidates.append("technical")
        reason = "상세한 기술 분석 템플릿이 적합합니다"
    
    # Trend 템플릿
    if any(keyword in topic_lower for keyword in ["트렌드", "추세", "trend", "시계열", "변화", "패턴"]):
        candidates.append("trend")
        reason = "시계열 데이터 분석에 적합합니다"
    
    # 2. 데이터 특성 기반 추천 (데이터가 있는 경우)
    if data:
        data_str = str(data).lower()
        
        # 시계열 데이터 감지
        if any(keyword in data_str for keyword in ["date", "time", "period", "timestamp", "날짜", "시간"]):
            if "trend" not in candidates:
                candidates.insert(0, "trend")
                reason = "시계열 데이터가 포함되어 있어 트렌드 분석형이 적합합니다"
        
        # 대량 데이터 감지
        if len(str(data)) > 1000:
            if "technical" not in candidates:
                candidates.append("technical")
                if not reason:
                    reason = "대량의 데이터로 기술 분석형이 적합합니다"
    
    # 3. 후보가 없으면 default 추가
    if not candidates:
        candidates.append("default")
        reason = "범용적인 데이터 분석에 적합합니다"
    elif "default" not in candidates:
        # 항상 default를 후보에 포함 (fallback)
        candidates.append("default")
    
    return candidates, reason


def select_template_with_recommendation(request: ReportRequestState) -> Tuple[Optional[str], bool, Optional[str], Optional[List[str]]]:
    """
    추천 로직을 통합한 템플릿 선택
    
    Args:
        request: ReportRequestState 인스턴스
    
    Returns:
        (template, needs_clarification, clarification_message, candidates)
        - template: 선택된 템플릿 ID 또는 None
        - needs_clarification: 사용자 확인 필요 여부
        - clarification_message: 확인 메시지
        - candidates: 추천 후보 템플릿 리스트
    
    Example:
        >>> template, needs_clarification, msg, candidates = select_template_with_recommendation(request)
    """
    
    # 1. 이미 템플릿이 설정되어 있으면 그대로 사용
    if request.template:
        return request.template, False, None, None
    
    # 2. custom_config가 있으면 custom 템플릿 사용
    if request.custom_config:
        return "custom", False, None, None
    
    # 3. 주제 기반 추천
    topic = request.report_spec.get("topic", "")
    data = request.data
    
    recommended_templates, reason = recommend_templates(topic, data)
    
    # 4. 추천 결과에 따른 처리
    if len(recommended_templates) == 1:
        # 단일 추천 - 자동 선택
        return recommended_templates[0], False, None, recommended_templates
    
    elif len(recommended_templates) > 1:
        # 여러 후보 - 사용자에게 선택 요청
        template_names = {
            "default": "기본 분석형",
            "executive": "경영진 요약형",
            "technical": "기술 분석형",
            "trend": "트렌드 분석형",
            "custom": "직접 구성하기"
        }
        
        # 추천 이유와 함께 메시지 생성
        message_parts = []
        if reason:
            message_parts.append(f"{reason}\n")
        
        message_parts.append("어떤 템플릿으로 보고서를 생성하시겠습니까?\n")
        
        for i, template_id in enumerate(recommended_templates[:4], 1):  # 최대 4개
            name = template_names.get(template_id, template_id)
            if i == 1:
                message_parts.append(f"{i}. {name} ({template_id}) ⭐ 추천")
            else:
                message_parts.append(f"{i}. {name} ({template_id})")
        
        # custom 옵션 추가
        if "custom" not in recommended_templates:
            message_parts.append(f"{len(recommended_templates) + 1}. 직접 구성하기 (custom)")
        
        clarification_msg = "\n".join(message_parts)
        
        return None, True, clarification_msg, recommended_templates
    
    else:
        # 추천 실패 - None 반환
        return None, False, None, None
