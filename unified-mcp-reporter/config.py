"""
환경변수 설정
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """환경변수 설정"""
    
    # 각 프로젝트 API (예시)
    SALES_API_URL = os.getenv("SALES_API_URL", "https://sales-api.example.com")
    SALES_API_KEY = os.getenv("SALES_API_KEY", "")
    
    CUSTOMER_API_URL = os.getenv("CUSTOMER_API_URL", "https://crm-api.example.com")
    CUSTOMER_API_KEY = os.getenv("CUSTOMER_API_KEY", "")
    
    MARKETING_API_URL = os.getenv("MARKETING_API_URL", "https://marketing-api.example.com")
    MARKETING_API_KEY = os.getenv("MARKETING_API_KEY", "")
    
    # Mock API 플러그인 설정
    FAKESTORE_API_URL = os.getenv("FAKESTORE_API_URL", "https://fakestoreapi.com")
    DUMMYJSON_API_URL = os.getenv("DUMMYJSON_API_URL", "https://dummyjson.com")
    JSONPLACEHOLDER_API_URL = os.getenv("JSONPLACEHOLDER_API_URL", "https://jsonplaceholder.typicode.com")
    
    # LLM Provider 설정
    # Anthropic
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
    
    # OpenAI
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
    
    # Google Gemini
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-pro")
    
    @classmethod
    def get_llm_config(cls, provider: str) -> dict:
        """
        Provider에 맞는 LLM 설정 반환
        
        Args:
            provider: LLM Provider 이름 (anthropic, openai, gemini)
        
        Returns:
            {"api_key": str, "model": str}
        """
        provider = provider.lower()
        
        if provider in ["anthropic", "claude"]:
            return {
                "api_key": cls.ANTHROPIC_API_KEY,
                "model": cls.ANTHROPIC_MODEL
            }
        elif provider in ["openai", "gpt"]:
            return {
                "api_key": cls.OPENAI_API_KEY,
                "model": cls.OPENAI_MODEL
            }
        elif provider in ["gemini", "google"]:
            return {
                "api_key": cls.GOOGLE_API_KEY,
                "model": cls.GEMINI_MODEL
            }
        else:
            raise ValueError(f"지원하지 않는 LLM Provider: {provider}")
    
    @classmethod
    def validate_llm_config(cls, provider: str) -> bool:
        """
        LLM 설정이 유효한지 확인
        
        Args:
            provider: LLM Provider 이름
        
        Returns:
            설정 유효 여부
        """
        try:
            config = cls.get_llm_config(provider)
            return bool(config["api_key"])
        except:
            return False
    
    # 보고서 생성 엔진 (기존 mcp-reporter REST API)
    REPORTER_API_URL = os.getenv("REPORTER_API_URL", "http://localhost:8001")

    # 보고서 생성 엔진 설정
    # 토큰 초과 감지 임계값 (0.0~1.0, 이 비율 이상이면 섹션별 분할 생성으로 전환)
    REPORT_TOKEN_OVERFLOW_THRESHOLD = float(os.getenv("REPORT_TOKEN_OVERFLOW_THRESHOLD", "0.9"))
    # 섹션 수가 이 값 이상이면 처음부터 섹션별 분할 생성 사용
    REPORT_SECTION_SPLIT_THRESHOLD = int(os.getenv("REPORT_SECTION_SPLIT_THRESHOLD", "8"))
    # Provider별 max_tokens 설정 (JSON, 쉼표 구분)
    # 기본값은 코드 내 PROVIDER_MAX_TOKENS 사용
    REPORT_PROVIDER_MAX_TOKENS = os.getenv("REPORT_PROVIDER_MAX_TOKENS", "")
