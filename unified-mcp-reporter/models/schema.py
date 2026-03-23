from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Column:
    """컬럼 메타데이터"""
    name: str
    dtype: str
    sample_values: list[Any] = field(default_factory=list)


@dataclass
class ReportSection:
    """
    보고서 섹션 (최대 2단계 계층 구조 지원)

    - level 1: 장(chapter) 수준 섹션
    - level 2: 절(sub-section) 수준 섹션 (children으로 표현)

    analytical 보고서: level 1만 사용 (기존과 동일)
    document 보고서: level 1 + level 2 사용 (계층 구조)
    """
    heading: str
    level: int = 1
    content: str = ""
    description: str = ""
    elements: list[dict] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    charts: list[dict] = field(default_factory=list)
    children: list["ReportSection"] = field(default_factory=list)

    def to_dict(self) -> dict:
        """JSON 직렬화용 dict 변환"""
        d = {
            "heading": self.heading,
            "level": self.level,
            "content": self.content,
            "elements": self.elements,
            "tables": self.tables,
            "charts": self.charts,
        }
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "ReportSection":
        """dict에서 ReportSection 인스턴스 생성 (재귀)"""
        children_data = data.get("children", [])
        children = [cls.from_dict(c) for c in children_data if isinstance(c, dict)]
        return cls(
            heading=data.get("heading") or data.get("title") or data.get("name", ""),
            level=data.get("level", 1),
            content=data.get("content", ""),
            description=data.get("description", ""),
            elements=data.get("elements", []),
            tables=data.get("tables", []),
            charts=data.get("charts", []),
            children=children,
        )

    def flatten(self) -> list["ReportSection"]:
        """
        계층 구조를 flat 리스트로 변환 (자신 + children 순서)
        exporter에서 순차 렌더링 시 사용
        """
        result = [self]
        for child in self.children:
            result.extend(child.flatten())
        return result


@dataclass
class NormalizedDataset:
    """정규화된 데이터셋 - 모든 커넥터의 공통 출력 형식"""
    source: str
    columns: list[Column]
    rows: list[dict]
    metadata: dict = field(default_factory=dict)


@dataclass
class AnalysisResult:
    """분석 결과"""
    row_count: int
    column_count: int
    column_stats: dict[str, dict]
    missing_values: dict[str, int]
    insights: list[str]
    metadata: dict = field(default_factory=dict)


@dataclass
class InsightResult:
    """자연어 인사이트 분석 결과"""
    topic: str  # 데이터의 주제 (한 문장)
    summary: str  # 데이터 전체 요약 (3~5문장)
    key_insights: list[str]  # 핵심 인사이트 목록
    trends: list[str]  # 발견된 트렌드나 패턴
    anomalies: list[str]  # 이상값 또는 주목할 점
    implications: list[str]  # 이 데이터로부터 얻을 수 있는 시사점
