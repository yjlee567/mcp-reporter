"""
Anthropic Claude Provider
"""
from anthropic import Anthropic
from core.llm_base import BaseLLMProvider, LLMResponse


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude LLM Provider"""
    
    def __init__(self, api_key: str, model: str, **kwargs):
        super().__init__(api_key, model, **kwargs)
        
        if not self.api_key:
            raise ValueError("Anthropic API 키가 필요합니다")
        
        self.client = Anthropic(api_key=self.api_key)
    
    def can_handle(self, provider_name: str) -> bool:
        return provider_name.lower() in ["anthropic", "claude"]
    
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000
    ) -> LLMResponse:
        """
        Claude API 호출
        
        Args:
            system_prompt: 시스템 프롬프트
            user_prompt: 사용자 프롬프트
            temperature: 온도 (0.0~1.0)
            max_tokens: 최대 출력 토큰 수
        """
        import sys
        
        try:
            print(f"[DEBUG] Anthropic API 호출: model={self.model}, temperature={temperature}, max_tokens={max_tokens}", 
                  file=sys.stderr, flush=True)
            
            message = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            content = message.content[0].text.strip()
            usage = {
                "input_tokens": message.usage.input_tokens,
                "output_tokens": message.usage.output_tokens
            }
            
            print(f"[DEBUG] Anthropic 응답 수신: 길이={len(content)}, 토큰={usage.get('output_tokens', 0)}", 
                  file=sys.stderr, flush=True)
            
            return LLMResponse(
                content=content,
                provider="anthropic",
                model=self.model,
                usage=usage
            )
        
        except Exception as e:
            raise RuntimeError(f"Anthropic API 호출 실패: {str(e)}")
    
    async def generate_image(self, prompt: str):
        """
        Anthropic은 이미지 생성을 지원하지 않음
        
        Returns:
            None
        """
        return None

