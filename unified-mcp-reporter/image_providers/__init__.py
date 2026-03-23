"""
이미지 생성 Provider 레지스트리

새 이미지 Provider 추가:
1. base.py의 BaseImageProvider 상속
2. generate_image() 구현
3. can_handle() 구현
4. 이 파일의 IMAGE_PROVIDERS에 등록
"""
from .dalle_provider import DalleProvider
from .imagen_provider import ImagenProvider


# 이미지 Provider 레지스트리
IMAGE_PROVIDERS = [
    DalleProvider(),
    ImagenProvider(),
]


def get_image_provider(provider_name: str):
    """
    이미지 Provider 가져오기
    
    Args:
        provider_name: Provider 이름 (dalle, imagen 등)
    
    Returns:
        BaseImageProvider 인스턴스
    """
    # 등록된 Provider 중 매칭되는 것 찾기
    for provider in IMAGE_PROVIDERS:
        if provider.can_handle(provider_name):
            return provider
    
    # 기본값: DALL-E
    return DalleProvider()
