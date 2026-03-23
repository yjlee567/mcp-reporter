"""
PokeAPI 데이터 플러그인
포켓몬 목록 조회, 상세 정보, 종 정보 제공
"""
import sys
import json
import asyncio

import httpx

from core.plugin_base import BasePlugin, ToolDefinition


class PokeAPIPlugin(BasePlugin):
    """PokeAPI - 포켓몬 목록, 상세 정보, 종 정보 조회"""

    def __init__(self):
        super().__init__()
        self.api_url = "https://pokeapi.co/api/v2"
        self.client = None

    async def initialize(self):
        """플러그인 초기화"""
        self.client = httpx.AsyncClient(timeout=30.0)
        print(f"  🎮 PokeAPI 연결: {self.api_url}", file=sys.stderr, flush=True)

    async def cleanup(self):
        """플러그인 정리"""
        if self.client:
            await self.client.aclose()

    def get_tools(self) -> list[ToolDefinition]:
        """제공하는 Tool 목록"""
        return [
            ToolDefinition(
                name="get_pokemon_list",
                description="포켓몬 목록을 조회합니다. 타입 필터, 개수, offset을 지정할 수 있습니다. sort_by를 지정하면 능력치를 포함하여 정렬된 결과를 반환합니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "limit": {
                            "type": "integer",
                            "default": 100,
                            "description": "가져올 포켓몬 수 (기본값: 100, 최대: 100). type 필터 지정 시 전체 조회되므로 무시됩니다."
                        },
                        "offset": {
                            "type": "integer",
                            "default": 0,
                            "description": "시작 offset (기본값: 0)"
                        },
                        "type": {
                            "type": "string",
                            "description": "타입 필터 (예: 'fire', 'water', 'grass'). 지정 시 해당 타입 포켓몬만 반환"
                        },
                        "sort_by": {
                            "type": "string",
                            "description": "정렬 기준 능력치 (예: 'attack', 'defense', 'speed', 'hp', 'special-attack', 'special-defense'). 지정 시 각 포켓몬의 능력치를 조회하여 정렬합니다."
                        },
                        "sort_order": {
                            "type": "string",
                            "enum": ["asc", "desc"],
                            "default": "desc",
                            "description": "정렬 순서 (기본값: desc)"
                        }
                    },
                    "required": []
                },
                handler=self.get_pokemon_list,
            ),
            ToolDefinition(
                name="get_pokemon_detail",
                description="특정 포켓몬의 상세 정보(타입, 능력치, 특성, 이미지 등)를 조회합니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "name_or_id": {
                            "type": "string",
                            "description": "포켓몬 이름 또는 ID (예: 'pikachu' 또는 '25')"
                        }
                    },
                    "required": ["name_or_id"]
                },
                handler=self.get_pokemon_detail,
            ),
            ToolDefinition(
                name="get_pokemon_species",
                description="포켓몬 종 정보(설명, 진화 조건, 서식지, 전설/희귀 여부 등)를 조회합니다.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "name_or_id": {
                            "type": "string",
                            "description": "포켓몬 이름 또는 ID (예: 'pikachu' 또는 '25')"
                        }
                    },
                    "required": ["name_or_id"]
                },
                handler=self.get_pokemon_species,
            ),
        ]

    def _extract_id_from_url(self, url: str) -> str:
        """API URL에서 리소스 ID 추출"""
        if not url:
            return ""
        return url.rstrip("/").split("/")[-1]

    async def _fetch_json(self, url: str) -> dict | None:
        """URL에서 JSON 데이터 조회"""
        try:
            response = await self.client.get(url, timeout=10.0)
            response.raise_for_status()
            return response.json()
        except Exception:
            return None

    async def get_pokemon_list(self, arguments: dict) -> str:
        """포켓몬 목록 조회 - 구조화된 JSON 데이터 반환"""
        offset = arguments.get("offset", 0)
        type_filter = arguments.get("type")
        sort_by = arguments.get("sort_by")
        sort_order = arguments.get("sort_order", "desc")

        # 필터(type) 있으면 전체 조회, 없으면 limit 적용
        has_filter = bool(type_filter)
        limit = None if has_filter else min(arguments.get("limit", 100), 100)

        try:
            if type_filter:
                # 타입 필터: /type/{type} 엔드포인트 → 전체 조회
                response = await self.client.get(f"{self.api_url}/type/{type_filter.lower()}")
                response.raise_for_status()
                type_data = response.json()

                all_pokemon = type_data.get("pokemon", [])
                total_count = len(all_pokemon)
                target = all_pokemon[offset:]

                pokemon_list = []
                for entry in target:
                    poke_info = entry.get("pokemon", {})
                    pokemon_id = self._extract_id_from_url(poke_info.get("url", ""))
                    pokemon_list.append({
                        "pokemon_id": int(pokemon_id) if pokemon_id.isdigit() else pokemon_id,
                        "name": poke_info.get("name", ""),
                        "types": [type_filter.lower()],
                    })
            else:
                # 일반 목록: /pokemon 엔드포인트 사용
                response = await self.client.get(
                    f"{self.api_url}/pokemon",
                    params={"limit": limit, "offset": offset},
                )
                response.raise_for_status()
                data = response.json()

                total_count = data.get("count", 0)
                results = data.get("results", [])

                pokemon_list = []
                for entry in results:
                    pokemon_id = self._extract_id_from_url(entry.get("url", ""))
                    pokemon_list.append({
                        "pokemon_id": int(pokemon_id) if pokemon_id.isdigit() else pokemon_id,
                        "name": entry.get("name", ""),
                    })

            # sort_by가 지정되면 각 포켓몬의 능력치를 병렬 조회하여 포함 및 정렬
            if sort_by and pokemon_list:
                pokemon_list = await self._enrich_and_sort(
                    pokemon_list, sort_by, sort_order
                )

            structured_data = {
                "source": "PokeAPI",
                "source_url": self.api_url,
                "data_type": "pokemon_list",
                "total_count": total_count,
                "returned_count": len(pokemon_list),
                "offset": offset,
                "type_filter": type_filter,
                "sort_by": sort_by,
                "sort_order": sort_order if sort_by else None,
                "pokemon": pokemon_list,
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

    async def get_pokemon_detail(self, arguments: dict) -> str:
        """포켓몬 상세 정보 조회"""
        name_or_id = (
            arguments.get("name_or_id")
            or arguments.get("name")
            or arguments.get("id")
            or ""
        )
        if not name_or_id:
            return json.dumps({"error": "name_or_id가 필요합니다"}, ensure_ascii=False)

        identifier = str(name_or_id).lower().strip()

        try:
            response = await self.client.get(f"{self.api_url}/pokemon/{identifier}")
            response.raise_for_status()
            data = response.json()

            # 타입 추출
            types = [t["type"]["name"] for t in data.get("types", [])]

            # 능력치 추출
            stats = {}
            for stat_entry in data.get("stats", []):
                stat_name = stat_entry.get("stat", {}).get("name", "")
                stats[stat_name] = {
                    "base": stat_entry.get("base_stat", 0),
                    "effort": stat_entry.get("effort", 0),
                }

            # 특성 추출
            abilities = [
                {
                    "name": a["ability"]["name"],
                    "is_hidden": a.get("is_hidden", False),
                }
                for a in data.get("abilities", [])
            ]

            # 이미지 URL 추출
            sprites = data.get("sprites", {})
            other = sprites.get("other", {})
            official_artwork = other.get("official-artwork", {})
            image_url = (
                official_artwork.get("front_default")
                or sprites.get("front_default")
            )

            result = {
                "source": "PokeAPI",
                "data_type": "pokemon_detail",
                "pokemon": {
                    "id": data.get("id"),
                    "name": data.get("name", ""),
                    "height": data.get("height", 0),
                    "weight": data.get("weight", 0),
                    "base_experience": data.get("base_experience", 0),
                    "types": types,
                    "stats": stats,
                    "abilities": abilities,
                    "image_url": image_url,
                    "species_url": data.get("species", {}).get("url", ""),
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
    async def _fetch_stats(self, pokemon_id) -> dict:
        """
        단일 포켓몬의 능력치를 조회합니다.

        Returns:
            {"hp": 45, "attack": 49, ...} 또는 실패 시 빈 dict
        """
        try:
            response = await self.client.get(f"{self.api_url}/pokemon/{pokemon_id}")
            response.raise_for_status()
            data = response.json()
            stats = {}
            for stat_entry in data.get("stats", []):
                stat_name = stat_entry.get("stat", {}).get("name", "")
                stats[stat_name] = stat_entry.get("base_stat", 0)
            return stats
        except Exception:
            return {}

    async def _enrich_and_sort(
        self,
        pokemon_list: list[dict],
        sort_by: str,
        sort_order: str,
    ) -> list[dict]:
        """
        포켓몬 목록에 능력치를 병렬 조회하여 추가하고 정렬합니다.

        Args:
            pokemon_list: 기본 포켓몬 목록
            sort_by: 정렬 기준 능력치 이름 (예: "attack", "speed")
            sort_order: "asc" 또는 "desc"

        Returns:
            능력치가 포함되고 정렬된 포켓몬 목록
        """
        import asyncio

        tasks = [
            self._fetch_stats(p["pokemon_id"]) for p in pokemon_list
        ]
        stats_results = await asyncio.gather(*tasks, return_exceptions=True)

        for pokemon, stats in zip(pokemon_list, stats_results):
            if isinstance(stats, dict) and stats:
                pokemon["stats"] = stats
            else:
                pokemon["stats"] = {}

        reverse = sort_order != "asc"
        pokemon_list.sort(
            key=lambda p: p.get("stats", {}).get(sort_by, 0),
            reverse=reverse,
        )

        return pokemon_list



    async def get_pokemon_species(self, arguments: dict) -> str:
        """포켓몬 종 정보 조회 - 설명, 진화, 서식지 등"""
        name_or_id = (
            arguments.get("name_or_id")
            or arguments.get("name")
            or arguments.get("id")
            or ""
        )
        if not name_or_id:
            return json.dumps({"error": "name_or_id가 필요합니다"}, ensure_ascii=False)

        identifier = str(name_or_id).lower().strip()

        try:
            response = await self.client.get(f"{self.api_url}/pokemon-species/{identifier}")
            response.raise_for_status()
            data = response.json()

            # 설명 추출 (한국어 우선, 없으면 영어)
            description = self._extract_localized_text(
                data.get("flavor_text_entries", []),
                text_key="flavor_text",
            )

            # 분류 추출 (한국어 우선)
            genus = self._extract_localized_text(
                data.get("genera", []),
                text_key="genus",
            )

            # 서식지
            habitat = data.get("habitat")
            habitat_name = habitat.get("name", "") if habitat else None

            # 진화 체인 URL
            evolution_chain_url = data.get("evolution_chain", {}).get("url", "")

            # 진화 체인 조회
            evolution_chain = []
            if evolution_chain_url:
                evolution_chain = await self._fetch_evolution_chain(evolution_chain_url)

            result = {
                "source": "PokeAPI",
                "data_type": "pokemon_species",
                "species": {
                    "id": data.get("id"),
                    "name": data.get("name", ""),
                    "genus": genus,
                    "description": description,
                    "generation": data.get("generation", {}).get("name", ""),
                    "habitat": habitat_name,
                    "is_legendary": data.get("is_legendary", False),
                    "is_mythical": data.get("is_mythical", False),
                    "is_baby": data.get("is_baby", False),
                    "capture_rate": data.get("capture_rate", 0),
                    "base_happiness": data.get("base_happiness", 0),
                    "growth_rate": data.get("growth_rate", {}).get("name", ""),
                    "evolution_chain": evolution_chain,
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

    def _extract_localized_text(
        self,
        entries: list,
        text_key: str,
        preferred_languages: tuple[str, ...] = ("ko", "en"),
    ) -> str:
        """
        다국어 텍스트 목록에서 선호 언어 순서대로 텍스트 추출

        Args:
            entries: flavor_text_entries 또는 genera 등의 리스트
            text_key: 텍스트가 담긴 키 이름 ("flavor_text", "genus" 등)
            preferred_languages: 선호 언어 코드 순서

        Returns:
            추출된 텍스트 (없으면 빈 문자열)
        """
        for lang in preferred_languages:
            for entry in entries:
                if entry.get("language", {}).get("name") == lang:
                    text = entry.get(text_key, "")
                    # flavor_text의 개행/특수문자 정리
                    return text.replace("\n", " ").replace("\f", " ").strip()
        return ""

    async def _fetch_evolution_chain(self, url: str) -> list[dict]:
        """
        진화 체인 URL에서 진화 단계를 평탄화하여 반환

        Returns:
            [{"name": "bulbasaur", "stage": 1}, {"name": "ivysaur", "stage": 2}, ...]
        """
        data = await self._fetch_json(url)
        if not data:
            return []

        chain = data.get("chain", {})
        stages = []
        self._walk_chain(chain, stages, stage=1)
        return stages

    def _walk_chain(self, node: dict, stages: list, stage: int) -> None:
        """진화 체인 노드를 재귀적으로 순회하여 평탄화"""
        if not node:
            return

        species = node.get("species", {})
        name = species.get("name", "")
        pokemon_id = self._extract_id_from_url(species.get("url", ""))

        if name:
            entry = {
                "name": name,
                "pokemon_id": int(pokemon_id) if pokemon_id.isdigit() else pokemon_id,
                "stage": stage,
            }

            # 진화 조건 추출 (첫 번째 조건만)
            details_list = node.get("evolution_details", [])
            if details_list:
                detail = details_list[0]
                trigger = detail.get("trigger", {}).get("name", "")
                conditions = {}
                if detail.get("min_level"):
                    conditions["min_level"] = detail["min_level"]
                if detail.get("item"):
                    conditions["item"] = detail["item"]["name"]
                if detail.get("min_happiness"):
                    conditions["min_happiness"] = detail["min_happiness"]
                if detail.get("time_of_day"):
                    conditions["time_of_day"] = detail["time_of_day"]
                if trigger:
                    entry["evolution_trigger"] = trigger
                if conditions:
                    entry["evolution_conditions"] = conditions

            stages.append(entry)

        for child in node.get("evolves_to", []):
            self._walk_chain(child, stages, stage + 1)
