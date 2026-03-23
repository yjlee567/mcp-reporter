"""
LLM Provider 레지스트리
동적으로 AI 모델 선택 및 관리
"""
import sys
from typing import Dict, Optional, Type
from .llm_base import BaseLLMProvider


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


class LLMRegistry:
    """
    LLM Provider 레지스트리
    프론트에서 요청한 모델을 동적으로 선택
    """
    
    def __init__(self):
        self._providers: Dict[str, Type[BaseLLMProvider]] = {}
        self._instances: Dict[str, BaseLLMProvider] = {}
    
    def register_provider(self, provider_class: Type[BaseLLMProvider]):
        """
        Provider 클래스 등록
        
        Args:
            provider_class: BaseLLMProvider를 상속한 클래스
        """
        # Provider 이름 추출 (클래스명에서)
        provider_name = provider_class.__name__.replace("Provider", "").lower()
        
        self._providers[provider_name] = provider_class
        _log(f"  ✅ LLM Provider 등록: {provider_name}")
    
    def get_provider(
        self,
        provider_name: str,
        model: str,
        api_key: str,
        **kwargs
    ) -> BaseLLMProvider:
        """
        Provider 인스턴스 가져오기 (캐싱)
        
        Args:
            provider_name: Provider 이름 (anthropic, openai, gemini 등)
            model: 모델명
            api_key: API 키
            **kwargs: 추가 설정
        
        Returns:
            BaseLLMProvider 인스턴스
        """
        cache_key = f"{provider_name}:{model}"
        
        # 캐시에 있으면 반환
        if cache_key in self._instances:
            return self._instances[cache_key]
        
        # Provider 클래스 찾기
        provider_class = self._providers.get(provider_name.lower())
        
        if not provider_class:
            raise ValueError(
                f"지원하지 않는 LLM Provider: {provider_name}\n"
                f"사용 가능한 Provider: {list(self._providers.keys())}"
            )
        
        # 인스턴스 생성 및 캐싱
        instance = provider_class(api_key=api_key, model=model, **kwargs)
        self._instances[cache_key] = instance
        
        return instance
    
    def list_providers(self) -> list[str]:
        """등록된 Provider 목록"""
        return list(self._providers.keys())
    
    def clear_cache(self):
        """인스턴스 캐시 초기화"""
        self._instances.clear()


# 전역 레지스트리
llm_registry = LLMRegistry()
