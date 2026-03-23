"""
대화 상태 관리 - State Enum 및 확장 가능한 요청 상태 관리
"""
from enum import Enum
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
import uuid


class ConversationState(Enum):
    """대화 상태 (3개로 축소)"""
    COLLECTING = "collecting"    # 슬롯 채우는 중 (필요한 정보 질문)
    GENERATING = "generating"    # 보고서 생성 중 (자동 실행)
    COMPLETED = "completed"      # 생성 완료 (다운로드/수정/새 보고서 대기)


@dataclass
class ContentRequirement:
    """
    콘텐츠 요구사항 - 이미지, 차트, 테이블 등 확장 가능한 콘텐츠 타입
    """
    id: str
    type: str  # "image", "chart", "table", "visualization", etc.
    params: Dict[str, Any] = field(default_factory=dict)
    section: Optional[str] = None  # 적용할 섹션 (optional)
    status: str = "active"  # "active", "removed"
    
    @staticmethod
    def create(type: str, params: Dict[str, Any] = None, section: Optional[str] = None) -> "ContentRequirement":
        """새 ContentRequirement 생성"""
        return ContentRequirement(
            id=f"req_{uuid.uuid4().hex[:8]}",
            type=type,
            params=params or {},
            section=section,
            status="active"
        )


@dataclass
class Operation:
    """
    보고서 수정 작업 - 섹션 편집, 콘텐츠 추가/제거 등
    """
    id: str
    type: str  # "edit_section", "add_content", "remove_content", "reorder", etc.
    instruction: str
    section: Optional[str] = None
    params: Dict[str, Any] = field(default_factory=dict)
    status: str = "pending"  # "pending", "completed", "failed", "cancelled"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    @staticmethod
    def create(type: str, instruction: str, section: Optional[str] = None, params: Dict[str, Any] = None) -> "Operation":
        """새 Operation 생성"""
        return Operation(
            id=f"op_{uuid.uuid4().hex[:8]}",
            type=type,
            instruction=instruction,
            section=section,
            params=params or {},
            status="pending"
        )


@dataclass
class ReportRequestState:
    """
    보고서 생성 요청 상태 - 확장 가능한 구조
    
    필수 필드:
    - data_source: 데이터 소스 (tool명)
    - data: 수집된 데이터
    - report_spec: 보고서 설정 (topic, template, format, filename 등)
    
    확장 필드:
    - content_requirements: 콘텐츠 요구사항 목록 (이미지, 차트 등)
    - operations: 보고서 수정 작업 목록
    """
    # 핵심 데이터
    data_source: Optional[List[Dict[str, Any]]] = None  # [{"tool": "...", "params": {}, "extract": "..."}]
    data: Optional[Dict[str, Any]] = None
    
    # 보고서 설정 (확장 가능한 딕셔너리)
    report_spec: Dict[str, Any] = field(default_factory=dict)
    
    # 콘텐츠 요구사항 (확장 가능)
    content_requirements: List[ContentRequirement] = field(default_factory=list)
    
    # 수정 작업 (확장 가능)
    operations: List[Operation] = field(default_factory=list)
    
    # 하위 호환성을 위한 속성 (deprecated, report_spec 사용 권장)
    @property
    def template(self) -> Optional[str]:
        """하위 호환성: report_spec['template'] 반환"""
        return self.report_spec.get("template")
    
    @template.setter
    def template(self, value: Optional[str]):
        """하위 호환성: report_spec['template'] 설정"""
        if value is not None:
            self.report_spec["template"] = value
        elif "template" in self.report_spec:
            del self.report_spec["template"]
    
    @property
    def format(self) -> Optional[str]:
        """하위 호환성: report_spec['format'] 반환"""
        return self.report_spec.get("format")
    
    @format.setter
    def format(self, value: Optional[str]):
        """하위 호환성: report_spec['format'] 설정"""
        if value is not None:
            self.report_spec["format"] = value
        elif "format" in self.report_spec:
            del self.report_spec["format"]
    
    @property
    def filename(self) -> Optional[str]:
        """하위 호환성: report_spec['filename'] 반환"""
        return self.report_spec.get("filename")
    
    @filename.setter
    def filename(self, value: Optional[str]):
        """하위 호환성: report_spec['filename'] 설정"""
        if value is not None:
            self.report_spec["filename"] = value
        elif "filename" in self.report_spec:
            del self.report_spec["filename"]
    
    @property
    def topic(self) -> Optional[str]:
        """하위 호환성: report_spec['topic'] 반환"""
        return self.report_spec.get("topic")
    
    @topic.setter
    def topic(self, value: Optional[str]):
        """하위 호환성: report_spec['topic'] 설정"""
        if value is not None:
            self.report_spec["topic"] = value
        elif "topic" in self.report_spec:
            del self.report_spec["topic"]
    
    @property
    def custom_config(self) -> Optional[Dict[str, Any]]:
        """하위 호환성: report_spec['custom_config'] 반환"""
        return self.report_spec.get("custom_config")
    
    @custom_config.setter
    def custom_config(self, value: Optional[Dict[str, Any]]):
        """하위 호환성: report_spec['custom_config'] 설정"""
        if value is not None:
            self.report_spec["custom_config"] = value
        elif "custom_config" in self.report_spec:
            del self.report_spec["custom_config"]
    
    @property
    def edit_instruction(self) -> Optional[str]:
        """하위 호환성: 가장 최근 edit_section operation의 instruction 반환"""
        edit_ops = [op for op in self.operations if op.type == "edit_section" and op.status == "pending"]
        return edit_ops[-1].instruction if edit_ops else None
    
    @edit_instruction.setter
    def edit_instruction(self, value: Optional[str]):
        """하위 호환성: edit_section operation 추가"""
        if value is not None:
            self.operations.append(Operation.create("edit_section", value))
    
    @property
    def special_instructions(self) -> Dict[str, Any]:
        """하위 호환성: report_spec['special_instructions'] 반환"""
        return self.report_spec.get("special_instructions", {})
    
    @special_instructions.setter
    def special_instructions(self, value: Dict[str, Any]):
        """하위 호환성: report_spec['special_instructions'] 설정"""
        self.report_spec["special_instructions"] = value
    
    def add_content_requirement(self, type: str, params: Dict[str, Any] = None, section: Optional[str] = None) -> ContentRequirement:
        """
        콘텐츠 요구사항 추가
        
        Args:
            type: 콘텐츠 타입 ("image", "chart", "table", etc.)
            params: 타입별 파라미터
            section: 적용할 섹션 (optional)
        
        Returns:
            생성된 ContentRequirement
        """
        req = ContentRequirement.create(type, params, section)
        self.content_requirements.append(req)
        return req
    
    def remove_content_requirement(self, req_id: str) -> bool:
        """
        콘텐츠 요구사항 제거 (status를 'removed'로 변경)
        
        Args:
            req_id: 제거할 요구사항 ID
        
        Returns:
            제거 성공 여부
        """
        for req in self.content_requirements:
            if req.id == req_id:
                req.status = "removed"
                return True
        return False
    
    def remove_last_active_requirement(self) -> Optional[ContentRequirement]:
        """
        가장 최근 활성 요구사항 제거 (사용자가 "그건 빼줘" 등으로 요청 시)
        
        Returns:
            제거된 ContentRequirement 또는 None
        """
        active_reqs = [req for req in self.content_requirements if req.status == "active"]
        if active_reqs:
            last_req = active_reqs[-1]
            last_req.status = "removed"
            return last_req
        return None
    
    def update_content_requirement(self, req_id: str, new_type: str = None, new_params: Dict[str, Any] = None, new_section: Optional[str] = None) -> Optional[ContentRequirement]:
        """
        콘텐츠 요구사항 업데이트 (기존 제거 + 새로 생성)
        
        Args:
            req_id: 업데이트할 요구사항 ID
            new_type: 새 콘텐츠 타입
            new_params: 새 파라미터
            new_section: 새 섹션
        
        Returns:
            새로 생성된 ContentRequirement 또는 None
        """
        # 기존 요구사항 찾기
        old_req = None
        for req in self.content_requirements:
            if req.id == req_id and req.status == "active":
                old_req = req
                break
        
        if not old_req:
            return None
        
        # 기존 요구사항 제거
        old_req.status = "removed"
        
        # 새 요구사항 생성 (기존 값 유지하면서 새 값으로 덮어쓰기)
        final_type = new_type if new_type is not None else old_req.type
        final_params = new_params if new_params is not None else old_req.params
        final_section = new_section if new_section is not None else old_req.section
        
        return self.add_content_requirement(final_type, final_params, final_section)
    
    def replace_last_requirement(self, new_type: str, new_params: Dict[str, Any] = None, new_section: Optional[str] = None) -> Optional[ContentRequirement]:
        """
        가장 최근 활성 요구사항을 새 요구사항으로 교체
        (사용자가 "사진 말고 차트로 바꿔줘" 등으로 요청 시)
        
        Args:
            new_type: 새 콘텐츠 타입
            new_params: 새 파라미터
            new_section: 새 섹션 (None이면 기존 섹션 유지)
        
        Returns:
            새로 생성된 ContentRequirement 또는 None
        """
        active_reqs = [req for req in self.content_requirements if req.status == "active"]
        if not active_reqs:
            return None
        
        last_req = active_reqs[-1]
        
        # 기존 요구사항 제거
        last_req.status = "removed"
        
        # 새 요구사항 생성 (섹션은 기존 것 유지)
        final_section = new_section if new_section is not None else last_req.section
        return self.add_content_requirement(new_type, new_params, final_section)
    
    def get_active_requirements(self) -> List[ContentRequirement]:
        """활성 콘텐츠 요구사항 목록 반환"""
        return [req for req in self.content_requirements if req.status == "active"]
    
    def get_requirement_by_id(self, req_id: str) -> Optional[ContentRequirement]:
        """ID로 요구사항 조회"""
        for req in self.content_requirements:
            if req.id == req_id:
                return req
        return None
    
    def get_requirements_by_type(self, type: str, active_only: bool = True) -> List[ContentRequirement]:
        """
        타입별 요구사항 조회
        
        Args:
            type: 콘텐츠 타입
            active_only: True면 활성 요구사항만, False면 모두
        
        Returns:
            해당 타입의 요구사항 목록
        """
        reqs = [req for req in self.content_requirements if req.type == type]
        if active_only:
            reqs = [req for req in reqs if req.status == "active"]
        return reqs
    
    def get_requirements_by_section(self, section: str, active_only: bool = True) -> List[ContentRequirement]:
        """
        섹션별 요구사항 조회
        
        Args:
            section: 섹션 이름
            active_only: True면 활성 요구사항만, False면 모두
        
        Returns:
            해당 섹션의 요구사항 목록
        """
        reqs = [req for req in self.content_requirements if req.section == section]
        if active_only:
            reqs = [req for req in reqs if req.status == "active"]
        return reqs
    
    def add_operation(self, type: str, instruction: str, section: Optional[str] = None, params: Dict[str, Any] = None) -> Operation:
        """수정 작업 추가"""
        op = Operation.create(type, instruction, section, params)
        self.operations.append(op)
        return op
    
    def get_pending_operations(self) -> List[Operation]:
        """대기 중인 작업 목록 반환"""
        return [op for op in self.operations if op.status == "pending"]
    
    def complete_operation(self, op_id: str) -> bool:
        """작업 완료 처리"""
        for op in self.operations:
            if op.id == op_id:
                op.status = "completed"
                return True
        return False


# 필수 필드 목록 (하위 호환성)
REQUIRED_SLOTS = ["data_source", "data", "template"]


# ============================================================================
# Content Requirement Management Utilities
# ============================================================================

def add_requirement(
    request: ReportRequestState,
    type: str,
    params: Dict[str, Any] = None,
    section: Optional[str] = None
) -> ContentRequirement:
    """
    콘텐츠 요구사항 추가 (유틸리티 함수)
    
    Args:
        request: ReportRequestState 인스턴스
        type: 콘텐츠 타입 ("image", "chart", "table", etc.)
        params: 타입별 파라미터
        section: 적용할 섹션 (optional)
    
    Returns:
        생성된 ContentRequirement
    
    Example:
        >>> req = add_requirement(request, "image", {"count": 2}, "결론")
    """
    return request.add_content_requirement(type, params, section)


def remove_requirement(request: ReportRequestState, req_id: str = None) -> Optional[ContentRequirement]:
    """
    콘텐츠 요구사항 제거 (유틸리티 함수)
    
    Args:
        request: ReportRequestState 인스턴스
        req_id: 제거할 요구사항 ID (None이면 가장 최근 활성 요구사항 제거)
    
    Returns:
        제거된 ContentRequirement 또는 None
    
    Example:
        >>> # 특정 요구사항 제거
        >>> remove_requirement(request, "req_abc123")
        >>> 
        >>> # 가장 최근 요구사항 제거 (사용자: "그건 빼줘")
        >>> remove_requirement(request)
    """
    if req_id is None:
        # ID 없으면 가장 최근 활성 요구사항 제거
        return request.remove_last_active_requirement()
    else:
        # ID 있으면 해당 요구사항 제거
        success = request.remove_content_requirement(req_id)
        if success:
            return request.get_requirement_by_id(req_id)
        return None


def update_requirement(
    request: ReportRequestState,
    req_id: str = None,
    new_type: str = None,
    new_params: Dict[str, Any] = None,
    new_section: Optional[str] = None
) -> Optional[ContentRequirement]:
    """
    콘텐츠 요구사항 업데이트 (유틸리티 함수)
    기존 요구사항을 제거하고 새 요구사항 생성
    
    Args:
        request: ReportRequestState 인스턴스
        req_id: 업데이트할 요구사항 ID (None이면 가장 최근 활성 요구사항)
        new_type: 새 콘텐츠 타입
        new_params: 새 파라미터
        new_section: 새 섹션
    
    Returns:
        새로 생성된 ContentRequirement 또는 None
    
    Example:
        >>> # 특정 요구사항 업데이트
        >>> update_requirement(request, "req_abc123", new_type="chart")
        >>> 
        >>> # 가장 최근 요구사항 교체 (사용자: "사진 말고 차트로 바꿔줘")
        >>> update_requirement(request, new_type="chart", new_params={"chart_type": "bar"})
    """
    if req_id is None:
        # ID 없으면 가장 최근 활성 요구사항 교체
        return request.replace_last_requirement(new_type, new_params, new_section)
    else:
        # ID 있으면 해당 요구사항 업데이트
        return request.update_content_requirement(req_id, new_type, new_params, new_section)


def find_requirements(
    request: ReportRequestState,
    type: str = None,
    section: str = None,
    active_only: bool = True
) -> List[ContentRequirement]:
    """
    조건에 맞는 콘텐츠 요구사항 검색 (유틸리티 함수)
    
    Args:
        request: ReportRequestState 인스턴스
        type: 콘텐츠 타입 필터 (optional)
        section: 섹션 필터 (optional)
        active_only: True면 활성 요구사항만
    
    Returns:
        조건에 맞는 요구사항 목록
    
    Example:
        >>> # 모든 이미지 요구사항
        >>> find_requirements(request, type="image")
        >>> 
        >>> # 결론 섹션의 모든 요구사항
        >>> find_requirements(request, section="결론")
        >>> 
        >>> # 결론 섹션의 차트 요구사항
        >>> find_requirements(request, type="chart", section="결론")
    """
    reqs = request.content_requirements
    
    if active_only:
        reqs = [req for req in reqs if req.status == "active"]
    
    if type is not None:
        reqs = [req for req in reqs if req.type == type]
    
    if section is not None:
        reqs = [req for req in reqs if req.section == section]
    
    return reqs


def get_requirement_summary(request: ReportRequestState) -> Dict[str, Any]:
    """
    콘텐츠 요구사항 요약 정보 반환 (유틸리티 함수)
    
    Args:
        request: ReportRequestState 인스턴스
    
    Returns:
        요약 정보 딕셔너리
    
    Example:
        >>> summary = get_requirement_summary(request)
        >>> print(summary)
        {
            "total": 5,
            "active": 3,
            "removed": 2,
            "by_type": {"image": 2, "chart": 1},
            "by_section": {"결론": 2, "분석": 1}
        }
    """
    all_reqs = request.content_requirements
    active_reqs = request.get_active_requirements()
    
    # 타입별 집계
    by_type = {}
    for req in active_reqs:
        by_type[req.type] = by_type.get(req.type, 0) + 1
    
    # 섹션별 집계
    by_section = {}
    for req in active_reqs:
        if req.section:
            by_section[req.section] = by_section.get(req.section, 0) + 1
    
    return {
        "total": len(all_reqs),
        "active": len(active_reqs),
        "removed": len([req for req in all_reqs if req.status == "removed"]),
        "by_type": by_type,
        "by_section": by_section
    }


# ============================================================================
# Report Spec Management Utilities
# ============================================================================

def update_report_spec(
    request: ReportRequestState,
    topic: Optional[str] = None,
    template: Optional[str] = None,
    format: Optional[str] = None,
    filename: Optional[str] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    보고서 설정 업데이트 (유틸리티 함수)
    명시적으로 제공된 필드만 업데이트하고 나머지는 유지
    
    Args:
        request: ReportRequestState 인스턴스
        topic: 보고서 주제 (optional)
        template: 템플릿 ID (optional)
        format: 출력 형식 (optional)
        filename: 파일명 (optional)
        **kwargs: 추가 커스텀 필드
    
    Returns:
        업데이트된 report_spec 딕셔너리
    
    Example:
        >>> # 주제만 업데이트
        >>> update_report_spec(request, topic="인기글 분석")
        >>> 
        >>> # 형식과 파일명 업데이트
        >>> update_report_spec(request, format="pdf", filename="report.pdf")
        >>> 
        >>> # 커스텀 필드 추가
        >>> update_report_spec(request, language="ko", page_size="A4")
    """
    # report_spec이 없으면 초기화
    if not isinstance(request.report_spec, dict):
        request.report_spec = {}
    
    # 명시적으로 제공된 필드만 업데이트
    if topic is not None:
        request.report_spec["topic"] = topic
    
    if template is not None:
        request.report_spec["template"] = template
    
    if format is not None:
        request.report_spec["format"] = format
    
    if filename is not None:
        request.report_spec["filename"] = filename
    
    # 추가 커스텀 필드 업데이트
    for key, value in kwargs.items():
        if value is not None:
            request.report_spec[key] = value
    
    return request.report_spec


def get_report_spec_field(request: ReportRequestState, field: str, default: Any = None) -> Any:
    """
    report_spec에서 특정 필드 조회
    
    Args:
        request: ReportRequestState 인스턴스
        field: 필드 이름
        default: 필드가 없을 때 반환할 기본값
    
    Returns:
        필드 값 또는 기본값
    
    Example:
        >>> topic = get_report_spec_field(request, "topic", "Untitled")
        >>> format = get_report_spec_field(request, "format", "pdf")
    """
    if not isinstance(request.report_spec, dict):
        return default
    
    return request.report_spec.get(field, default)


def clear_report_spec_field(request: ReportRequestState, field: str) -> bool:
    """
    report_spec에서 특정 필드 제거
    
    Args:
        request: ReportRequestState 인스턴스
        field: 제거할 필드 이름
    
    Returns:
        제거 성공 여부
    
    Example:
        >>> clear_report_spec_field(request, "custom_config")
    """
    if not isinstance(request.report_spec, dict):
        return False
    
    if field in request.report_spec:
        del request.report_spec[field]
        return True
    
    return False


def merge_report_spec(request: ReportRequestState, updates: Dict[str, Any]) -> Dict[str, Any]:
    """
    report_spec에 딕셔너리 병합 (기존 값 유지)
    
    Args:
        request: ReportRequestState 인스턴스
        updates: 업데이트할 필드 딕셔너리
    
    Returns:
        업데이트된 report_spec 딕셔너리
    
    Example:
        >>> merge_report_spec(request, {
        ...     "topic": "인기글 분석",
        ...     "format": "pdf",
        ...     "language": "ko"
        ... })
    """
    # report_spec이 없으면 초기화
    if not isinstance(request.report_spec, dict):
        request.report_spec = {}
    
    # None이 아닌 값만 업데이트
    for key, value in updates.items():
        if value is not None:
            request.report_spec[key] = value
    
    return request.report_spec


@dataclass
class VisualizationSettings:
    """
    시각화 설정 DTO - 보고서의 시각화 요소(차트, 표, 이미지) 제어

    우선순위: section_overrides > global_settings > LLM 자율

    global_settings: 전체 보고서에 적용되는 시각화 설정
        - 각 키(image, chart, table)의 값:
          True=강제 포함, False=강제 제거, None=LLM 자율

    section_overrides: 섹션별 시각화 설정 (global_settings보다 우선)
        - {섹션명: {image: bool|None, chart: bool|None, table: bool|None}}

    transient_changes: 현재 요청의 일회성 변경 (누적 안 함)
        - add_types: 추가할 시각화 요소 목록
        - remove_types: 제거할 시각화 요소 목록
    """
    global_settings: Dict[str, Any] = field(default_factory=lambda: {
        "image": None,   # None=LLM 자율, True=강제 포함, False=강제 제거
        "chart": None,
        "table": None,
    })
    section_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    transient_changes: Dict[str, list] = field(default_factory=lambda: {
        "add_types": [],
        "remove_types": [],
    })

    def update(self, visualization_changes: dict) -> None:
        """
        visualization_changes를 반영하여 설정을 업데이트합니다.

        - remove_types → global_settings / section_overrides 업데이트
        - add_types → global_settings / section_overrides 업데이트
        - transient_changes는 매번 새로 설정 (누적 안 함)

        Args:
            visualization_changes: IntentAnalyzer가 추출한 변경 사항
                {"add_types": [...], "remove_types": [...]}
        """
        if not visualization_changes or not isinstance(visualization_changes, dict):
            return

        # transient_changes는 매 요청마다 새로 설정
        new_add = visualization_changes.get("add_types", [])
        new_remove = visualization_changes.get("remove_types", [])

        self.transient_changes = {
            "add_types": new_add if isinstance(new_add, list) else [],
            "remove_types": new_remove if isinstance(new_remove, list) else [],
        }

        # remove_types → 영구 설정에 반영
        for item in self.transient_changes["remove_types"]:
            self._apply_remove(item)

        # add_types → 영구 설정에 반영
        for item in self.transient_changes["add_types"]:
            self._apply_add(item)

    def _apply_remove(self, remove_item: dict | str) -> None:
        """remove_types 항목을 영구 설정에 반영"""
        if isinstance(remove_item, str):
            # 문자열 단축 형태: 전체 제거
            if remove_item in self.global_settings:
                self.global_settings[remove_item] = False
            return

        if not isinstance(remove_item, dict):
            return

        viz_type = remove_item.get("type")
        if not viz_type:
            return

        target = remove_item.get("target", "section")
        mode = remove_item.get("mode", "all")
        sections = remove_item.get("sections", [])

        if target == "title":
            # title 기준 제거는 transient_changes에만 유지 (영구 설정 불가)
            return

        # section 기준 처리
        if mode == "all":
            self.global_settings[viz_type] = False
            # 기존 section_overrides에서 해당 타입 제거
            for sec_settings in self.section_overrides.values():
                sec_settings[viz_type] = False

        elif mode == "exclude":
            # 전체 제거 + 특정 섹션만 허용
            self.global_settings[viz_type] = False
            for sec_name in sections:
                if sec_name not in self.section_overrides:
                    self.section_overrides[sec_name] = {}
                self.section_overrides[sec_name][viz_type] = True

        elif mode == "include":
            # 특정 섹션만 제거
            for sec_name in sections:
                if sec_name not in self.section_overrides:
                    self.section_overrides[sec_name] = {}
                self.section_overrides[sec_name][viz_type] = False

    def _apply_add(self, add_item: dict) -> None:
        """add_types 항목을 영구 설정에 반영"""
        if not isinstance(add_item, dict):
            return

        viz_type = add_item.get("type")
        if not viz_type:
            return

        section = add_item.get("section")

        if section:
            # 특정 섹션에 추가
            if section not in self.section_overrides:
                self.section_overrides[section] = {}
            self.section_overrides[section][viz_type] = True
        else:
            # 전체에 추가
            self.global_settings[viz_type] = True

    def resolve(self, section_name: str, viz_type: str) -> bool | None:
        """
        특정 섹션의 시각화 타입 설정을 해석합니다.

        우선순위: section_overrides > global_settings > None(LLM 자율)

        Args:
            section_name: 섹션명
            viz_type: 시각화 타입 ("image", "chart", "table")

        Returns:
            True=포함, False=제거, None=LLM 자율
        """
        # 1순위: section_overrides
        if section_name in self.section_overrides:
            sec_val = self.section_overrides[section_name].get(viz_type)
            if sec_val is not None:
                return sec_val

        # 2순위: global_settings
        return self.global_settings.get(viz_type)

    def to_dict(self) -> dict:
        """직렬화용 딕셔너리 반환"""
        return {
            "global_settings": dict(self.global_settings),
            "section_overrides": {k: dict(v) for k, v in self.section_overrides.items()},
            "transient_changes": {
                "add_types": list(self.transient_changes.get("add_types", [])),
                "remove_types": list(self.transient_changes.get("remove_types", [])),
            },
        }

    @staticmethod
    def from_dict(data: dict) -> "VisualizationSettings":
        """딕셔너리에서 복원"""
        if not data or not isinstance(data, dict):
            return VisualizationSettings()

        settings = VisualizationSettings()

        gs = data.get("global_settings", {})
        if isinstance(gs, dict):
            settings.global_settings.update(gs)

        so = data.get("section_overrides", {})
        if isinstance(so, dict):
            settings.section_overrides = {k: dict(v) for k, v in so.items() if isinstance(v, dict)}

        tc = data.get("transient_changes", {})
        if isinstance(tc, dict):
            settings.transient_changes = {
                "add_types": tc.get("add_types", []),
                "remove_types": tc.get("remove_types", []),
            }

        return settings

    def to_legacy_accumulated(self) -> dict:
        """
        하위 호환성: 기존 accumulated_special 형식으로 변환
        orchestrator의 _apply_remove_types, _build_revision_prompt 등에서 사용
        """
        remove_types = []
        add_types = list(self.transient_changes.get("add_types", []))

        # global_settings에서 False인 항목 → remove_types
        for viz_type, enabled in self.global_settings.items():
            if enabled is False:
                # section_overrides에서 True인 섹션이 있으면 exclude 모드
                excluded_sections = [
                    sec_name for sec_name, sec_settings in self.section_overrides.items()
                    if sec_settings.get(viz_type) is True
                ]
                if excluded_sections:
                    remove_types.append({
                        "type": viz_type,
                        "target": "section",
                        "mode": "exclude",
                        "sections": excluded_sections,
                    })
                else:
                    remove_types.append({
                        "type": viz_type,
                        "target": "section",
                        "mode": "all",
                        "sections": [],
                    })

        # section_overrides에서 False인 항목 (global이 False가 아닌 경우) → include 모드
        for sec_name, sec_settings in self.section_overrides.items():
            for viz_type, enabled in sec_settings.items():
                if enabled is False and self.global_settings.get(viz_type) is not False:
                    remove_types.append({
                        "type": viz_type,
                        "target": "section",
                        "mode": "include",
                        "sections": [sec_name],
                    })

        # transient_changes의 title 기준 remove_types 추가
        for item in self.transient_changes.get("remove_types", []):
            if isinstance(item, dict) and item.get("target") == "title":
                remove_types.append(item)

        return {
            "remove_types": remove_types,
            "add_types": add_types,
        }

    def is_empty(self) -> bool:
        """설정이 비어있는지 확인"""
        has_global = any(v is not None for v in self.global_settings.values())
        has_overrides = bool(self.section_overrides)
        has_transient = bool(self.transient_changes.get("add_types")) or bool(self.transient_changes.get("remove_types"))
        return not (has_global or has_overrides or has_transient)


@dataclass
class GeneratedReportState:
    """생성된 보고서 상태"""
    report_id: str
    title: str
    report_data: dict
    format: str | None = None
    filename: str | None = None
    version: int = 1
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    template_id: str | None = None  # 사용된 템플릿 ID




# 상태 전이 테이블 (단순화)
TRANSITION_TABLE = {
    ConversationState.COLLECTING: {
        "slot_filled": ConversationState.COLLECTING,
        "all_slots_filled": ConversationState.GENERATING,
        "clarification": ConversationState.COLLECTING,
    },
    ConversationState.GENERATING: {
        "report_complete": ConversationState.COMPLETED,
        "error": ConversationState.COLLECTING,
    },
    ConversationState.COMPLETED: {
        "download": ConversationState.COMPLETED,
        "edit": ConversationState.GENERATING,
        "new_report": ConversationState.COLLECTING,
        "done": ConversationState.COLLECTING,
    },
}


def get_next_state(current: ConversationState, intent: str) -> Optional[ConversationState]:
    """
    전이 테이블에서 다음 State 조회.
    허용되지 않는 전이면 None 반환.
    
    Args:
        current: 현재 상태
        intent: 의도 (tool 이름 또는 action)
    
    Returns:
        다음 상태 또는 None (허용되지 않는 전이)
    """
    if current not in TRANSITION_TABLE:
        return None
    
    return TRANSITION_TABLE[current].get(intent)


def is_valid_transition(current: ConversationState, intent: str) -> bool:
    """
    전이 가능 여부 확인
    
    Args:
        current: 현재 상태
        intent: 의도 (tool 이름 또는 action)
    
    Returns:
        전이 가능 여부
    """
    return get_next_state(current, intent) is not None


def is_ready_to_generate(request: ReportRequestState) -> bool:
    """
    보고서 생성 준비 완료 여부 확인 (필수 필드 모두 채워짐)
    
    document 타입은 LLM이 섹션을 자유 생성하므로 템플릿 선택 불필요.
    template이 없으면 기본값("default")이 자동 적용됨.
    
    Args:
        request: 보고서 요청 상태
    
    Returns:
        생성 준비 완료 여부
    """
    if not request.data_source or not request.data:
        return False
    
    # document 타입은 템플릿 없이도 생성 가능
    if request.template is None:
        report_type = request.report_spec.get("report_type") if request.report_spec else None
        if report_type == "document":
            return True
        return False
    
    return True


def get_missing_slots(request: ReportRequestState) -> list[str]:
    """
    채워지지 않은 필수 필드 목록 반환
    
    document 타입은 템플릿이 필수가 아님.
    
    Args:
        request: 보고서 요청 상태
    
    Returns:
        누락된 필드 이름 목록
    """
    missing = []
    if not request.data_source:
        missing.append("data_source")
    if not request.data:
        missing.append("data")
    if not request.template:
        # document 타입은 템플릿 불필요
        report_type = request.report_spec.get("report_type") if request.report_spec else None
        if report_type != "document":
            missing.append("template")
    return missing


# 기존 코드 호환성을 위한 alias
# 기존: ConversationState.IDLE → 새: ConversationState.COLLECTING
# 기존: ConversationState.FILE_READY → 새: ConversationState.COMPLETED
IDLE = ConversationState.COLLECTING
TEMPLATE_SELECTION = ConversationState.COLLECTING
TEMPLATE_CUSTOMIZE = ConversationState.COLLECTING
DATA_COLLECTION = ConversationState.COLLECTING
REPORT_GENERATION = ConversationState.GENERATING
FORMAT_SELECTION = ConversationState.COMPLETED
FILE_READY = ConversationState.COMPLETED
REVISION = ConversationState.GENERATING


# ============================================================================
# 사용 예제
# ============================================================================

def _example_usage():
    """
    새로운 ReportRequestState 사용 예제
    
    이 함수는 실행되지 않으며, 문서화 목적으로만 존재합니다.
    """
    
    # 1. 기본 보고서 요청 생성
    request = ReportRequestState()
    request.data_source = "hackernews_top_stories"
    request.data = {"stories": [...]}  # 수집된 데이터
    
    # 2. report_spec 설정 (확장 가능한 딕셔너리)
    request.report_spec = {
        "topic": "인기 게시물 분석",
        "template": "default",
        "format": "pdf",
        "filename": "hackernews_report",
        "language": "ko",  # 새 필드 추가 가능
        "page_size": "A4",  # 새 필드 추가 가능
    }
    
    # 3. 하위 호환성 - 기존 속성 접근 방식도 동작
    request.template = "executive"  # report_spec['template'] 설정
    request.format = "docx"  # report_spec['format'] 설정
    request.topic = "트렌드 분석"  # report_spec['topic'] 설정
    
    # ========================================================================
    # 4. 콘텐츠 요구사항 관리 - 대화형 시나리오
    # ========================================================================
    
    # 시나리오 1: 사용자가 이미지 추가 요청
    # User: "결론에 사진 하나 넣어줘"
    img_req = add_requirement(
        request,
        type="image",
        params={"count": 1, "style": "professional"},
        section="결론"
    )
    print(f"이미지 요구사항 추가: {img_req.id}")
    # State: [image(active)]
    
    # 시나리오 2: 사용자가 차트도 추가 요청
    # User: "분석 섹션에 막대 차트도 넣어줘"
    chart_req = add_requirement(
        request,
        type="chart",
        params={"chart_type": "bar", "data_field": "scores"},
        section="분석"
    )
    print(f"차트 요구사항 추가: {chart_req.id}")
    # State: [image(active), chart(active)]
    
    # 시나리오 3: 사용자가 마지막 요청 취소
    # User: "아 그건 빼줘"
    removed = remove_requirement(request)  # ID 없으면 가장 최근 것 제거
    print(f"제거된 요구사항: {removed.type} (ID: {removed.id})")
    # State: [image(active), chart(removed)]
    
    # 시나리오 4: 사용자가 이미지를 차트로 변경
    # User: "사진 말고 차트로 바꿔줘"
    new_req = update_requirement(
        request,
        new_type="chart",
        new_params={"chart_type": "line", "data_field": "trends"}
    )
    print(f"교체된 요구사항: {new_req.type} (ID: {new_req.id})")
    # State: [image(removed), chart(removed), chart(active)]
    
    # 시나리오 5: 사용자가 테이블 추가
    # User: "데이터 섹션에 표도 넣어줘"
    table_req = add_requirement(
        request,
        type="table",
        params={"columns": ["title", "score", "comments"]},
        section="데이터"
    )
    # State: [image(removed), chart(removed), chart(active), table(active)]
    
    # ========================================================================
    # 5. 요구사항 조회 및 검색
    # ========================================================================
    
    # 활성 요구사항만 조회
    active = request.get_active_requirements()
    print(f"활성 요구사항: {len(active)}개")  # 2개 (chart, table)
    
    # 타입별 검색
    charts = find_requirements(request, type="chart")
    print(f"차트 요구사항: {len(charts)}개")
    
    # 섹션별 검색
    conclusion_reqs = find_requirements(request, section="결론")
    print(f"결론 섹션 요구사항: {len(conclusion_reqs)}개")
    
    # 요약 정보
    summary = get_requirement_summary(request)
    print(f"요약: {summary}")
    # {
    #     "total": 4,
    #     "active": 2,
    #     "removed": 2,
    #     "by_type": {"chart": 1, "table": 1},
    #     "by_section": {"결론": 0, "분석": 0, "데이터": 1}
    # }
    
    # ========================================================================
    # 6. 특정 요구사항 업데이트 (ID 지정)
    # ========================================================================
    
    # 특정 차트의 파라미터 변경
    updated = update_requirement(
        request,
        req_id=new_req.id,
        new_params={"chart_type": "pie", "data_field": "categories"}
    )
    # 기존 차트는 removed, 새 차트는 active
    
    # ========================================================================
    # 7. 수정 작업 추가
    # ========================================================================
    
    # 섹션 편집
    edit_op = request.add_operation(
        type="edit_section",
        instruction="결론 부분을 더 상세하게 확장해주세요",
        section="결론"
    )
    
    # 콘텐츠 추가
    add_op = request.add_operation(
        type="add_content",
        instruction="주요 통계를 요약한 표를 추가해주세요",
        section="요약",
        params={"content_type": "table"}
    )
    
    # 대기 중인 작업 조회
    pending_ops = request.get_pending_operations()
    print(f"대기 중인 작업: {len(pending_ops)}개")
    
    # 작업 완료 처리
    request.complete_operation(edit_op.id)
    
    # ========================================================================
    # 8. 최종 상태 예제
    # ========================================================================
    
    example_state = {
        "data_source": "hackernews_top_stories",
        "data": {"stories": [...]},
        "report_spec": {
            "topic": "트렌드 분석",
            "template": "executive",
            "format": "docx",
            "filename": "hackernews_report",
            "language": "ko",
            "page_size": "A4"
        },
        "content_requirements": [
            {
                "id": "req_a1b2c3d4",
                "type": "image",
                "section": "결론",
                "params": {"count": 1, "style": "professional"},
                "status": "removed"  # 사용자가 "그건 빼줘"로 제거
            },
            {
                "id": "req_e5f6g7h8",
                "type": "chart",
                "section": "분석",
                "params": {"chart_type": "bar", "data_field": "scores"},
                "status": "removed"  # 사용자가 "그건 빼줘"로 제거
            },
            {
                "id": "req_i9j0k1l2",
                "type": "chart",
                "section": "결론",
                "params": {"chart_type": "line", "data_field": "trends"},
                "status": "removed"  # 사용자가 "차트로 바꿔줘"로 교체됨
            },
            {
                "id": "req_m3n4o5p6",
                "type": "chart",
                "section": "결론",
                "params": {"chart_type": "pie", "data_field": "categories"},
                "status": "active"  # 최종 활성 차트
            },
            {
                "id": "req_q7r8s9t0",
                "type": "table",
                "section": "데이터",
                "params": {"columns": ["title", "score", "comments"]},
                "status": "active"  # 활성 테이블
            }
        ],
        "operations": [
            {
                "id": "op_u1v2w3x4",
                "type": "edit_section",
                "instruction": "결론 부분을 더 상세하게 확장해주세요",
                "section": "결론",
                "params": {},
                "status": "completed",
                "created_at": "2026-03-10T10:30:00"
            },
            {
                "id": "op_y5z6a7b8",
                "type": "add_content",
                "instruction": "주요 통계를 요약한 표를 추가해주세요",
                "section": "요약",
                "params": {"content_type": "table"},
                "status": "pending",
                "created_at": "2026-03-10T10:31:00"
            }
        ]
    }
    
    return example_state
