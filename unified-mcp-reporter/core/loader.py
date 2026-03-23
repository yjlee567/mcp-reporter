"""
플러그인 자동 로더
plugins/ 디렉토리의 모든 플러그인을 자동으로 발견하고 로드
"""
import importlib
import inspect
import pkgutil
import sys
from pathlib import Path
from typing import List
from .plugin_base import BasePlugin
from .registry import registry


# 전역 transport 설정 (기본값: stdio)
_transport = "stdio"


def set_transport(transport: str):
    """전송 방식 설정 (stdio 또는 sse)"""
    global _transport
    _transport = transport


def _log(msg):
    """전송 방식에 따라 적절한 로그 출력"""
    if _transport == "stdio":
        print(msg, file=sys.stderr, flush=True)
    else:
        print(msg, flush=True)


class PluginLoader:
    """
    플러그인 자동 로더
    plugins/ 디렉토리를 스캔하여 BasePlugin을 상속한 클래스를 자동 로드
    """
    
    @staticmethod
    def load_plugins_from_directory(plugins_dir: str = "plugins") -> List[BasePlugin]:
        """
        디렉토리에서 플러그인 자동 로드
        
        Args:
            plugins_dir: 플러그인 디렉토리 경로
        
        Returns:
            로드된 플러그인 리스트
        """
        loaded_plugins = []
        
        # plugins 디렉토리 경로
        plugins_path = Path(__file__).parent.parent / plugins_dir
        
        if not plugins_path.exists():
            _log(f"⚠️  플러그인 디렉토리가 없습니다: {plugins_path}")
            return loaded_plugins
        
        _log(f"🔍 플러그인 스캔 중: {plugins_path}")
        
        # plugins 패키지 임포트
        try:
            plugins_package = importlib.import_module(plugins_dir)
        except ImportError as e:
            _log(f"❌ 플러그인 패키지 임포트 실패: {e}")
            return loaded_plugins
        
        # 모든 모듈 스캔
        for importer, module_name, is_pkg in pkgutil.iter_modules(plugins_package.__path__):
            if is_pkg:
                continue  # 서브패키지는 스킵
            
            full_module_name = f"{plugins_dir}.{module_name}"
            
            try:
                # 모듈 임포트
                module = importlib.import_module(full_module_name)
                
                # 모듈 내의 모든 클래스 검사
                for name, obj in inspect.getmembers(module, inspect.isclass):
                    # BasePlugin을 상속하고, BasePlugin 자체가 아닌 클래스
                    if issubclass(obj, BasePlugin) and obj is not BasePlugin:
                        # 플러그인 인스턴스 생성
                        plugin_instance = obj()
                        loaded_plugins.append(plugin_instance)
                        
                        # 레지스트리에 등록
                        registry.register_plugin(plugin_instance)
                        
                        _log(f"  ✅ {module_name}.{name}")
            
            except Exception as e:
                _log(f"  ❌ {module_name} 로드 실패: {e}")
        
        _log(f"\n📦 총 {len(loaded_plugins)}개 플러그인 로드 완료\n")
        
        return loaded_plugins
    
    @staticmethod
    def load_plugin_from_file(file_path: str) -> BasePlugin:
        """
        특정 파일에서 플러그인 로드
        
        Args:
            file_path: 플러그인 파일 경로
        
        Returns:
            플러그인 인스턴스
        """
        # 파일 경로를 모듈 경로로 변환
        path = Path(file_path)
        module_name = path.stem
        
        # 동적 임포트
        spec = importlib.util.spec_from_file_location(module_name, file_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # BasePlugin 상속 클래스 찾기
        for name, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, BasePlugin) and obj is not BasePlugin:
                plugin_instance = obj()
                registry.register_plugin(plugin_instance)
                return plugin_instance
        
        raise ValueError(f"플러그인을 찾을 수 없습니다: {file_path}")
