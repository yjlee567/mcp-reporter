"""
PDF Exporter
구조화된 JSON을 PDF 문서로 변환
"""
from .base import BaseExporter
from .chart_generator import get_chart_generator
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image
)
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import io
import os
import sys


class PdfExporter(BaseExporter):
    """PDF 형식 Exporter"""
    
    def can_handle(self, format: str) -> bool:
        """PDF 형식 처리 가능"""
        return format.lower() == "pdf"
    
    def export(self, report_data: dict) -> bytes:
        """
        구조화된 JSON을 PDF로 변환
        
        Args:
            report_data: 구조화된 보고서 JSON
        
        Returns:
            PDF 파일의 바이트 데이터
        """
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            rightMargin=20*mm,
            leftMargin=20*mm,
            topMargin=20*mm,
            bottomMargin=20*mm
        )
        
        # 한글 폰트 등록
        korean_font = self._register_korean_font()
        
        # 스타일 정의
        styles = getSampleStyleSheet()
        
        # 커스텀 스타일 정의
        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Title"],
            fontName=korean_font,
            fontSize=18,
            spaceAfter=6
        )
        
        h1_style = ParagraphStyle(
            "CustomH1",
            parent=styles["Heading1"],
            fontName=korean_font,
            fontSize=14,
            spaceAfter=4
        )
        
        h2_style = ParagraphStyle(
            "CustomH2",
            parent=styles["Heading2"],
            fontName=korean_font,
            fontSize=12,
            spaceAfter=4
        )
        
        body_style = ParagraphStyle(
            "CustomBody",
            parent=styles["Normal"],
            fontName=korean_font,
            fontSize=10,
            spaceAfter=6,
            leading=16
        )
        
        story = []
        
        # 제목
        story.append(Paragraph(report_data["title"], title_style))
        story.append(Spacer(1, 6*mm))
        
        # 섹션별 내용
        heading_styles = {1: h1_style, 2: h2_style}
        
        def _render_section(section: dict):
            """섹션을 재귀적으로 렌더링 (children 지원)"""
            level = section.get("level", 1)
            heading_style = heading_styles.get(level, h1_style)
            
            # 섹션 제목 (안전하게 접근, title 우선)
            heading = section.get("title") or section.get("heading") or section.get("name", "제목 없음")
            story.append(Paragraph(heading, heading_style))
            story.append(Spacer(1, 2*mm))
            
            # elements 기반 렌더링
            elements = section.get("elements", [])
            
            if elements:
                # elements 배열을 순서대로 렌더링
                for element in elements:
                    try:
                        elem_type = element.get("type")
                        
                        if elem_type == "text":
                            # 텍스트 문단
                            value = element.get("value", "")
                            if value:
                                story.append(Paragraph(value, body_style))
                                story.append(Spacer(1, 2*mm))
                        
                        elif elem_type == "table":
                            # 표 삽입
                            table_index = element.get("index", 0)
                            tables = section.get("tables", [])
                            
                            if table_index < len(tables):
                                table_data = tables[table_index]
                                headers = table_data.get("headers", [])
                                rows = table_data.get("rows", [])
                                
                                if headers and rows:
                                    table_content = [headers] + rows
                                    t = Table(table_content, repeatRows=1)
                                    t.setStyle(TableStyle([
                                        ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                                        ("FONTNAME", (0, 0), (-1, -1), korean_font),
                                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                                        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                                        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                                         [colors.white, colors.lightyellow])
                                    ]))
                                    
                                    story.append(Spacer(1, 2*mm))
                                    story.append(t)
                                    story.append(Spacer(1, 3*mm))
                        
                        elif elem_type == "chart":
                            # 차트 삽입
                            chart_index = element.get("index", 0)
                            charts = section.get("charts", [])
                            
                            if chart_index < len(charts):
                                chart_config = charts[chart_index]
                                
                                # 차트 데이터 결정
                                chart_data = chart_config.get("data")
                                
                                if not chart_data:
                                    # data가 없으면 table_index 사용
                                    table_index = chart_config.get("table_index", 0)
                                    tables = section.get("tables", [])
                                    
                                    if table_index < len(tables):
                                        table_data = tables[table_index]
                                        chart_data = {
                                            "labels": [str(row[0]) for row in table_data.get("rows", [])],
                                            "values": [row[1] if len(row) > 1 else 0 for row in table_data.get("rows", [])]
                                        }
                                
                                if chart_data:
                                    try:
                                        chart_generator = get_chart_generator()
                                        img_buffer = chart_generator.generate(chart_config, chart_data)
                                        img = Image(img_buffer, width=150*mm, height=100*mm)
                                        story.append(Spacer(1, 3*mm))
                                        story.append(img)
                                        
                                        chart_title = chart_config.get("title", "")
                                        if chart_title:
                                            caption_style = ParagraphStyle(
                                                "ChartCaption",
                                                parent=body_style,
                                                fontSize=9,
                                                textColor=colors.grey,
                                                alignment=1
                                            )
                                            story.append(Paragraph(chart_title, caption_style))
                                        
                                        story.append(Spacer(1, 3*mm))
                                    except Exception as e:
                                        print(f"⚠️  차트 생성 실패: {e}", file=sys.stderr)
                        
                        elif elem_type == "image":
                            # 이미지 삽입
                            image_url = element.get("url")  # artifacts 방식
                            caption = element.get("caption", "")
                            
                            if not image_url:
                                # 기존 index 방식
                                image_index = element.get("index", 0)
                                images = section.get("images", [])
                                
                                if image_index < len(images):
                                    image_data = images[image_index]
                                    image_url = image_data.get("url")
                                    caption = image_data.get("caption", "")
                            
                            if image_url:
                                try:
                                    # URL에서 이미지 다운로드
                                    import requests
                                    
                                    response = requests.get(image_url, timeout=10)
                                    if response.status_code == 200:
                                        img_buffer = io.BytesIO(response.content)
                                        img = Image(img_buffer, width=120*mm, height=90*mm)
                                        story.append(Spacer(1, 3*mm))
                                        story.append(img)
                                        
                                        if caption:
                                            caption_style = ParagraphStyle(
                                                "ImageCaption",
                                                parent=body_style,
                                                fontSize=9,
                                                textColor=colors.grey,
                                                alignment=1
                                            )
                                            story.append(Paragraph(caption, caption_style))
                                        
                                        story.append(Spacer(1, 3*mm))
                                    else:
                                        story.append(Paragraph("[이미지 다운로드 실패]", body_style))
                                except Exception as e:
                                    print(f"⚠️  이미지 다운로드 실패: {e}", file=sys.stderr)
                                    story.append(Paragraph("[이미지 다운로드 실패]", body_style))
                            else:
                                # URL이 없으면 에러 메시지
                                error_msg = element.get("error", "이미지 생성 실패")
                                story.append(Paragraph(f"[{error_msg}]", body_style))
                    
                    except Exception as e:
                        print(f"⚠️  element 처리 실패: {e}", file=sys.stderr)
                        continue
            
            else:
                # elements가 없으면 content로 폴백
                content = section.get("content", "")
                if content:
                    story.append(Paragraph(content, body_style))
            
            story.append(Spacer(1, 4*mm))
            
            # children 재귀 렌더링
            for child in section.get("children", []):
                if isinstance(child, dict):
                    _render_section(child)
        
        for section in report_data.get("sections", []):
            _render_section(section)
        
        doc.build(story)
        return buf.getvalue()

    
    def _register_korean_font(self) -> str:
        """
        한글 폰트 등록 (reportlab용)
        
        우선순위:
        1. 프로젝트 내 폰트: {프로젝트루트}/fonts/NanumGothic.ttf
        2. OS별 시스템 폰트
        3. 모두 없으면 에러 발생
        
        Returns:
            등록된 폰트 이름
        
        Raises:
            RuntimeError: 한글 폰트를 찾을 수 없는 경우
        """
        # 프로젝트 루트 경로 찾기 (unified-mcp-reporter 폴더의 상위)
        current_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(os.path.dirname(current_dir))
        
        # 우선순위별 폰트 경로 정의
        font_candidates = [
            # 1순위: 프로젝트 내 폰트
            {
                "path": os.path.join(project_root, "fonts", "NanumGothic.ttf"),
                "type": "ttf",
                "description": "프로젝트 폰트"
            },
            # 2순위: OS별 시스템 폰트
            {
                "path": "/System/Library/Fonts/AppleSDGothicNeo.ttc",
                "type": "ttc",
                "description": "macOS 시스템 폰트"
            },
            {
                "path": "C:\\Windows\\Fonts\\malgun.ttf",
                "type": "ttf",
                "description": "Windows 시스템 폰트"
            },
            {
                "path": "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                "type": "ttf",
                "description": "Linux 시스템 폰트"
            }
        ]
        
        # 폰트 탐색 및 등록
        for candidate in font_candidates:
            font_path = candidate["path"]
            font_type = candidate["type"]
            description = candidate["description"]
            
            if os.path.exists(font_path):
                try:
                    # reportlab에 폰트 등록
                    if font_type == "ttc":
                        pdfmetrics.registerFont(
                            TTFont("Korean", font_path, subfontIndex=0)
                        )
                    else:
                        pdfmetrics.registerFont(TTFont("Korean", font_path))
                    
                    print(f"✓ 한글 폰트 로드: {font_path} ({description})", 
                          file=sys.stderr)
                    return "Korean"
                
                except Exception as e:
                    print(f"⚠️  폰트 등록 실패 ({font_path}): {e}", 
                          file=sys.stderr)
                    continue
        
        # 모든 폰트를 찾지 못한 경우 에러 발생
        error_msg = (
            "PDF 생성 실패: 한글 폰트를 찾을 수 없습니다.\n"
            f"프로젝트 루트의 fonts/ 폴더에 NanumGothic.ttf를 넣어주세요.\n"
            f"경로: {os.path.join(project_root, 'fonts', 'NanumGothic.ttf')}\n"
            "다운로드: https://fonts.google.com/specimen/Nanum+Gothic"
        )
        raise RuntimeError(error_msg)
    
    def get_media_type(self) -> str:
        """MIME 타입 반환"""
        return "application/pdf"
