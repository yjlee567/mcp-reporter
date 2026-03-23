"""
Hacker News 데이터 플러그인
인기/최신/베스트 게시물 데이터 제공
"""
import sys
import json
import asyncio
from urllib.parse import urlparse

import httpx

from core.plugin_base import BasePlugin, ToolDefinition


class HackerNewsPlugin(BasePlugin):
    """Hacker News API - 인기/최신/베스트 게시물 데이터"""

    def __init__(self):
        super().__init__()
        self.api_url = "https://hacker-news.firebaseio.com/v0"
        self.client = None

    async def initialize(self):
        """플러그인 초기화"""
        self.client = httpx.AsyncClient(timeout=30.0)
        print(f"  📰 Hacker News API 연결: {self.api_url}", file=sys.stderr, flush=True)

    async def cleanup(self):
        """플러그인 정리"""
        if self.client:
            await self.client.aclose()

    def get_tools(self) -> list[ToolDefinition]:
        """제공하는 Tool 목록"""
        return [
            ToolDefinition(
                name="get_hn_top_stories",
                description="Hacker News 인기/최신/베스트 게시물 목록을 조회합니다. 카테고리(top/new/best/ask/show/job)와 개수를 지정할 수 있습니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "limit": {
                            "type": "integer",
                            "default": 50,
                            "description": "가져올 게시물 수 (기본값: 50, 최대: 100). category가 'top' 이외일 때는 전체 조회되므로 무시됩니다."
                        },
                        "category": {
                            "type": "string",
                            "default": "top",
                            "enum": ["top", "new", "best", "ask", "show", "job"],
                            "description": "게시물 카테고리 (top/new/best/ask/show/job)"
                        }
                    },
                    "required": []
                },
                handler=self.get_hn_top_stories,
            ),
            ToolDefinition(
                name="get_hn_item_detail",
                description="Hacker News 개별 아이템(게시물/댓글)의 상세 정보를 조회합니다. 댓글 트리 포함 가능합니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "item_id": {
                            "type": "integer",
                            "description": "조회할 아이템(게시물/댓글) ID"
                        },
                        "include_comments": {
                            "type": "boolean",
                            "default": False,
                            "description": "댓글 포함 여부 (기본값: false)"
                        },
                        "comment_depth": {
                            "type": "integer",
                            "default": 1,
                            "description": "댓글 트리 깊이 (기본값: 1, 최대: 3)"
                        }
                    },
                    "required": ["item_id"]
                },
                handler=self.get_hn_item_detail,
            ),
        ]

    def _extract_domain(self, url: str) -> str:
        """URL에서 도메인 추출"""
        if not url:
            return "news.ycombinator.com"
        try:
            parsed = urlparse(url)
            domain = parsed.netloc or parsed.path
            if domain.startswith("www."):
                domain = domain[4:]
            return domain if domain else "news.ycombinator.com"
        except Exception:
            return "news.ycombinator.com"

    async def _fetch_item(self, item_id: int) -> dict:
        """개별 아이템 정보 가져오기"""
        try:
            response = await self.client.get(
                f"{self.api_url}/item/{item_id}.json",
                timeout=5.0
            )
            response.raise_for_status()
            return response.json()
        except Exception:
            return None

    async def get_hn_top_stories(self, arguments: dict) -> str:
        """Hacker News 게시물 조회 - 구조화된 JSON 데이터 반환"""
        category = arguments.get("category", "top")

        # 기본 카테고리("top") 이외의 필터가 지정되면 전체 조회
        has_filter = category != "top"
        limit = None if has_filter else min(arguments.get("limit", 50), 100)

        category_endpoints = {
            "top": "topstories",
            "new": "newstories",
            "best": "beststories",
            "ask": "askstories",
            "show": "showstories",
            "job": "jobstories"
        }

        endpoint = category_endpoints.get(category, "topstories")

        try:
            response = await self.client.get(f"{self.api_url}/{endpoint}.json")
            response.raise_for_status()
            all_ids = response.json()
            story_ids = all_ids if has_filter else all_ids[:limit]

            tasks = [self._fetch_item(story_id) for story_id in story_ids]
            items = await asyncio.gather(*tasks)
            stories = [item for item in items if item is not None]

            total_score = 0
            total_comments = 0
            domain_counts = {}

            for story in stories:
                total_score += story.get("score", 0)
                total_comments += story.get("descendants", 0)
                domain = self._extract_domain(story.get("url", ""))
                domain_counts[domain] = domain_counts.get(domain, 0) + 1

            story_count = len(stories)
            avg_score = round(total_score / story_count, 2) if story_count > 0 else 0
            avg_comments = round(total_comments / story_count, 2) if story_count > 0 else 0

            top_domains = sorted(
                [{"domain": d, "count": c} for d, c in domain_counts.items()],
                key=lambda x: x["count"],
                reverse=True
            )[:10]

            structured_data = {
                "source": "Hacker News",
                "source_url": "https://news.ycombinator.com",
                "data_type": "stories",
                "category": category,
                "total_count": story_count,
                "statistics": {
                    "avg_score": avg_score,
                    "avg_comments": avg_comments,
                    "total_score": total_score,
                    "total_comments": total_comments,
                    "top_domains": top_domains
                },
                "stories": [
                    {
                        "id": story.get("id"),
                        "title": story.get("title", ""),
                        "url": story.get("url", ""),
                        "domain": self._extract_domain(story.get("url", "")),
                        "score": story.get("score", 0),
                        "by": story.get("by", ""),
                        "descendants": story.get("descendants", 0),
                        "time": story.get("time", 0),
                        "type": story.get("type", "")
                    }
                    for story in stories
                ]
            }

            return json.dumps(structured_data, ensure_ascii=False, indent=2)

        except httpx.HTTPStatusError as e:
            return json.dumps({"error": f"API 호출 실패 ({e.response.status_code})", "details": e.response.text}, ensure_ascii=False)
        except httpx.TimeoutException:
            return json.dumps({"error": "API 응답 시간 초과", "details": "잠시 후 다시 시도해주세요."}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": "예상치 못한 오류", "details": str(e)}, ensure_ascii=False)

    async def get_hn_item_detail(self, arguments: dict) -> str:
        """Hacker News 개별 아이템 상세 조회 - 댓글 트리 포함 가능"""
        item_id = arguments.get("item_id")
        if not item_id:
            return json.dumps({"error": "item_id가 필요합니다"}, ensure_ascii=False)

        include_comments = arguments.get("include_comments", False)
        comment_depth = min(arguments.get("comment_depth", 1), 3)

        try:
            item = await self._fetch_item(int(item_id))
            if not item:
                return json.dumps({"error": f"아이템을 찾을 수 없습니다: {item_id}"}, ensure_ascii=False)

            result = {
                "source": "Hacker News",
                "data_type": "item_detail",
                "item": {
                    "id": item.get("id"),
                    "type": item.get("type", ""),
                    "title": item.get("title", ""),
                    "text": item.get("text", ""),
                    "url": item.get("url", ""),
                    "domain": self._extract_domain(item.get("url", "")),
                    "score": item.get("score", 0),
                    "by": item.get("by", ""),
                    "time": item.get("time", 0),
                    "descendants": item.get("descendants", 0),
                    "kids_count": len(item.get("kids", [])),
                },
            }

            if include_comments and item.get("kids"):
                comments = await self._fetch_comment_tree(item["kids"], depth=comment_depth)
                result["comments"] = comments
                result["comments_fetched"] = len(comments)

            return json.dumps(result, ensure_ascii=False, indent=2)

        except httpx.HTTPStatusError as e:
            return json.dumps({"error": f"API 호출 실패 ({e.response.status_code})", "details": e.response.text}, ensure_ascii=False)
        except httpx.TimeoutException:
            return json.dumps({"error": "API 응답 시간 초과", "details": "잠시 후 다시 시도해주세요."}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": "예상치 못한 오류", "details": str(e)}, ensure_ascii=False)

    async def _fetch_comment_tree(self, kid_ids: list[int], depth: int = 1, max_per_level: int = 10) -> list[dict]:
        """댓글 트리를 재귀적으로 조회"""
        if depth <= 0 or not kid_ids:
            return []

        tasks = [self._fetch_item(kid_id) for kid_id in kid_ids[:max_per_level]]
        items = await asyncio.gather(*tasks)

        comments = []
        for item in items:
            if not item or item.get("deleted") or item.get("dead"):
                continue
            comment = {
                "id": item.get("id"),
                "by": item.get("by", "[삭제됨]"),
                "text": item.get("text", ""),
                "time": item.get("time", 0),
            }
            if depth > 1 and item.get("kids"):
                comment["replies"] = await self._fetch_comment_tree(
                    item["kids"], depth=depth - 1, max_per_level=5
                )
            comments.append(comment)

        return comments
