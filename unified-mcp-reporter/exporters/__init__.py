"""
보고서 Export 모듈
다양한 형식으로 보고서 변환 (마크다운, DOCX, XLSX, PDF)
"""
from .base import BaseExporter
from .md_exporter import MdExporter
from .docx_exporter import DocxExporter
from .xlsx_exporter import XlsxExporter
from .pdf_exporter import PdfExporter

# Exporter 레지스트리
EXPORTERS = [
    MdExporter(),
    DocxExporter(),
    XlsxExporter(),
    PdfExporter()
]


def get_exporter(format: str) -> BaseExporter:
    """
    형식에 맞는 Exporter 반환
    
    Args:
        format: 파일 형식 (md, docx, xlsx, pdf)
    
    Returns:
        BaseExporter 인스턴스
    
    Raises:
        ValueError: 지원하지 않는 형식
    """
    for exporter in EXPORTERS:
        if exporter.can_handle(format):
            return exporter
    
    raise ValueError(f"지원하지 않는 형식: {format}")


__all__ = [
    "BaseExporter",
    "MdExporter",
    "DocxExporter",
    "XlsxExporter",
    "PdfExporter",
    "get_exporter",
    "EXPORTERS"
]
