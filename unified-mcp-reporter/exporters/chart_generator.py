"""
차트 생성 공통 모듈
matplotlib을 사용하여 다양한 타입의 차트 이미지 생성
"""
import matplotlib
matplotlib.use('Agg')  # GUI 없이 사용
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import io
import os
import sys
from typing import Dict, List, Callable


class ChartGenerator:
    """
    차트 이미지 생성기
    
    확장 가능한 구조:
    - 새 차트 타입 추가 시 _CHART_RENDERERS에 등록
    - 각 차트 타입별 렌더링 메서드 구현
    """
    
    # 차트 타입별 렌더링 메서드 매핑
    _CHART_RENDERERS: Dict[str, Callable] = {}
    
    def __init__(self):
        """차트 생성기 초기화"""
        self._korean_font = None
        
        # 차트 렌더러 등록
        self._register_renderers()
    
    def _register_renderers(self):
        """차트 타입별 렌더링 메서드 등록"""
        self._CHART_RENDERERS = {
            "bar": self._render_bar_chart,
            "line": self._render_line_chart,
            "pie": self._render_pie_chart
        }
    
    def generate(self, chart_config: dict, chart_data: dict) -> io.BytesIO:
        """
        차트 이미지 생성
        
        Args:
            chart_config: 차트 설정
                {
                    "type": str,  # bar, line, pie
                    "title": str,
                    "x_label": str,  # optional
                    "y_label": str   # optional
                }
            chart_data: 차트 데이터
                {
                    "labels": List[str],
                    "values": List[Union[int, float, str]]
                }
        
        Returns:
            차트 이미지 BytesIO
        
        Raises:
            ValueError: 차트 데이터가 없거나 지원하지 않는 차트 타입인 경우
        """
        # 한글 폰트 설정
        self._setup_korean_font()
        
        # 차트 설정 추출
        chart_type = chart_config.get("type", "bar")
        title = chart_config.get("title", "차트")
        x_label = chart_config.get("x_label", "")
        y_label = chart_config.get("y_label", "")
        
        # 차트 데이터 추출 및 검증
        labels = chart_data.get("labels", [])
        values = chart_data.get("values", [])
        
        if not labels or not values:
            raise ValueError("차트 생성을 위한 데이터가 없습니다")
        
        # 값을 숫자로 변환
        numeric_values = self._convert_to_numeric(values)
        
        # 차트 타입 검증
        if chart_type not in self._CHART_RENDERERS:
            raise ValueError(f"지원하지 않는 차트 타입: {chart_type}")
        
        # 차트 생성
        fig, ax = plt.subplots(figsize=(8, 5))
        
        # 차트 타입별 렌더링
        renderer = self._CHART_RENDERERS[chart_type]
        renderer(ax, labels, numeric_values, x_label, y_label)
        
        # 차트 제목 설정
        ax.set_title(title, fontsize=14, pad=20)
        plt.tight_layout()
        
        # 이미지를 메모리에 저장
        img_buffer = io.BytesIO()
        plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        img_buffer.seek(0)
        
        return img_buffer
    
    def _convert_to_numeric(self, values: List) -> List[float]:
        """
        값을 숫자로 변환
        
        Args:
            values: 원본 값 리스트 (문자열, 숫자 혼합 가능)
        
        Returns:
            숫자로 변환된 리스트
        """
        numeric_values = []
        for val in values:
            try:
                if isinstance(val, str):
                    # 쉼표, 퍼센트 기호 제거 후 변환
                    val_str = val.replace(',', '').replace('%', '').strip()
                    numeric_values.append(float(val_str))
                else:
                    numeric_values.append(float(val))
            except (ValueError, TypeError):
                # 변환 실패 시 0으로 처리
                numeric_values.append(0)
        
        return numeric_values
    
    def _render_bar_chart(self, ax, labels: List[str], values: List[float], 
                          x_label: str, y_label: str):
        """막대 차트 렌더링"""
        ax.bar(labels, values)
        ax.set_xlabel(x_label)
        ax.set_ylabel(y_label)
        plt.xticks(rotation=45, ha='right')
    
    def _render_line_chart(self, ax, labels: List[str], values: List[float],
                           x_label: str, y_label: str):
        """선 차트 렌더링"""
        ax.plot(labels, values, marker='o')
        ax.set_xlabel(x_label)
        ax.set_ylabel(y_label)
        plt.xticks(rotation=45, ha='right')
        ax.grid(True, alpha=0.3)
    
    def _render_pie_chart(self, ax, labels: List[str], values: List[float],
                          x_label: str, y_label: str):
        """파이 차트 렌더링"""
        ax.pie(values, labels=labels, autopct='%1.1f%%', startangle=90)
        ax.axis('equal')
    
    def _setup_korean_font(self) -> str:
        """
        한글 폰트 설정 (matplotlib용)
        
        우선순위:
        1. 프로젝트 내 폰트: {프로젝트루트}/fonts/NanumGothic.ttf
        2. OS별 시스템 폰트
        3. 모두 없으면 기본 폰트 사용
        
        Returns:
            폰트 이름
        """
        if self._korean_font:
            return self._korean_font
        
        # 프로젝트 루트 경로 찾기 (unified-mcp-reporter 폴더의 상위)
        current_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(os.path.dirname(current_dir))
        
        # 우선순위별 폰트 경로 정의
        font_candidates = [
            # 1순위: 프로젝트 내 폰트
            {
                "path": os.path.join(project_root, "fonts", "NanumGothic.ttf"),
                "name": "NanumGothic",
                "description": "프로젝트 폰트"
            },
            # 2순위: OS별 시스템 폰트
            {
                "path": "/System/Library/Fonts/AppleSDGothicNeo.ttc",
                "name": "Apple SD Gothic Neo",
                "description": "macOS 시스템 폰트"
            },
            {
                "path": "C:\\Windows\\Fonts\\malgun.ttf",
                "name": "Malgun Gothic",
                "description": "Windows 시스템 폰트"
            },
            {
                "path": "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                "name": "NanumGothic",
                "description": "Linux 시스템 폰트"
            }
        ]
        
        # 폰트 탐색 및 등록
        for candidate in font_candidates:
            font_path = candidate["path"]
            font_name = candidate["name"]
            description = candidate["description"]
            
            if os.path.exists(font_path):
                try:
                    # matplotlib에 폰트 등록
                    fm.fontManager.addfont(font_path)
                    plt.rcParams['font.family'] = font_name
                    plt.rcParams['axes.unicode_minus'] = False  # 마이너스 기호 깨짐 방지
                    
                    self._korean_font = font_name
                    print(f"✓ 한글 폰트 로드 (matplotlib): {font_path} ({description})", 
                          file=sys.stderr)
                    return font_name
                
                except Exception as e:
                    print(f"⚠️  폰트 등록 실패 ({font_path}): {e}", 
                          file=sys.stderr)
                    continue
        
        # 폰트를 찾지 못한 경우 기본 폰트 사용
        print(f"⚠️  한글 폰트를 찾을 수 없음, 기본 폰트 사용 (차트 한글 깨질 수 있음)", 
              file=sys.stderr)
        self._korean_font = "sans-serif"
        return self._korean_font


# 싱글톤 인스턴스 (모듈 레벨에서 재사용)
_chart_generator_instance = None


def get_chart_generator() -> ChartGenerator:
    """
    ChartGenerator 싱글톤 인스턴스 반환
    
    Returns:
        ChartGenerator 인스턴스
    """
    global _chart_generator_instance
    
    if _chart_generator_instance is None:
        _chart_generator_instance = ChartGenerator()
    
    return _chart_generator_instance
