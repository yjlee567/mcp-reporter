"""
DOCX Exporter
구조화된 JSON을 워드 문서로 변환
"""
from .base import BaseExporter
from .chart_generator import get_chart_generator
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from io import BytesIO
import sys


class DocxExporter(BaseExporter):
    """DOCX 형식 Exporter"""
    
    def can_handle(self, format: str) -> bool:
        """DOCX 형식 처리 가능"""
        return format.lower() in ["docx", "word"]
    

    
    def export(self, report_data: dict) -> bytes:
        """
        구조화된 JSON을 DOCX로 변환
        
        Args:
            report_data: 구조화된 보고서 JSON
        
        Returns:
            DOCX 파일의 바이트 데이터
        """
        doc = Document()
        
        # 문서 제목
        title_heading = doc.add_heading(report_data['title'], level=0)
        title_heading.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        
        doc.add_paragraph()  # 빈 줄
        
        # 섹션
        def _render_section(section: dict):
            """섹션을 재귀적으로 렌더링 (children 지원)"""
            # 섹션 제목 (안전하게 접근, title 우선)
            level = section.get('level', 1)
            heading = section.get('title') or section.get('heading') or section.get('name', '제목 없음')
            doc.add_heading(heading, level=level)
            
            # elements 기반 렌더링
            elements = section.get('elements', [])
            
            if elements:
                # elements 배열을 순서대로 렌더링
                for element in elements:
                    try:
                        elem_type = element.get('type')
                        
                        if elem_type == 'text':
                            # 텍스트 문단
                            value = element.get('value', '')
                            if value:
                                doc.add_paragraph(value)
                        
                        elif elem_type == 'table':
                            # 표 삽입
                            table_index = element.get('index', 0)
                            tables = section.get('tables', [])
                            
                            if table_index < len(tables):
                                table_data = tables[table_index]
                                headers = table_data.get('headers', [])
                                rows = table_data.get('rows', [])
                                
                                if headers and rows:
                                    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
                                    table.style = 'Table Grid'
                                    
                                    # 헤더 행
                                    header_cells = table.rows[0].cells
                                    for i, header in enumerate(headers):
                                        header_cells[i].text = str(header)
                                        for paragraph in header_cells[i].paragraphs:
                                            for run in paragraph.runs:
                                                run.font.bold = True
                                    
                                    # 데이터 행
                                    for row_idx, row in enumerate(rows, start=1):
                                        row_cells = table.rows[row_idx].cells
                                        for col_idx, value in enumerate(row):
                                            row_cells[col_idx].text = str(value)
                                    
                                    doc.add_paragraph()  # 표 뒤 빈 줄
                        
                        elif elem_type == 'chart':
                            # 차트 삽입
                            chart_index = element.get('index', 0)
                            charts = section.get('charts', [])
                            
                            if chart_index < len(charts):
                                chart_config = charts[chart_index]
                                
                                # 차트 데이터 결정
                                chart_data = chart_config.get('data')
                                
                                if not chart_data:
                                    # data가 없으면 table_index 사용
                                    table_index = chart_config.get('table_index', 0)
                                    tables = section.get('tables', [])
                                    
                                    if table_index < len(tables):
                                        table_data = tables[table_index]
                                        chart_data = {
                                            'labels': [str(row[0]) for row in table_data.get('rows', [])],
                                            'values': [row[1] if len(row) > 1 else 0 for row in table_data.get('rows', [])]
                                        }
                                
                                if chart_data:
                                    try:
                                        chart_generator = get_chart_generator()
                                        img_buffer = chart_generator.generate(chart_config, chart_data)
                                        doc.add_picture(img_buffer, width=Inches(6))
                                        
                                        chart_title = chart_config.get("title", "")
                                        if chart_title:
                                            caption = doc.add_paragraph(chart_title)
                                            caption.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                                            for run in caption.runs:
                                                run.font.size = Pt(10)
                                                run.font.italic = True
                                        
                                        doc.add_paragraph()  # 차트 뒤 빈 줄
                                    except Exception as e:
                                        print(f"⚠️  차트 생성 실패: {e}", file=sys.stderr)
                        
                        elif elem_type == 'image':
                            # 이미지 삽입
                            image_url = element.get('url')  # artifacts 방식
                            caption = element.get('caption', '')
                            
                            if not image_url:
                                # 기존 index 방식
                                image_index = element.get('index', 0)
                                images = section.get('images', [])
                                
                                if image_index < len(images):
                                    image_data = images[image_index]
                                    image_url = image_data.get('url')
                                    caption = image_data.get('caption', '')
                            
                            if image_url:
                                try:
                                    # URL에서 이미지 다운로드
                                    import requests
                                    
                                    response = requests.get(image_url, timeout=10)
                                    if response.status_code == 200:
                                        img_buffer = BytesIO(response.content)
                                        doc.add_picture(img_buffer, width=Inches(5))
                                        
                                        if caption:
                                            cap_para = doc.add_paragraph(caption)
                                            cap_para.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
                                            for run in cap_para.runs:
                                                run.font.size = Pt(9)
                                                run.font.italic = True
                                        
                                        doc.add_paragraph()  # 이미지 뒤 빈 줄
                                    else:
                                        doc.add_paragraph("[이미지 다운로드 실패]")
                                except Exception as e:
                                    print(f"⚠️  이미지 다운로드 실패: {e}", file=sys.stderr)
                                    doc.add_paragraph("[이미지 다운로드 실패]")
                            else:
                                # URL이 없으면 에러 메시지
                                error_msg = element.get('error', '이미지 생성 실패')
                                doc.add_paragraph(f"[{error_msg}]")
                    
                    except Exception as e:
                        print(f"⚠️  element 처리 실패: {e}", file=sys.stderr)
                        continue
            
            else:
                # elements가 없으면 content로 폴백
                content = section.get('content', '')
                if content:
                    doc.add_paragraph(content)
            
            # children 재귀 렌더링
            for child in section.get('children', []):
                if isinstance(child, dict):
                    _render_section(child)
        
        for section in report_data.get('sections', []):
            _render_section(section)
        
        # BytesIO로 저장
        buffer = BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        
        return buffer.getvalue()
    
    def get_media_type(self) -> str:
        """MIME 타입 반환"""
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
