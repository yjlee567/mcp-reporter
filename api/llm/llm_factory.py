"""
LLM Factory - LLM 인스턴스 생성 팩토리
"""
import os
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI


class LLMFactory:
    """LLM 인스턴스 생성 팩토리"""
    
    @staticmethod
    def create(provider: str):
        """
        LLM 인스턴스 생성
        
        Args:
            provider: LLM Provider (anthropic, openai, gemini)
        
        Returns:
            LLM 인스턴스
        
        Raises:
            ValueError: 지원하지 않는 Provider
        """
        provider_lower = provider.lower()
        
        if provider_lower in ["anthropic", "claude"]:
            model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
            print(f"🤖 LLM 초기화: Anthropic ({model})")
            return ChatAnthropic(
                model=model,
                api_key=os.getenv("ANTHROPIC_API_KEY"),
                temperature=0.7
            )
        elif provider_lower in ["openai", "gpt"]:
            model = os.getenv("OPENAI_MODEL", "gpt-4o")
            print(f"🤖 LLM 초기화: OpenAI ({model})")
            return ChatOpenAI(
                model=model,
                api_key=os.getenv("OPENAI_API_KEY"),
                temperature=0.7
            )
        elif provider_lower in ["gemini", "google"]:
            model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            print(f"🤖 LLM 초기화: Gemini ({model})")
            return ChatGoogleGenerativeAI(
                model=model,
                google_api_key=os.getenv("GOOGLE_API_KEY"),
                temperature=0.7
            )
        else:
            raise ValueError(f"지원하지 않는 LLM Provider: {provider}")
