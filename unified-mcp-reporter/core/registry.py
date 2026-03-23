"""
플러그인 레지스트리
모든 플러그인과 Tool을 중앙에서 관리
"""
import sys
from typing import Dict, List, Optional
from .plugin_base import BasePlugin, ToolDefinition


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


class PluginRegistry:
    """
    플러그인 레지스트리
    플러그인 등록, 조회, Tool 관리
    """

    def __init__(self):
        self._plugins: Dict[str, BasePlugin] = {}
        self._tools: Dict[str, ToolDefinition] = {}

    def register_plugin(self, plugin: BasePlugin):
        """플러그인 등록"""
        plugin_name = plugin.name

        if plugin_name in self._plugins:
            _log(f"⚠️  플러그인 '{plugin_name}'이 이미 등록되어 있습니다. 덮어씁니다.")

        self._plugins[plugin_name] = plugin

        tools = plugin.get_tools()
        for tool in tools:
            if tool.name in self._tools:
                _log(f"⚠️  Tool '{tool.name}'이 이미 등록되어 있습니다. 덮어씁니다.")
            self._tools[tool.name] = tool

        _log(f"✅ 플러그인 '{plugin_name}' 등록 완료 (Tool {len(tools)}개)")

    def get_plugin(self, name: str) -> Optional[BasePlugin]:
        """플러그인 조회"""
        return self._plugins.get(name)

    def get_all_plugins(self) -> List[BasePlugin]:
        """모든 플러그인 조회"""
        return list(self._plugins.values())

    def get_tool(self, name: str) -> Optional[ToolDefinition]:
        """Tool 조회"""
        return self._tools.get(name)

    def get_all_tools(self) -> List[ToolDefinition]:
        """모든 Tool 조회"""
        return list(self._tools.values())

    def list_plugins(self) -> List[dict]:
        """플러그인 목록 정보"""
        return [
            {
                "name": plugin.name,
                "tools": [tool.name for tool in plugin.get_tools()]
            }
            for plugin in self._plugins.values()
        ]

    async def initialize_all(self):
        """모든 플러그인 초기화 (에러가 있어도 계속 진행)"""
        success_count = 0
        fail_count = 0

        for plugin in self._plugins.values():
            try:
                _log(f"  🔄 {plugin.name} 초기화 중...")
                await plugin.initialize()
                success_count += 1
                _log(f"  ✅ {plugin.name} 초기화 완료")
            except Exception as e:
                fail_count += 1
                _log(f"  ⚠️  플러그인 '{plugin.name}' 초기화 실패: {e}")
                import traceback
                _log(f"     상세 에러:\n{traceback.format_exc()}")

        _log(f"\n📊 플러그인 초기화 결과: 성공 {success_count}개, 실패 {fail_count}개\n")

    async def cleanup_all(self):
        """모든 플러그인 정리"""
        for plugin in self._plugins.values():
            try:
                await plugin.cleanup()
            except Exception as e:
                _log(f"⚠️  플러그인 '{plugin.name}' 정리 실패: {e}")

    def get_tool_metadata(self) -> list[dict]:
        """
        모든 Tool의 메타데이터 반환 (API 서버의 Tool Registry 자동 등록용)

        Returns:
            [{"name": "get_products", "description": "...", "input_schema": {...}}, ...]
        """
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
            }
            for tool in self._tools.values()
        ]


# 전역 레지스트리 인스턴스
registry = PluginRegistry()
