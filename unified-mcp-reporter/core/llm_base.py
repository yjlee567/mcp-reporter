"""
LLM Provider 추상화
프론트에서 모델을 선택할 수 있도록 확장 가능한 구조
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class LLMResponse:
    """LLM 응답 표준 형식"""
    content: str
    provider: str
    model: str
    usage: Optional[dict] = None


class BaseLLMProvider(ABC):
    """
    LLM Provider 베이스 클래스
    
    새 AI 모델 추가:
    1. 이 클래스 상속
    2. complete() 구현
    3. can_handle() 구현
    4. llm_registry.py에 등록
    """
    
    def __init__(self, api_key: str, model: str, **kwargs):
        """
        Args:
            api_key: API 키
            model: 모델명
            **kwargs: 추가 설정
        """
        self.api_key = api_key
        self.model = model
        self.config = kwargs
    
    @abstractmethod
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000
    ) -> LLMResponse:
        """
        LLM 호출
        
        Args:
            system_prompt: 시스템 프롬프트
            user_prompt: 사용자 프롬프트
            temperature: 온도 (0.0 ~ 1.0)
            max_tokens: 최대 토큰 수
        
        Returns:
            LLMResponse
        """
        pass
    
    async def generate_image(self, prompt: str) -> Optional[str]:
        """
        이미지 생성 (선택적 구현)
        
        Args:
            prompt: 이미지 생성 프롬프트 (영어)
        
        Returns:
            이미지 URL 또는 base64 문자열, 지원하지 않으면 None
        
        Note:
            이미지 생성을 지원하지 않는 Provider는 None을 반환하거나
            NotImplementedError를 발생시킬 수 있습니다.
        """
        return None
    
    @abstractmethod
    def can_handle(self, provider_name: str) -> bool:
        """
        이 Provider가 주어진 이름을 처리할 수 있는지 확인
        
        Args:
            provider_name: Provider 이름
        
        Returns:
            처리 가능 여부
        """
        pass
    
    def get_info(self) -> dict:
        """Provider 정보 반환"""
        return {
            "provider": self.__class__.__name__,
            "model": self.model,
            "config": self.config
        }
