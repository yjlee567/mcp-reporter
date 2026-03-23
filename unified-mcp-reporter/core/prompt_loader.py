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
    - 프롬프트 버전 관리 기반 마련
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
        
        # 파일 내용 캐시: {파일명: (mtime, 내용)}
        self._cache: dict[str, tuple[float, str]] = {}
    
    def load(self, filename: str, **kwargs) -> str:
        """
        프롬프트 파일을 로드하고 플레이스홀더를 치환합니다.
        
        Args:
            filename: 프롬프트 파일명 (예: "base_system.txt")
            **kwargs: 플레이스홀더 치환 값
        
        Returns:
            치환된 프롬프트 문자열
        
        Raises:
            FileNotFoundError: 프롬프트 파일이 없는 경우
        """
        raw = self._load_raw(filename)
        return self._substitute(raw, kwargs)
    
    def _load_raw(self, filename: str) -> str:
        """
        프롬프트 파일 원본 로드 (캐싱 적용)
        
        파일 수정 시간(mtime)이 변경되면 캐시를 갱신합니다.
        """
        filepath = self.prompts_dir / filename
        
        if not filepath.exists():
            raise FileNotFoundError(f"프롬프트 파일을 찾을 수 없습니다: {filename}")
        
        mtime = filepath.stat().st_mtime
        
        # 캐시 히트: mtime이 동일하면 캐시된 내용 반환
        if filename in self._cache:
            cached_mtime, cached_content = self._cache[filename]
            if cached_mtime == mtime:
                return cached_content
        
        # 캐시 미스 또는 파일 변경: 다시 로드
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        self._cache[filename] = (mtime, content)
        return content
    
    def _substitute(self, template: str, values: dict) -> str:
        """
        플레이스홀더 치환 (누락된 키는 원본 {key} 형태 유지)
        
        str.format_map()에 _PreserveDict를 사용하여
        정의되지 않은 플레이스홀더도 에러 없이 처리합니다.
        """
        return template.format_map(_PreserveDict(values))
    
    def list_prompts(self) -> list[str]:
        """사용 가능한 프롬프트 파일 목록 반환"""
        if not self.prompts_dir.exists():
            return []
        return sorted(f.name for f in self.prompts_dir.glob("*.txt"))
    
    def clear_cache(self):
        """캐시 초기화"""
        self._cache.clear()


class _PreserveDict(dict):
    """
    누락된 키를 원본 {key} 형태로 유지하는 dict
    str.format_map()에서 KeyError 방지용
    """
    def __missing__(self, key):
        return "{" + key + "}"
