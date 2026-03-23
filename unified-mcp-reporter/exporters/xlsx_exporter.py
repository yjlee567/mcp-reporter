"""
XLSX Exporter
구조화된 JSON을 엑셀 스프레드시트로 변환
"""
from .base import BaseExporter
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from io import BytesIO


class XlsxExporter(BaseExporter):
    """XLSX 형식 Exporter"""
    
    def can_handle(self, format: str) -> bool:
        """XLSX 형식 처리 가능"""
        return format.lower() in ["xlsx", "excel"]
    
    def export(self, report_data: dict) -> bytes:
        """
        구조화된 JSON을 XLSX로 변환
        
        섹션별로 시트 분리:
        - 첫 시트: 요약 정보
        - 이후 시트: 각 섹션 (표가 있으면 표 데이터 포함)
        
        Args:
            report_data: 구조화된 보고서 JSON
        
        Returns:
            XLSX 파일의 바이트 데이터
        """
        wb = Workbook()
        
        # 요약 시트
        ws_summary = wb.active
        ws_summary.title = "요약"
        
        # 제목
        ws_summary["A1"] = report_data['title']
        ws_summary["A1"].font = Font(bold=True, size=14)
        
        # 메타데이터
        metadata = report_data.get('metadata', {})
        ws_summary["A2"] = f"작성일: {metadata.get('created_at', '')}"
        ws_summary["A3"] = f"출처: {metadata.get('source', '')}"
        ws_summary["A4"] = metadata.get('summary', '')
        
        # 열 너비 조정
        ws_summary.column_dimensions['A'].width = 80
        
        # 섹션별 시트
        for section in report_data.get('sections', []):
            # 섹션 제목 (안전하게 접근, title 우선)
            heading = section.get('title') or section.get('heading') or section.get('name', '제목 없음')
            
            # 시트명 정리 (엑셀 시트명 제약: 31자, 특수문자 제거)
            sheet_name = self._sanitize_sheet_name(heading)
            ws = wb.create_sheet(title=sheet_name)
            
            # 섹션 제목
            ws["A1"] = heading
            ws["A1"].font = Font(bold=True, size=12)
            ws["A1"].fill = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            
            current_row = 3  # 시작 행 (제목 다음)
            
            # elements 기반 렌더링
            elements = section.get('elements', [])
            
            if elements:
                # elements 배열을 순서대로 렌더링
                for element in elements:
                    try:
                        elem_type = element.get('type')
                        
                        if elem_type == 'text':
                            # 텍스트 추가
                            value = element.get('value', '')
                            if value:
                                ws.cell(row=current_row, column=1, value=value)
                                ws.cell(row=current_row, column=1).alignment = Alignment(wrap_text=True, vertical='top')
                                current_row += 2  # 다음 요소를 위한 간격
                        
                        elif elem_type == 'table':
                            # 표 삽입
                            table_index = element.get('index', 0)
                            tables = section.get('tables', [])
                            
                            if table_index < len(tables):
                                table_data = tables[table_index]
                                headers = table_data.get('headers', [])
                                rows = table_data.get('rows', [])
                                
                                if headers and rows:
                                    # 헤더
                                    for col_idx, header in enumerate(headers, start=1):
                                        cell = ws.cell(row=current_row, column=col_idx, value=header)
                                        cell.font = Font(bold=True)
                                        cell.fill = PatternFill(start_color="EEEEEE", end_color="EEEEEE", fill_type="solid")
                                    
                                    # 데이터 행
                                    for row_idx, row in enumerate(rows, start=1):
                                        for col_idx, value in enumerate(row, start=1):
                                            # 숫자 변환 시도
                                            cell_value = value
                                            if isinstance(value, str):
                                                try:
                                                    clean_value = value.replace(',', '').replace('%', '').strip()
                                                    cell_value = float(clean_value)
                                                except (ValueError, AttributeError):
                                                    cell_value = value
                                            
                                            ws.cell(row=current_row + row_idx, column=col_idx, value=cell_value)
                                    
                                    # 열 너비 자동 조정
                                    for col_idx in range(1, len(headers) + 1):
                                        ws.column_dimensions[get_column_letter(col_idx)].width = 20
                                    
                                    current_row += len(rows) + 2  # 표 다음 행
                        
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
                                        import sys
                                        print(f"[DEBUG] 차트 생성 시작: type={chart_config.get('type')}, title={chart_config.get('title')}", file=sys.stderr)
                                        
                                        chart = self._create_chart_from_data(
                                            chart_config=chart_config,
                                            chart_data=chart_data,
                                            ws=ws
                                        )
                                        
                                        if chart:
                                            chart_cell = f"A{current_row}"
                                            print(f"[DEBUG] 차트 삽입 위치: {chart_cell}", file=sys.stderr)
                                            ws.add_chart(chart, chart_cell)
                                            current_row += 15  # 차트 공간
                                            print(f"[DEBUG] 차트 삽입 완료", file=sys.stderr)
                                        else:
                                            print(f"[DEBUG] 차트 생성 실패 - chart 객체가 None", file=sys.stderr)
                                    
                                    except Exception as e:
                                        import sys
                                        import traceback
                                        print(f"⚠️  차트 생성 실패: {e}", file=sys.stderr)
                                        traceback.print_exc(file=sys.stderr)
                        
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
                                    from openpyxl.drawing.image import Image as XLImage
                                    
                                    response = requests.get(image_url, timeout=10)
                                    if response.status_code == 200:
                                        img_buffer = BytesIO(response.content)
                                        img = XLImage(img_buffer)
                                        
                                        # 이미지 크기 조정
                                        img.width = 400
                                        img.height = 300
                                        
                                        ws.add_image(img, f"A{current_row}")
                                        current_row += 20  # 이미지 공간
                                        
                                        if caption:
                                            ws.cell(row=current_row, column=1, value=caption)
                                            ws.cell(row=current_row, column=1).font = Font(italic=True, size=9)
                                            current_row += 2
                                    else:
                                        ws.cell(row=current_row, column=1, value="[이미지 다운로드 실패]")
                                        current_row += 2
                                except Exception as e:
                                    import sys
                                    print(f"⚠️  이미지 다운로드 실패: {e}", file=sys.stderr)
                                    ws.cell(row=current_row, column=1, value="[이미지 다운로드 실패]")
                                    current_row += 2
                            else:
                                # URL이 없으면 에러 메시지
                                error_msg = element.get('error', '이미지 생성 실패')
                                ws.cell(row=current_row, column=1, value=f"[{error_msg}]")
                                current_row += 2
                    
                    except Exception as e:
                        import sys
                        print(f"⚠️  element 처리 실패: {e}", file=sys.stderr)
                        continue
            
            else:
                # elements가 없으면 content로 폴백
                content = section.get('content', '')
                if content:
                    ws.cell(row=current_row, column=1, value=content)
                    ws.cell(row=current_row, column=1).alignment = Alignment(wrap_text=True, vertical='top')
            
            # 첫 열 너비
            ws.column_dimensions['A'].width = 80
        
        # BytesIO로 저장
        buffer = BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        
        return buffer.getvalue()

    
    def _create_chart_from_data(self, chart_config: dict, chart_data: dict, ws):
        """
        차트 데이터로부터 엑셀 네이티브 차트 생성
        
        Args:
            chart_config: 차트 설정 (type, title, x_label, y_label)
            chart_data: 차트 데이터 {"labels": [...], "values": [...]}
            ws: 워크시트
        
        Returns:
            Chart 객체 또는 None
        
        Note:
            엑셀 차트는 워크시트의 데이터를 참조해야 하므로
            chart_data를 임시로 워크시트에 쓰고 참조합니다.
        """
        import sys
        
        chart_type = chart_config.get("type", "bar")
        title = chart_config.get("title", "차트")
        x_label = chart_config.get("x_label", "")
        y_label = chart_config.get("y_label", "")
        
        labels = chart_data.get("labels", [])
        values = chart_data.get("values", [])
        
        if not labels or not values:
            print(f"[DEBUG] 차트 데이터 없음: labels={labels}, values={values}", file=sys.stderr)
            return None
        
        print(f"[DEBUG] 엑셀 차트 생성: {chart_type}, 데이터: {len(labels)}개 항목", file=sys.stderr)
        
        # 1단계: 차트 데이터를 워크시트의 빈 영역에 기록
        # 현재 사용 중인 마지막 열 찾기
        max_col = ws.max_column
        data_start_col = max_col + 2  # 2열 띄우기
        data_start_row = 1
        
        # 헤더 작성
        ws.cell(row=data_start_row, column=data_start_col, value="항목")
        ws.cell(row=data_start_row, column=data_start_col + 1, value="값")
        
        # 데이터 작성
        for i, (label, value) in enumerate(zip(labels, values), start=1):
            ws.cell(row=data_start_row + i, column=data_start_col, value=str(label))
            
            # 값을 숫자로 변환 시도
            try:
                if isinstance(value, str):
                    clean_value = value.replace(',', '').replace('%', '').strip()
                    numeric_value = float(clean_value)
                else:
                    numeric_value = float(value)
                ws.cell(row=data_start_row + i, column=data_start_col + 1, value=numeric_value)
            except (ValueError, TypeError):
                ws.cell(row=data_start_row + i, column=data_start_col + 1, value=value)
        
        # 2단계: 차트 타입에 따라 객체 생성
        if chart_type == "bar":
            chart = BarChart()
        elif chart_type == "line":
            chart = LineChart()
        elif chart_type == "pie":
            chart = PieChart()
        else:
            print(f"⚠️  지원하지 않는 차트 타입: {chart_type}", file=sys.stderr)
            return None
        
        # 3단계: Reference로 데이터 연결
        num_data_rows = len(labels)
        
        # 데이터 참조 (값 열, 헤더 포함)
        data = Reference(
            ws,
            min_col=data_start_col + 1,
            min_row=data_start_row,
            max_row=data_start_row + num_data_rows
        )
        
        # 카테고리 참조 (레이블 열, 헤더 제외)
        categories = Reference(
            ws,
            min_col=data_start_col,
            min_row=data_start_row + 1,
            max_row=data_start_row + num_data_rows
        )
        
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(categories)
        
        # 차트 제목 및 레이블 설정
        chart.title = title
        if chart_type != "pie":
            chart.x_axis.title = x_label
            chart.y_axis.title = y_label
        
        # 차트 크기 설정
        chart.width = 15
        chart.height = 10
        
        print(f"[DEBUG] 차트 생성 완료: {chart_type}, 데이터 범위: {data_start_col}:{data_start_row}-{data_start_col+1}:{data_start_row+num_data_rows}", file=sys.stderr)
        
        return chart
    
    def _sanitize_sheet_name(self, name: str) -> str:
        """
        엑셀 시트명 규칙에 맞게 정리
        
        - 최대 31자
        - 특수문자 제거: : \ / ? * [ ]
        """
        import re
        
        # 특수문자 제거
        name = re.sub(r'[:\\/\?\*\[\]]', '', name)
        
        # 최대 31자
        if len(name) > 31:
            name = name[:28] + "..."
        
        return name or "Sheet"
    
    def get_media_type(self) -> str:
        """MIME 타입 반환"""
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
