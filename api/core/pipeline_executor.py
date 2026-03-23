"""
PipelineExecutor - 멀티스텝 데이터 수집 파이프라인 실행 엔진

data_source 배열을 순차 실행하며, 이전 step의 결과를
다음 step의 파라미터로 주입하는 Tool 체이닝을 지원합니다.

사용 예:
    executor = PipelineExecutor(mcp_client)
    result = await executor.execute([
        {"tool": "get_hn_top_stories", "params": {}, "extract": "items[0].id"},
        {"tool": "get_story_detail", "params": {"id": "{step1.extract}"}},
    ])
"""
import re
import sys
import json
from typing import Any, Optional
from dataclasses import dataclass, field
from .tool_registry import get_tool_name


@dataclass
class StepResult:
    """단일 step 실행 결과"""
    step_num: int
    tool: str
    raw: str
    extracted: Any = None


@dataclass
class PipelineResult:
    """파이프라인 전체 실행 결과"""
    data: str                                   # 최종 결과 (마지막 step의 raw)
    steps: list[StepResult] = field(default_factory=list)
    total_steps: int = 0

    @property
    def is_multi_step(self) -> bool:
        return self.total_steps > 1


def normalize_data_source(value) -> list[dict]:
    """
    data_source 슬롯 값을 배열 형태로 정규화합니다.

    - 문자열 → [{"tool": value, "params": {}}]  (하위 호환성)
    - dict   → [value]
    - list   → 각 항목 검증 후 반환

    Args:
        value: LLM이 반환한 data_source 슬롯 값

    Returns:
        정규화된 배열 [{"tool": "...", "params": {}, "extract": "..."}, ...]
    """
    if isinstance(value, str):
        return [{"tool": value, "params": {}}]

    if isinstance(value, dict):
        return [value]

    if isinstance(value, list):
        normalized = []
        for item in value:
            if isinstance(item, str):
                normalized.append({"tool": item, "params": {}})
            elif isinstance(item, dict) and "tool" in item:
                normalized.append(item)
            else:
                print(
                    f"[PipelineExecutor] data_source 항목 무시: {item}",
                    file=sys.stderr,
                )
        return normalized

    print(
        f"[PipelineExecutor] data_source 타입 불일치: {type(value)}, 빈 배열 반환",
        file=sys.stderr,
    )
    return []


class PipelineExecutor:
    """
    멀티스텝 데이터 수집 파이프라인 실행 엔진

    단일 step이면 바로 실행, 멀티 step이면 순차 실행하며
    extract 필드로 이전 결과에서 값을 추출하여 다음 step의 params에 주입합니다.
    """

    def __init__(self, mcp_client):
        """
        Args:
            mcp_client: MCP 클라이언트 (call_tool 메서드 필요)
        """
        if mcp_client is None:
            raise ValueError("MCP 클라이언트가 필요합니다")
        self._mcp_client = mcp_client

    async def execute(self, steps: list[dict]) -> PipelineResult:
        """
        파이프라인을 순차 실행합니다.

        Args:
            steps: [{"tool": "...", "params": {}, "extract": "..."}, ...]

        Returns:
            PipelineResult (data=최종 결과, steps=각 step 결과)

        Raises:
            ValueError: steps가 비어있거나 Tool을 찾을 수 없는 경우
            RuntimeError: MCP Tool 호출 실패
        """
        if not steps:
            raise ValueError("data_source가 비어있습니다")

        step_results: dict[str, StepResult] = {}
        last_raw: str = ""

        for idx, step_def in enumerate(steps):
            step_num = idx + 1
            tool_key = step_def.get("tool", "")
            params = dict(step_def.get("params") or {})

            # 이전 step 결과 참조 치환
            params = self._resolve_references(params, step_results)

            # Tool명 변환
            mcp_tool_name = get_tool_name(tool_key)
            if not mcp_tool_name:
                raise ValueError(f"Tool을 찾을 수 없습니다: {tool_key}")

            print(
                f"[PipelineExecutor] step {step_num}/{len(steps)}: "
                f"{tool_key} (params={params})",
                file=sys.stderr,
            )

            # MCP Tool 실행
            raw = await self._mcp_client.call_tool(mcp_tool_name, params)
            last_raw = raw

            # extract 처리
            extracted = None
            extract_path = step_def.get("extract")
            if extract_path:
                extracted = self._extract_value(raw, extract_path)
                print(
                    f"[PipelineExecutor] step {step_num} extract "
                    f"'{extract_path}' → {str(extracted)[:100]}",
                    file=sys.stderr,
                )
                
                # extract 결과가 None이면 다음 step에서 참조 불가 → 에러
                if extracted is None:
                    raise RuntimeError(
                        f"step {step_num}의 extract 경로 '{extract_path}'에서 "
                        f"값을 추출할 수 없습니다. "
                        f"Tool '{tool_key}'의 반환 데이터 구조를 확인하세요."
                    )

            sr = StepResult(
                step_num=step_num,
                tool=tool_key,
                raw=raw,
                extracted=extracted,
            )
            step_results[f"step{step_num}"] = sr

        return PipelineResult(
            data=last_raw,
            steps=list(step_results.values()),
            total_steps=len(steps),
        )

    # ------------------------------------------------------------------
    # 내부 유틸리티
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_references(
        params: dict, step_results: dict[str, StepResult]
    ) -> dict:
        """
        params 내의 {stepN.extract} 참조를 실제 값으로 치환합니다.
        
        값 전체가 단일 참조인 경우 (예: "{step1.extract}"),
        extracted 값의 원래 타입(int, float 등)을 보존합니다.
        문자열 내 부분 참조인 경우 (예: "id_{step1.extract}"),
        str()로 변환하여 문자열 결합합니다.
        """
        # 단일 참조 패턴: 값 전체가 하나의 {stepN.field}인 경우
        _SINGLE_REF = re.compile(r'^\{(step\d+\.\w+)\}$')

        resolved = {}
        for key, value in params.items():
            if isinstance(value, str):
                # 값 전체가 단일 참조인지 확인
                single_match = _SINGLE_REF.match(value)
                if single_match:
                    ref = single_match.group(1)
                    parts = ref.split(".", 1)
                    if len(parts) == 2:
                        step_key, fld = parts
                        sr = step_results.get(step_key)
                        if sr and fld == "extract" and sr.extracted is not None:
                            # 원래 타입 보존 (int, float, list, dict 등)
                            resolved[key] = sr.extracted
                            continue
                    resolved[key] = value
                else:
                    # 부분 참조: 문자열 내 치환
                    def _replacer(match, _sr=step_results):
                        ref = match.group(1)
                        parts = ref.split(".", 1)
                        if len(parts) == 2:
                            step_key, fld = parts
                            sr = _sr.get(step_key)
                            if sr and fld == "extract" and sr.extracted is not None:
                                return str(sr.extracted)
                        return match.group(0)

                    resolved[key] = re.sub(
                        r'\{(step\d+\.\w+)\}', _replacer, value
                    )
            else:
                resolved[key] = value
        return resolved

    @staticmethod
    def _extract_value(result: str, path: str) -> Any:
        """
        Tool 결과에서 JSONPath 형식의 경로로 값을 추출합니다.

        지원 형식:
        - "items[0].id"            → result["items"][0]["id"]
        - "data.name"              → result["data"]["name"]
        - "[0].id"                 → result[0]["id"]
        - "items[-1].id"           → result["items"][-1]["id"]  (마지막 항목)
        - "items[max:attack].name" → attack이 최대인 항목의 name
        - "items[min:speed].name"  → speed가 최소인 항목의 name

        집계 연산 [max:field] / [min:field]:
            배열에서 특정 필드 값이 최대/최소인 항목을 선택합니다.
            중첩 필드도 지원합니다 (예: [max:stats.attack]).
        """
        # JSON 파싱
        if isinstance(result, str):
            try:
                data = json.loads(result)
            except (json.JSONDecodeError, ValueError):
                return result
        else:
            data = result

        # 집계 연산 패턴: key[max:field] 또는 key[min:field]
        _AGG_PATTERN = re.compile(r'^(\w*)\[(max|min):([^\]]+)\]$')
        # 인덱스 패턴: key[0] 또는 key[-1]
        _INDEX_PATTERN = re.compile(r'^(\w*)\[(-?\d+)\]$')

        # 경로 토큰화
        tokens: list = []
        for part in path.split("."):
            agg_match = _AGG_PATTERN.match(part)
            if agg_match:
                key, op, field = agg_match.groups()
                if key:
                    tokens.append(key)
                tokens.append(("__agg__", op, field))
                continue

            idx_match = _INDEX_PATTERN.match(part)
            if idx_match:
                key, index = idx_match.groups()
                if key:
                    tokens.append(key)
                tokens.append(int(index))
                continue

            if part:
                tokens.append(part)

        # 경로 탐색
        current = data
        for token in tokens:
            try:
                if isinstance(token, tuple) and token[0] == "__agg__":
                    # 집계 연산: 현재 값이 리스트여야 함
                    _, op, agg_field = token
                    if not isinstance(current, list) or not current:
                        return None
                    selected = _aggregate_select(current, op, agg_field)
                    if selected is None:
                        return None
                    current = selected
                elif isinstance(token, int):
                    current = current[token]
                elif isinstance(current, dict):
                    current = current[token]
                else:
                    return None
            except (KeyError, IndexError, TypeError):
                return None

        return current


def _get_nested_value(obj: Any, field_path: str) -> Any:
    """
    중첩 필드 경로로 값을 추출합니다.

    예: _get_nested_value({"stats": {"attack": 134}}, "stats.attack") → 134
    """
    current = obj
    for key in field_path.split("."):
        if isinstance(current, dict):
            current = current.get(key)
        else:
            return None
        if current is None:
            return None
    return current


def _aggregate_select(items: list, op: str, field_path: str) -> Any:
    """
    리스트에서 특정 필드 기준으로 max/min 항목을 선택합니다.

    Args:
        items: 대상 리스트
        op: "max" 또는 "min"
        field_path: 비교할 필드 경로 (점 구분 중첩 지원, 예: "stats.attack")

    Returns:
        선택된 항목 또는 None
    """
    compare_fn = max if op == "max" else min

    # 유효한 숫자 값을 가진 항목만 필터링
    candidates = []
    for item in items:
        val = _get_nested_value(item, field_path)
        if isinstance(val, (int, float)):
            candidates.append((val, item))

    if not candidates:
        return None

    _, selected = compare_fn(candidates, key=lambda x: x[0])
    return selected



