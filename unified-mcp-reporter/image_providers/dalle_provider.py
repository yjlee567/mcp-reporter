"""
OpenAI DALL-E 3 이미지 생성 Provider
"""
import sys
import os
from typing import Optional
from .base import BaseImageProvider


class DalleProvider(BaseImageProvider):
    """
    OpenAI DALL-E 3 이미지 생성 Provider
    
    환경변수:
        OPENAI_API_KEY: OpenAI API 키
    """
    
    def __init__(self):
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.client = None
    
    def can_handle(self, provider_name: str) -> bool:
        """DALL-E Provider 처리 가능 여부"""
        return provider_name.lower() in ["dalle", "dall-e", "openai"]
    
    async def generate_image(self, prompt: str, size: str = "1024x1024", quality: str = "standard") -> Optional[str]:
        """
        DALL-E 3로 이미지 생성
        
        Args:
            prompt: 이미지 생성 프롬프트 (영어)
            size: 이미지 크기 (1024x1024, 1792x1024, 1024x1792)
            quality: 품질 (standard, hd)
        
        Returns:
            이미지 URL 또는 None (실패 시)
        """
        try:
            if not self.api_key:
                print(f"⚠️  OPENAI_API_KEY가 설정되지 않음", file=sys.stderr, flush=True)
                return None
            
            # OpenAI 클라이언트 초기화 (lazy loading)
            if not self.client:
                from openai import OpenAI
                self.client = OpenAI(api_key=self.api_key)
            
            print(f"🎨 DALL-E 이미지 생성 중: {prompt[:50]}...", file=sys.stderr, flush=True)
            
            response = self.client.images.generate(
                model="dall-e-3",
                prompt=prompt,
                size=size,
                quality=quality,
                n=1
            )
            
            image_url = response.data[0].url
            print(f"✅ 이미지 생성 완료: {image_url}", file=sys.stderr, flush=True)
            
            return image_url
        
        except Exception as e:
            print(f"⚠️  DALL-E 이미지 생성 실패: {str(e)}", file=sys.stderr, flush=True)
            return None
