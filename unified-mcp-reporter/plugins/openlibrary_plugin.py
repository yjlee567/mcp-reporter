"""
Open Library 데이터 플러그인
도서 검색 및 상세 정보 조회
"""
import sys
import json

import httpx

from core.plugin_base import BasePlugin, ToolDefinition


class OpenLibraryPlugin(BasePlugin):
    """Open Library API - 도서 검색 및 상세 정보 조회"""

    def __init__(self):
        super().__init__()
        self.api_url = "https://openlibrary.org"
        self.covers_url = "https://covers.openlibrary.org"
        self.client = None

    async def initialize(self):
        """플러그인 초기화"""
        self.client = httpx.AsyncClient(timeout=30.0)
        print(f"  📚 Open Library API 연결: {self.api_url}", file=sys.stderr, flush=True)

    async def cleanup(self):
        """플러그인 정리"""
        if self.client:
            await self.client.aclose()

    def get_tools(self) -> list[ToolDefinition]:
        """제공하는 Tool 목록"""
        return [
            ToolDefinition(
                name="search_books",
                description="Open Library에서 도서를 검색합니다. 검색어, 정렬 기준, 언어 필터를 지정할 수 있습니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "q": {
                            "type": "string",
                            "description": "검색어 (제목, 저자, 주제 등)"
                        },
                        "sort": {
                            "type": "string",
                            "enum": [
                                "rating",
                                "readinglog",
                                "already_read",
                                "currently_reading",
                                "want_to_read",
                                "new"
                            ],
                            "description": "정렬 기준 (rating/readinglog/already_read/currently_reading/want_to_read/new)"
                        },
                        "limit": {
                            "type": "integer",
                            "default": 50,
                            "description": "반환할 최대 도서 수 (기본값: 50). 검색 결과 전체를 조회한 뒤 이 수만큼 반환합니다."
                        },
                        "language": {
                            "type": "string",
                            "description": "언어 필터 (예: 'kor', 'eng', 'jpn')"
                        }
                    },
                    "required": ["q"]
                },
                handler=self.search_books,
            ),
            ToolDefinition(
                name="get_book_detail",
                description="Open Library에서 특정 도서의 상세 정보(설명, 주제, 표지 등)를 조회합니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "work_id": {
                            "type": "string",
                            "description": "도서 work ID (예: 'OL45804W')"
                        }
                    },
                    "required": ["work_id"]
                },
                handler=self.get_book_detail,
            ),
            ToolDefinition(
                name="get_trending_books",
                description="Open Library에서 트렌딩(인기/대출이 많은) 도서 목록을 조회합니다. 현재 인기 도서, 많이 읽히는 책, 대출이 많은 책 등을 확인할 때 사용합니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "period": {
                            "type": "string",
                            "enum": ["daily", "weekly", "monthly", "yearly"],
                            "default": "weekly",
                            "description": "트렌딩 기간 (daily: 일간, weekly: 주간, monthly: 월간, yearly: 연간, yearly: 전체)"
                        },
                        "limit": {
                            "type": "integer",
                            "default": 10,
                            "description": "가져올 도서 수 (기본값: 10, 최대: 20)"
                        }
                    }
                },
                handler=self.get_trending_books,
            ),
        ]

    def _build_cover_url(self, cover_id: int, size: str = "M") -> str:
        """표지 이미지 URL 생성"""
        return f"{self.covers_url}/b/id/{cover_id}-{size}.jpg"

    def _extract_work_id(self, key: str) -> str:
        """'/works/OL45804W' 형태에서 work_id 추출"""
        if not key:
            return ""
        return key.split("/")[-1]

    async def search_books(self, arguments: dict) -> str:
        """도서 검색 - 구조화된 JSON 데이터 반환"""
        query = arguments.get("q", "")
        if not query:
            return json.dumps({"error": "검색어(q)가 필요합니다"}, ensure_ascii=False)

        # q는 필수 파라미터(=필터)이므로 API에는 limit을 전달하지 않고 전체 조회
        # 반환 시 결과 수 제한용으로만 limit 사용
        result_limit = arguments.get("limit", 50)

        # 요청 파라미터 구성
        params = {
            "q": query,
            "fields": "key,title,author_name,first_publish_year,ratings_average,ratings_count,cover_i,number_of_pages_median,subject,language,edition_count",
        }

        sort = arguments.get("sort")
        if sort:
            params["sort"] = sort

        language = arguments.get("language")
        if language:
            params["language"] = language

        try:
            response = await self.client.get(
                f"{self.api_url}/search.json",
                params=params,
            )
            response.raise_for_status()
            data = response.json()

            docs = data.get("docs", [])
            total_found = data.get("numFound", 0)

            # result_limit으로 반환 결과 수 제한
            if result_limit and len(docs) > result_limit:
                docs = docs[:result_limit]

            # 통계 계산
            rated_books = [d for d in docs if d.get("ratings_average")]
            avg_rating = (
                round(sum(d["ratings_average"] for d in rated_books) / len(rated_books), 2)
                if rated_books else 0
            )
            total_ratings = sum(d.get("ratings_count", 0) for d in docs)

            books = []
            for doc in docs:
                cover_id = doc.get("cover_i")
                work_id = self._extract_work_id(doc.get("key", ""))

                books.append({
                    "work_id": work_id,
                    "key": work_id,  # extract 경로 호환성
                    "title": doc.get("title", ""),
                    "authors": doc.get("author_name", []),
                    "first_publish_year": doc.get("first_publish_year"),
                    "rating": doc.get("ratings_average"),
                    "ratings_count": doc.get("ratings_count", 0),
                    "cover_url": self._build_cover_url(cover_id) if cover_id else None,
                    "pages": doc.get("number_of_pages_median"),
                    "edition_count": doc.get("edition_count", 0),
                    "subjects": (doc.get("subject") or [])[:5],
                })

            structured_data = {
                "source": "Open Library",
                "source_url": self.api_url,
                "data_type": "book_search",
                "query": query,
                "total_found": total_found,
                "returned_count": len(books),
                "statistics": {
                    "avg_rating": avg_rating,
                    "total_ratings": total_ratings,
                    "rated_count": len(rated_books),
                },
                "books": books,
            }

            return json.dumps(structured_data, ensure_ascii=False, indent=2)

        except httpx.HTTPStatusError as e:
            return json.dumps(
                {"error": f"API 호출 실패 ({e.response.status_code})", "details": e.response.text},
                ensure_ascii=False,
            )
        except httpx.TimeoutException:
            return json.dumps(
                {"error": "API 응답 시간 초과", "details": "잠시 후 다시 시도해주세요."},
                ensure_ascii=False,
            )
        except Exception as e:
            return json.dumps(
                {"error": "예상치 못한 오류", "details": str(e)},
                ensure_ascii=False,
            )

    async def get_book_detail(self, arguments: dict) -> str:
        """도서 상세 정보 조회 - 설명, 주제, 표지 등"""
        work_id = (
            arguments.get("work_id")
            or arguments.get("id")
            or arguments.get("key")
            or ""
        )
        if not work_id:
            return json.dumps({"error": "work_id가 필요합니다"}, ensure_ascii=False)

        try:
            response = await self.client.get(
                f"{self.api_url}/works/{work_id}.json",
            )
            response.raise_for_status()
            data = response.json()

            # description 추출 (문자열 또는 {"type": "...", "value": "..."} 형태)
            description_raw = data.get("description", "")
            if isinstance(description_raw, dict):
                description = description_raw.get("value", "")
            else:
                description = str(description_raw)

            # 표지 URL 구성
            covers = data.get("covers", [])
            cover_url = self._build_cover_url(covers[0]) if covers else None

            # 저자 정보 추출
            authors = []
            for author_entry in data.get("authors", []):
                author_ref = author_entry.get("author", {})
                author_key = author_ref.get("key", "") if isinstance(author_ref, dict) else ""
                authors.append(author_key.split("/")[-1] if author_key else "")

            # 저자 이름 조회 (병렬)
            author_names = await self._fetch_author_names(authors)

            result = {
                "source": "Open Library",
                "data_type": "book_detail",
                "work": {
                    "work_id": work_id,
                    "title": data.get("title", ""),
                    "authors": author_names,
                    "description": description,
                    "subjects": (data.get("subjects") or [])[:20],
                    "cover_url": cover_url,
                    "first_publish_date": data.get("first_publish_date", ""),
                    "links": [
                        {"title": link.get("title", ""), "url": link.get("url", "")}
                        for link in (data.get("links") or [])
                    ],
                    "work_url": f"{self.api_url}/works/{work_id}",
                },
            }

            return json.dumps(result, ensure_ascii=False, indent=2)

        except httpx.HTTPStatusError as e:
            return json.dumps(
                {"error": f"API 호출 실패 ({e.response.status_code})", "details": e.response.text},
                ensure_ascii=False,
            )
        except httpx.TimeoutException:
            return json.dumps(
                {"error": "API 응답 시간 초과", "details": "잠시 후 다시 시도해주세요."},
                ensure_ascii=False,
            )
        except Exception as e:
            return json.dumps(
                {"error": "예상치 못한 오류", "details": str(e)},
                ensure_ascii=False,
            )

    async def _fetch_author_names(self, author_ids: list[str]) -> list[str]:
        """저자 ID 목록에서 이름을 병렬 조회"""
        if not author_ids:
            return []

        async def fetch_one(author_id: str) -> str:
            if not author_id:
                return ""
            try:
                resp = await self.client.get(
                    f"{self.api_url}/authors/{author_id}.json",
                    timeout=5.0,
                )
                resp.raise_for_status()
                return resp.json().get("name", author_id)
            except Exception:
                return author_id

        import asyncio
        names = await asyncio.gather(*[fetch_one(aid) for aid in author_ids])
        return [n for n in names if n]

    async def get_trending_books(self, arguments: dict) -> str:
        """트렌딩 도서 목록 조회 - 구조화된 JSON 데이터 반환"""
        period = arguments.get("period", "weekly")
        limit = min(arguments.get("limit", 10), 20)

        try:
            # trending API는 응답이 크므로 타임아웃 여유 확보
            response = await self.client.get(
                f"{self.api_url}/trending/{period}.json",
                timeout=60.0,
            )
            response.raise_for_status()
            data = response.json()

            works = data.get("works", [])[:limit]

            if not works:
                return json.dumps({
                    "source": "Open Library",
                    "data_type": "trending_books",
                    "period": period,
                    "returned_count": 0,
                    "books": [],
                    "note": f"trending/{period} 결과가 비어있습니다",
                }, ensure_ascii=False, indent=2)

            books = []
            for work in works:
                cover_id = work.get("cover_i")
                work_id = self._extract_work_id(work.get("key", ""))

                books.append({
                    "work_id": work_id,
                    "key": work_id,
                    "title": work.get("title", ""),
                    "authors": work.get("author_name", []),
                    "first_publish_year": work.get("first_publish_year"),
                    "cover_url": self._build_cover_url(cover_id) if cover_id else None,
                    "edition_count": work.get("edition_count", 0),
                    "has_fulltext": work.get("has_fulltext", False),
                })

            structured_data = {
                "source": "Open Library",
                "source_url": self.api_url,
                "data_type": "trending_books",
                "period": period,
                "returned_count": len(books),
                "books": books,
            }

            return json.dumps(structured_data, ensure_ascii=False, indent=2)

        except httpx.HTTPStatusError as e:
            return json.dumps(
                {"error": f"API 호출 실패 ({e.response.status_code})", "details": e.response.text[:200]},
                ensure_ascii=False,
            )
        except httpx.TimeoutException:
            return json.dumps(
                {"error": "API 응답 시간 초과", "details": f"trending/{period} 요청이 60초 내에 완료되지 않았습니다."},
                ensure_ascii=False,
            )
        except Exception as e:
            return json.dumps(
                {"error": "예상치 못한 오류", "details": str(e)[:200]},
                ensure_ascii=False,
            )
