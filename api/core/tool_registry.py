"""
Tool Registry - 동적 Tool 등록 및 조회

MCP 서버 연결 시 플러그인 Tool이 자동으로 등록됩니다.
register_from_mcp_metadata()를 통해 동적 등록.
"""
import sys
from typing import Optional, List, Dict, Any


# 특수 intent (MCP Tool이 아닌 대화 제어용)
_SPECIAL_INTENTS = {
    "ask_for_info": None,
    "greeting": None,
    "out_of_scope": None,
}

# 내장 Tool (항상 존재)
_BUILTIN_TOOLS = {
    "generate_report": "generate_report",
}

# 동적으로 등록되는 플러그인 Tool
# {tool_key: {"mcp_name": str, "description": str, "input_schema": dict}}
_registered_tools: Dict[str, Dict[str, Any]] = {}


def register_from_mcp_metadata(metadata: list[dict]) -> None:
    """
    MCP 서버에서 가져온 메타데이터로 Tool을 자동 등록합니다.

    Args:
        metadata: [{"name": "get_products", "description": "...", "input_schema": {...}}, ...]
    """
    global _registered_tools
    _registered_tools.clear()

    for entry in metadata:
        name = entry.get("name", "")
        if not name:
            continue
        if name in _BUILTIN_TOOLS:
            continue

        _registered_tools[name] = {
            "mcp_name": name,
            "description": entry.get("description", ""),
            "input_schema": entry.get("input_schema", {}),
        }

    print(
        f"[ToolRegistry] 플러그인 Tool {len(_registered_tools)}개 자동 등록 완료: "
        f"{list(_registered_tools.keys())}",
        file=sys.stderr,
    )


def get_tool_name(tool_key: str) -> Optional[str]:
    """
    LLM tool 키를 실제 MCP Tool명으로 변환

    Args:
        tool_key: LLM이 반환한 tool 키

    Returns:
        실제 MCP Tool명 또는 None (Tool이 아닌 경우)
    """
    if tool_key in _BUILTIN_TOOLS:
        return _BUILTIN_TOOLS[tool_key]

    entry = _registered_tools.get(tool_key)
    if entry:
        return entry["mcp_name"]

    if tool_key in _SPECIAL_INTENTS:
        return _SPECIAL_INTENTS[tool_key]

    return None


def list_tools() -> List[str]:
    """등록된 모든 tool 키 목록 반환"""
    keys: list[str] = []
    keys.extend(_registered_tools.keys())
    keys.extend(_BUILTIN_TOOLS.keys())
    keys.extend(_SPECIAL_INTENTS.keys())
    return keys


def is_mcp_tool(tool_key: str) -> bool:
    """주어진 키가 실제 MCP Tool인지 확인"""
    return get_tool_name(tool_key) is not None


def get_data_source_tools() -> List[Dict[str, Any]]:
    """
    데이터 수집용 플러그인 Tool 목록 반환 (IntentAnalyzer 프롬프트 생성용)

    Returns:
        [{"name": "get_products", "description": "...", "input_schema": {...}}, ...]
    """
    return [
        {
            "name": name,
            "description": entry["description"],
            "input_schema": entry.get("input_schema", {}),
        }
        for name, entry in _registered_tools.items()
    ]
