"""
OpenAI GPT Provider
"""
from openai import AsyncOpenAI
from core.llm_base import BaseLLMProvider, LLMResponse


class OpenAIProvider(BaseLLMProvider):
    """OpenAI GPT LLM Provider"""
    
    def __init__(self, api_key: str, model: str, **kwargs):
        super().__init__(api_key, model, **kwargs)
        
        if not self.api_key:
            raise ValueError("OpenAI API 키가 필요합니다")
        
        self.client = AsyncOpenAI(api_key=self.api_key)
    
    def can_handle(self, provider_name: str) -> bool:
        return provider_name.lower() in ["openai", "gpt"]
    
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000
    ) -> LLMResponse:
        """
        OpenAI API 호출
        
        Args:
            system_prompt: 시스템 프롬프트
            user_prompt: 사용자 프롬프트
            temperature: 온도 (0.0~1.0)
            max_tokens: 최대 출력 토큰 수
        """
        import sys
        
        try:
            print(f"[DEBUG] OpenAI API 호출: model={self.model}, temperature={temperature}, max_tokens={max_tokens}", 
                  file=sys.stderr, flush=True)
            
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            content = response.choices[0].message.content.strip()
            usage = {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            }
            
            print(f"[DEBUG] OpenAI 응답 수신: 길이={len(content)}, 토큰={usage.get('completion_tokens', 0)}", 
                  file=sys.stderr, flush=True)
            
            return LLMResponse(
                content=content,
                provider="openai",
                model=self.model,
                usage=usage
            )
        
        except Exception as e:
            raise RuntimeError(f"OpenAI API 호출 실패: {str(e)}")
    
    async def generate_image(self, prompt: str):
        """
        OpenAI는 이미지 생성을 지원하지만
        별도의 OpenAIImageProvider를 사용하므로 여기서는 None 반환
        
        Returns:
            None
        """
        return None

