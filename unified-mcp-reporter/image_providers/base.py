"""
이미지 생성 Provider 추상 클래스
"""
from abc import ABC, abstractmethod
from typing import Optional


class BaseImageProvider(ABC):
    """
    이미지 생성 Provider 베이스 클래스
    
    새 이미지 Provider 추가:
    1. 이 클래스 상속
    2. generate_image() 구현
    3. can_handle() 구현
    4. __init__.py의 IMAGE_PROVIDERS에 등록
    """
    
    @abstractmethod
    async def generate_image(self, prompt: str) -> Optional[str]:
        """
        이미지 생성
        
        Args:
            prompt: 이미지 생성 프롬프트 (영어)
        
        Returns:
            이미지 URL 또는 None (실패 시)
        
        Note:
            예외를 발생시키지 말고 None을 반환해야 합니다.
            이미지 생성 실패해도 보고서 생성은 계속 진행됩니다.
        """
        pass
    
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
            "provider": self.__class__.__name__
        }
