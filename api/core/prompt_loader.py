"""
프롬프트 로드 및 관리 모듈
외부 프롬프트 파일 로드, 캐싱, 플레이스홀더 치환 담당
"""
from pathlib import Path


class PromptLoader:
    """
    프롬프트 파일 로드 및 관리 클래스
    
    역할:
    - 프롬프트 텍스트 파일 로드 및 캐싱
    - 플레이스홀더 치환 (누락된 키는 빈 문자열로 처리)
    - 하위 디렉토리 지원 (slot_definitions/ 등)
    """
    
    def __init__(self, prompts_dir: Path = None):
        """
        Args:
            prompts_dir: 프롬프트 디렉토리 경로 (None이면 기본 경로 사용)
        """
        if prompts_dir is None:
            self.prompts_dir = Path(__file__).parent.parent / "prompts"
        else:
            self.prompts_dir = prompts_dir
        
        # 파일 내용 캐시: {파일경로: (mtime, 내용)}
        self._cache: dict[str, tuple[float, str]] = {}
    
    def load(self, filename: str, **kwargs) -> str:
        """
        프롬프트 파일을 로드하고 플레이스홀더를 치환합니다.
        
        Args:
            filename: 프롬프트 파일 경로 (예: "intent_base.txt", "slot_definitions/data_source.txt")
            **kwargs: 플레이스홀더 치환 값
        
        Returns:
            치환된 프롬프트 문자열
        
        Raises:
            FileNotFoundError: 프롬프트 파일이 없는 경우
        """
        raw = self._load_raw(filename)
        return self._substitute(raw, kwargs)
    
    def load_raw(self, filename: str) -> str:
        """프롬프트 파일 원본 로드 (치환 없이)"""
        return self._load_raw(filename)
    
    def _load_raw(self, filename: str) -> str:
        """
        프롬프트 파일 원본 로드 (캐싱 적용)
        파일 수정 시간(mtime)이 변경되면 캐시를 갱신합니다.
        """
        filepath = self.prompts_dir / filename
        cache_key = str(filepath)
        
        if not filepath.exists():
            raise FileNotFoundError(f"프롬프트 파일을 찾을 수 없습니다: {filename}")
        
        mtime = filepath.stat().st_mtime
        
        if cache_key in self._cache:
            cached_mtime, cached_content = self._cache[cache_key]
            if cached_mtime == mtime:
                return cached_content
        
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        self._cache[cache_key] = (mtime, content)
        return content
    
    def load_directory(self, dirname: str, **kwargs) -> str:
        """
        디렉토리 내 모든 .txt 파일을 로드하여 결합합니다.
        
        Args:
            dirname: 디렉토리 경로 (예: "slot_definitions")
            **kwargs: 플레이스홀더 치환 값
        
        Returns:
            결합된 프롬프트 문자열
        """
        dirpath = self.prompts_dir / dirname
        if not dirpath.exists() or not dirpath.is_dir():
            return ""
        
        parts = []
        for filepath in sorted(dirpath.glob("*.txt")):
            raw = self._load_raw(f"{dirname}/{filepath.name}")
            parts.append(self._substitute(raw, kwargs))
        
        return "\n\n".join(parts)
    
    def _substitute(self, template: str, values: dict) -> str:
        """플레이스홀더 치환 (누락된 키는 원본 유지)"""
        return template.format_map(_PreserveDict(values))
    
    def load_for_langchain(self, filename: str, langchain_vars: list[str], **kwargs) -> str:
        """
        프롬프트 파일을 로드하고 빌드타임 슬롯을 치환한 후,
        LangChain ChatPromptTemplate에서 사용할 수 있도록
        런타임 변수를 보존하고 나머지 중괄호를 이스케이프합니다.
        
        Args:
            filename: 프롬프트 파일 경로
            langchain_vars: LangChain 런타임 변수명 목록 (예: ["state", "context"])
            **kwargs: 빌드타임 플레이스홀더 치환 값
        
        Returns:
            LangChain ChatPromptTemplate에 안전한 문자열
        """
        # 1단계: 빌드타임 슬롯 치환
        result = self.load(filename, **kwargs)
        
        # 2단계: LangChain 런타임 변수를 임시 토큰으로 보호
        for var in langchain_vars:
            result = result.replace("{" + var + "}", f"__LANGCHAIN_{var}__")
        
        # 3단계: 나머지 모든 { } 를 {{ }} 로 이스케이프 (LangChain 보호)
        result = result.replace("{", "{{").replace("}", "}}")
        
        # 4단계: 임시 토큰을 LangChain 변수로 복원
        for var in langchain_vars:
            result = result.replace(f"__LANGCHAIN_{var}__", "{" + var + "}")
        
        return result
    
    def clear_cache(self):
        """캐시 초기화"""
        self._cache.clear()


class _PreserveDict(dict):
    """누락된 키를 원본 {key} 형태로 유지하는 dict"""
    def __missing__(self, key):
        return "{" + key + "}"
