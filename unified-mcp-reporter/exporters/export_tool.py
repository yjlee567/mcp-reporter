"""
Export Tool
보고서를 다양한 형식으로 내보내기
"""
import json
import base64
from typing import Dict, Any
from . import get_exporter


async def export_report(arguments: Dict[str, Any]) -> str:
    """
    보고서 내보내기 Tool Handler
    
    Args:
        arguments: {
            "report_data": dict,  # 보고서 데이터
            "format": str,        # 출력 형식 (md, docx, xlsx, pdf)
            "filename": str       # 파일명 (확장자 제외)
        }
    
    Returns:
        JSON 문자열: {
            "file_data": str,      # base64 인코딩된 파일 데이터
            "filename": str,       # 전체 파일명 (확장자 포함)
            "media_type": str,     # MIME 타입
            "size": int            # 파일 크기 (바이트)
        }
        
        또는 에러 발생 시: {
            "error": str,          # 에러 메시지
            "type": str,           # 에러 타입
            "traceback": str       # 스택 트레이스 (optional)
        }
    """
    try:
        report_data = arguments["report_data"]
        export_format = arguments["format"]
        filename_base = arguments["filename"]
        
        # Exporter 가져오기
        exporter = get_exporter(export_format)
        
        # 파일 생성
        file_bytes = exporter.export(report_data)
        
        # Base64 인코딩
        file_data_b64 = base64.b64encode(file_bytes).decode('utf-8')
        
        # 결과 반환
        result = {
            "file_data": file_data_b64,
            "filename": f"{filename_base}.{export_format}",
            "media_type": exporter.get_media_type(),
            "size": len(file_bytes)
        }
        
        return json.dumps(result, ensure_ascii=False)
    
    except ValueError as e:
        # 지원하지 않는 형식
        return json.dumps({
            "error": str(e),
            "type": "ValueError"
        }, ensure_ascii=False)
    
    except Exception as e:
        # 기타 오류
        import traceback
        return json.dumps({
            "error": str(e),
            "type": type(e).__name__,
            "traceback": traceback.format_exc()
        }, ensure_ascii=False)


# Tool 정의 (MCP Tool 스키마)
EXPORT_TOOL_SCHEMA = {
    "name": "export_report",
    "description": (
        "보고서를 지정된 형식으로 내보내기.\n"
        "지원 형식: md, docx, xlsx, pdf\n"
        "반환: base64 인코딩된 파일 데이터 + 파일명 + MIME 타입"
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "report_data": {
                "type": "object",
                "description": "보고서 데이터 (구조화된 JSON)",
                "properties": {
                    "title": {"type": "string"},
                    "sections": {
                        "type": "array",
                        "items": {"type": "object"}
                    },
                    "metadata": {"type": "object"}
                },
                "required": ["title", "sections"]
            },
            "format": {
                "type": "string",
                "description": "출력 형식 (md, docx, xlsx, pdf)",
                "enum": ["md", "docx", "xlsx", "pdf"]
            },
            "filename": {
                "type": "string",
                "description": "파일명 (확장자 제외)"
            }
        },
        "required": ["report_data", "format", "filename"]
    }
}
