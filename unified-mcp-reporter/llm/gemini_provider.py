"""
Google Gemini Provider

최신 모델 목록: https://ai.google.dev/gemini-api/docs/models
- gemini-2.5-flash (권장): 빠른 응답 속도, 비용 효율적
- gemini-2.5-pro (고성능): 복잡한 작업에 적합
- gemini-1.5-pro는 deprecated되어 사용 불가
"""
try:
    # 새로운 google.genai 패키지 시도
    from google import genai
    USING_NEW_API = True
except ImportError:
    # 구버전 google.generativeai 폴백
    import google.generativeai as genai
    USING_NEW_API = False

from core.llm_base import BaseLLMProvider, LLMResponse


class GeminiProvider(BaseLLMProvider):
    """Google Gemini LLM Provider"""
    
    def __init__(self, api_key: str, model: str, **kwargs):
        super().__init__(api_key, model, **kwargs)
        
        if not self.api_key:
            raise ValueError("Google API 키가 필요합니다")
        
        if USING_NEW_API:
            # 새로운 API 초기화
            self.client = genai.Client(api_key=self.api_key)
        else:
            # 구버전 API 초기화
            genai.configure(api_key=self.api_key)
            self.client = genai.GenerativeModel(self.model)
    
    def can_handle(self, provider_name: str) -> bool:
        return provider_name.lower() in ["gemini", "google"]
    
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000
    ) -> LLMResponse:
        """
        Gemini API 호출
        
        Args:
            system_prompt: 시스템 프롬프트
            user_prompt: 사용자 프롬프트
            temperature: 온도 (0.0~1.0)
            max_tokens: 최대 출력 토큰 수 (Gemini는 max_output_tokens로 변환)
        """
        import sys
        
        try:
            # Gemini는 system prompt를 user prompt 앞에 추가
            full_prompt = f"{system_prompt}\n\n{user_prompt}"
            
            # Gemini API는 max_output_tokens 파라미터 사용
            max_output_tokens = max_tokens
            
            print(f"[DEBUG] Gemini API 호출: model={self.model}, temperature={temperature}, max_output_tokens={max_output_tokens}", 
                  file=sys.stderr, flush=True)
            
            if USING_NEW_API:
                # 새로운 API 사용
                response = await self.client.aio.models.generate_content(
                    model=self.model,
                    contents=full_prompt,
                    config={
                        "temperature": temperature,
                        "max_output_tokens": max_output_tokens
                    }
                )
                
                content = response.text.strip()
                usage = {
                    "prompt_tokens": getattr(response.usage_metadata, 'prompt_token_count', 0),
                    "completion_tokens": getattr(response.usage_metadata, 'candidates_token_count', 0),
                    "total_tokens": getattr(response.usage_metadata, 'total_token_count', 0)
                }
            else:
                # 구버전 API 사용
                response = await self.client.generate_content_async(
                    full_prompt,
                    generation_config=genai.types.GenerationConfig(
                        temperature=temperature,
                        max_output_tokens=max_output_tokens
                    )
                )
                
                content = response.text.strip()
                usage = {
                    "prompt_tokens": response.usage_metadata.prompt_token_count,
                    "completion_tokens": response.usage_metadata.candidates_token_count,
                    "total_tokens": response.usage_metadata.total_token_count
                }
            
            print(f"[DEBUG] Gemini 응답 수신: 길이={len(content)}, 토큰={usage.get('completion_tokens', 0)}", 
                  file=sys.stderr, flush=True)
            
            return LLMResponse(
                content=content,
                provider="gemini",
                model=self.model,
                usage=usage
            )
        
        except Exception as e:
            raise RuntimeError(f"Gemini API 호출 실패: {str(e)}")
    
    async def generate_image(self, prompt: str):
        """
        Gemini는 이미지 생성을 지원하지 않음
        (Imagen은 별도 API)
        
        Returns:
            None
        """
        return None

