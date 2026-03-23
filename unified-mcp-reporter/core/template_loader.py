"""
템플릿 로드 및 관리 모듈
보고서 템플릿 파일 로드, 목록 조회 담당
"""
import sys
import json
from pathlib import Path


class TemplateLoader:
    """
    템플릿 로드 및 관리 클래스
    
    역할:
    - 템플릿 JSON 파일 로드
    - 사용 가능한 템플릿 목록 조회
    - 템플릿 파일 경로 관리
    """
    
    def __init__(self, templates_dir: Path = None):
        """
        Args:
            templates_dir: 템플릿 디렉토리 경로 (None이면 기본 경로 사용)
        """
        if templates_dir is None:
            # 기본 경로: core/ 폴더의 상위 폴더의 templates/
            self.templates_dir = Path(__file__).parent.parent / "templates"
        else:
            self.templates_dir = templates_dir
    
    def load_template(self, template_id: str) -> dict:
        """
        템플릿 JSON 파일 로드
        
        Args:
            template_id: 템플릿 ID (예: "default", "executive")
        
        Returns:
            템플릿 딕셔너리
        
        Raises:
            FileNotFoundError: 템플릿 파일이 없는 경우
        """
        template_path = self.templates_dir / f"{template_id}.json"
        
        if not template_path.exists():
            raise FileNotFoundError(f"템플릿을 찾을 수 없습니다: {template_id}")
        
        with open(template_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def list_available_templates(self) -> list[dict]:
        """
        사용 가능한 템플릿 목록 조회
        
        Returns:
            템플릿 정보 리스트
        """
        templates = []
        
        if not self.templates_dir.exists():
            return templates
        
        for template_file in self.templates_dir.glob("*.json"):
            try:
                with open(template_file, 'r', encoding='utf-8') as f:
                    template_data = json.load(f)
                    templates.append({
                        "id": template_data.get("id", template_file.stem),
                        "name": template_data.get("name", template_file.stem),
                        "description": template_data.get("description", ""),
                        "suitable_for": template_data.get("suitable_for", [])
                    })
            except Exception as e:
                print(f"⚠️  템플릿 로드 실패: {template_file.name} - {e}", file=sys.stderr)
        
        return templates
