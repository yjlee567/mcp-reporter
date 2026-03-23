"""
마크다운 Exporter
구조화된 JSON을 마크다운으로 변환
"""
from .base import BaseExporter


class MdExporter(BaseExporter):
    """마크다운 형식 Exporter"""
    
    def can_handle(self, format: str) -> bool:
        """마크다운 형식 처리 가능"""
        return format.lower() in ["md", "markdown"]
    
    def export(self, report_data: dict) -> bytes:
        """
        구조화된 JSON을 마크다운으로 변환
        
        Args:
            report_data: 구조화된 보고서 JSON
        
        Returns:
            UTF-8 인코딩된 마크다운 바이트 데이터
        """
        lines = []
        
        # 제목
        lines.append(f"# {report_data['title']}\n")
        
        # 섹션
        def _render_table(table: dict):
            """tables 배열의 테이블을 마크다운 형식으로 렌더링"""
            headers = table.get('headers', [])
            rows = table.get('rows', [])
            
            if headers:
                lines.append("| " + " | ".join(str(h) for h in headers) + " |")
                lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
                
                for row in rows:
                    lines.append("| " + " | ".join(str(v) for v in row) + " |")
                
                lines.append("")
        
        def _render_section(section: dict):
            """섹션을 재귀적으로 렌더링 (elements 기반, children 지원)"""
            # 섹션 제목 (안전하게 접근, title 우선)
            prefix = "#" * (section.get('level', 1) + 1)
            heading = section.get('title') or section.get('heading') or section.get('name', '제목 없음')
            lines.append(f"{prefix} {heading}\n")
            
            elements = section.get('elements', [])
            tables = section.get('tables', [])
            
            if elements:
                # elements 기반 렌더링: 텍스트와 표를 올바른 순서로 배치
                for element in elements:
                    elem_type = element.get('type')
                    
                    if elem_type == 'text':
                        value = element.get('value', '')
                        if value:
                            lines.append(value)
                            lines.append("")
                    
                    elif elem_type == 'table':
                        table_index = element.get('index', 0)
                        if table_index < len(tables):
                            _render_table(tables[table_index])
                    
                    elif elem_type == 'chart':
                        # 차트는 마크다운에서 텍스트로 표현
                        charts = section.get('charts', [])
                        chart_index = element.get('index', 0)
                        if chart_index < len(charts):
                            chart = charts[chart_index]
                            chart_title = chart.get('title', '')
                            if chart_title:
                                lines.append(f"*[차트: {chart_title}]*")
                                lines.append("")
                    
                    elif elem_type == 'image':
                        url = element.get('url', '')
                        caption = element.get('caption', '')
                        if url:
                            lines.append(f"![{caption}]({url})")
                            lines.append("")
                
                # elements에서 참조되지 않은 나머지 tables 렌더링
                referenced_indices = {
                    e.get('index', 0) for e in elements if e.get('type') == 'table'
                }
                for idx, table in enumerate(tables):
                    if idx not in referenced_indices:
                        _render_table(table)
            else:
                # elements가 없으면 content + tables로 폴백
                content = section.get('content', '')
                if content:
                    lines.append(content)
                    lines.append("")
                
                for table in tables:
                    _render_table(table)
            
            # children 재귀 렌더링
            for child in section.get('children', []):
                if isinstance(child, dict):
                    _render_section(child)
        
        for section in report_data.get('sections', []):
            _render_section(section)
        
        return "\n".join(lines).encode("utf-8")
    
    def get_media_type(self) -> str:
        """MIME 타입 반환"""
        return "text/markdown; charset=utf-8"
