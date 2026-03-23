"""
LLM Provider 자동 로더
llm/ 디렉토리의 모든 Provider를 자동으로 발견하고 등록
"""
import importlib
import inspect
import sys
from pathlib import Path
from .llm_base import BaseLLMProvider
from .llm_registry import llm_registry


# 전역 transport 설정 (기본값: stdio)
_transport = "stdio"


def set_transport(transport: str):
    """전송 방식 설정 (stdio 또는 sse)"""
    global _transport
    _transport = transport


def _log(msg):
    """전송 방식에 따라 적절한 로그 출력"""
    if _transport == "stdio":
        print(msg, file=sys.stderr, flush=True)
    else:
        print(msg, flush=True)


class LLMLoader:
    """LLM Provider 자동 로더"""
    
    @staticmethod
    def load_providers():
        """llm/ 디렉토리에서 Provider 자동 로드"""
        llm_path = Path(__file__).parent.parent / "llm"
        
        if not llm_path.exists():
            _log("⚠️  llm 디렉토리가 없습니다")
            return
        
        _log("🔍 LLM Provider 스캔 중...")
        
        # llm 패키지의 모든 모듈 스캔
        for file_path in llm_path.glob("*_provider.py"):
            module_name = file_path.stem
            
            try:
                # 모듈 임포트
                module = importlib.import_module(f"llm.{module_name}")
                
                # BaseLLMProvider를 상속한 클래스 찾기
                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if issubclass(obj, BaseLLMProvider) and obj is not BaseLLMProvider:
                        llm_registry.register_provider(obj)
            
            except Exception as e:
                _log(f"  ❌ {module_name} 로드 실패: {e}")
        
        _log(f"✅ 사용 가능한 LLM Provider: {llm_registry.list_providers()}\n")
