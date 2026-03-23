"""
Exporter 베이스 클래스
"""
from abc import ABC, abstractmethod


class BaseExporter(ABC):
    """
    보고서 Exporter 베이스 클래스
    
    새 형식 추가 방법:
    1. 이 클래스 상속
    2. can_handle() 구현
    3. export() 구현
    4. __init__.py의 EXPORTERS에 추가
    """
    
    @abstractmethod
    def can_handle(self, format: str) -> bool:
        """
        이 Exporter가 주어진 형식을 처리할 수 있는지 확인
        
        Args:
            format: 파일 형식 (md, docx, xlsx 등)
        
        Returns:
            처리 가능 여부
        """
        pass
    
    @abstractmethod
    def export(self, report_data: dict) -> bytes:
        """
        구조화된 JSON을 해당 형식으로 변환
        
        Args:
            report_data: generate_report의 report 필드 (구조화된 JSON)
                {
                    "title": str,
                    "sections": [
                        {
                            "heading": str,
                            "level": int,
                            "content": str,
                            "table": {  # optional
                                "headers": [str, ...],
                                "rows": [[str, ...], ...]
                            }
                        }
                    ],
                    "metadata": {
                        "created_at": str,
                        "source": str,
                        "data_count": int,
                        "summary": str
                    }
                }
        
        Returns:
            변환된 파일의 바이트 데이터
        """
        pass
    
    def get_media_type(self) -> str:
        """
        이 형식의 MIME 타입 반환
        
        Returns:
            MIME 타입 문자열
        """
        return "application/octet-stream"
