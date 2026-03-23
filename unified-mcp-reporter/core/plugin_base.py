"""
플러그인 베이스 클래스
모든 프로젝트 플러그인은 이 클래스를 상속받아 구현
"""
from abc import ABC, abstractmethod
from typing import Callable
from dataclasses import dataclass


@dataclass
class ToolDefinition:
    """
    Tool 정의
    각 플러그인이 제공하는 Tool의 메타데이터
    """
    name: str
    description: str
    input_schema: dict
    handler: Callable


class BasePlugin(ABC):
    """
    플러그인 베이스 클래스

    새 프로젝트를 추가하려면:
    1. 이 클래스를 상속
    2. get_tools() 구현 - Tool 목록 반환
    3. 각 Tool의 handler 함수 구현
    """

    def __init__(self):
        """플러그인 초기화"""
        self.name = self.__class__.__name__

    @abstractmethod
    def get_tools(self) -> list[ToolDefinition]:
        """
        이 플러그인이 제공하는 Tool 목록 반환

        Returns:
            ToolDefinition 리스트
        """
        pass

    def get_plugin_info(self) -> dict:
        """플러그인 정보 반환 (선택사항)"""
        return {
            "name": self.name,
            "version": "1.0.0",
            "description": self.__doc__ or "No description"
        }

    async def initialize(self):
        """
        플러그인 초기화 (선택사항)
        서버 시작 시 한 번 호출됨
        """
        pass

    async def cleanup(self):
        """
        플러그인 정리 (선택사항)
        서버 종료 시 호출됨
        """
        pass
