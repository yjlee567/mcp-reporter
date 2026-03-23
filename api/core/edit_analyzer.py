"""
EditAnalyzer - 보고서 수정 유형 분류 및 부분 재생성

Orchestrator에서 분리된 LLM 직접 호출 모듈.
- classify_edit_type(): 수정 요청을 TYPE1/TYPE2/TYPE3으로 분류
- partial_regenerate(): 대상 섹션만 LLM으로 재생성
"""
import sys
import json
import copy
from langchain_core.messages import HumanMessage
from .utils import (
    parse_edit_type_response,
    parse_section_revision_response,
)


class EditAnalyzer:
    """
    보고서 수정 분석기.
    
    LLM을 직접 호출하여 수정 유형을 분류하고,
    부분 재생성을 수행합니다.
    """
    
    def __init__(self, session_manager, prompt_loader):
        """
        Args:
            session_manager: SessionManager 인스턴스 (LLM 인스턴스 획득용)
            prompt_loader: PromptLoader 인스턴스 (프롬프트 파일 로드용)
        """
        self.session_manager = session_manager
        self.prompt_loader = prompt_loader
    
    async def classify_edit_type(
        self,
        session_id: str,
        instruction: str,
        visualization_changes: dict,
        custom_config: dict = None,
        existing_report: dict = None,
    ) -> dict:
        """
        LLM 기반 수정 유형 분류.

        Args:
            session_id: 세션 ID
            instruction: 사용자 수정 지시사항
            visualization_changes: add_types, remove_types 포함
            custom_config: 커스텀 구성
            existing_report: 기존 보고서 데이터

        Returns:
            {
                "edit_type": "TYPE1" | "TYPE2" | "TYPE3",
                "reason": str,
                "target_sections": list[str]
            }
        """
        # 섹션 목록 추출
        section_list = ""
        if existing_report and isinstance(existing_report, dict):
            sections = existing_report.get("sections", [])
            section_list = "\n".join(
                f"- {s.get('heading') or s.get('title') or s.get('name', '제목 없음')}"
                for s in sections
            )

        # visualization_changes / custom_config 직렬화
        viz_text = json.dumps(visualization_changes, ensure_ascii=False) if visualization_changes else "(없음)"
        config_text = json.dumps(custom_config, ensure_ascii=False) if custom_config else "(없음)"

        # 프롬프트 로드
        user_prompt = self.prompt_loader.load(
            "edit_type_classification.txt",
            instruction=instruction,
            section_list=section_list or "(섹션 정보 없음)",
            visualization_changes=viz_text,
            custom_config_changes=config_text,
        )

        # 세션에서 LLM 가져오기
        session = self.session_manager.get(session_id)
        llm = session["llm"]

        # 경량 LLM 호출
        response = await llm.ainvoke([HumanMessage(content=user_prompt)])

        print(f"[EditAnalyzer] classify_edit_type 응답: {response.content[:200]}", file=sys.stderr)

        # 응답 파싱
        return parse_edit_type_response(response.content)

    async def generate_image_prompt(
        self,
        session_id: str,
        section_heading: str,
        section_content: str,
    ) -> dict:
        """
        경량 LLM 호출로 섹션 기반 DALL-E 이미지 프롬프트를 생성합니다.

        classify_edit_type()과 동일한 패턴으로 세션 LLM을 사용하며,
        ~100토큰 수준의 경량 호출입니다.

        Args:
            session_id: 세션 ID
            section_heading: 대상 섹션 제목
            section_content: 대상 섹션 본문 내용

        Returns:
            {"prompt": "영어 DALL-E 프롬프트"}
        """
        user_prompt = (
            "You are an image prompt generator for reports.\n"
            "Based on the section heading and content below, generate a single DALL-E image prompt in English.\n"
            "The prompt should visually represent the key theme of this section.\n"
            "Return ONLY a JSON object with a single key 'prompt'.\n\n"
            f"Section heading: {section_heading}\n"
            f"Section content: {section_content[:2000]}\n\n"
            'Response format (pure JSON only, no markdown):\n'
            '{"prompt": "A professional illustration of ..."}'
        )

        session = self.session_manager.get(session_id)
        llm = session["llm"]

        response = await llm.ainvoke([HumanMessage(content=user_prompt)])

        print(f"[EditAnalyzer] generate_image_prompt 응답: {response.content[:200]}", file=sys.stderr)

        # 응답 파싱
        content = response.content.strip()

        # 마크다운 코드블록 제거
        if "```" in content:
            import re
            match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
            if match:
                content = match.group(1).strip()
            else:
                content = re.sub(r'```(?:json)?\s*|\s*```', '', content).strip()

        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict) and "prompt" in parsed:
                return parsed
        except json.JSONDecodeError:
            pass

        # JSON 블록 추출 시도
        try:
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group(0))
                if isinstance(parsed, dict) and "prompt" in parsed:
                    return parsed
        except (json.JSONDecodeError, AttributeError):
            pass

        # 파싱 실패 시 원본 텍스트를 프롬프트로 사용
        print(f"[EditAnalyzer] generate_image_prompt 파싱 실패, 원본 텍스트 사용", file=sys.stderr)
        return {"prompt": content[:500]}


    async def partial_regenerate(
        self,
        session_id: str,
        existing_report: dict,
        instruction: str,
        target_sections: list,
        collected_data: str,
        accumulated_special: dict,
    ) -> dict:
        """
        TYPE2: 대상 섹션만 LLM으로 재생성하고 나머지는 유지합니다.

        Args:
            session_id: 세션 ID
            existing_report: 기존 보고서 데이터
            instruction: 사용자 수정 지시사항
            target_sections: 수정 대상 섹션 제목 목록
            collected_data: 원본 수집 데이터
            accumulated_special: 누적된 특수 지시사항

        Returns:
            수정된 보고서 데이터 (deep copy)
        """
        modified_report = copy.deepcopy(existing_report)
        session = self.session_manager.get(session_id)
        llm = session["llm"]

        accumulated_text = json.dumps(accumulated_special, ensure_ascii=False) if accumulated_special else "(없음)"

        # 대상 섹션 제목을 소문자로 정규화하여 매칭에 사용
        target_lower = [t.lower().strip() for t in target_sections]

        for idx, section in enumerate(modified_report.get("sections", [])):
            heading = section.get("heading") or section.get("title") or section.get("name", "")
            heading_lower = heading.lower().strip()

            # 대상 섹션인지 판별 (부분 매칭 지원)
            is_target = any(
                t in heading_lower or heading_lower in t
                for t in target_lower
            )
            if not is_target:
                continue

            print(f"[EditAnalyzer] partial_regenerate - 섹션 '{heading}' 재생성 중...", file=sys.stderr)

            section_json = json.dumps(section, ensure_ascii=False, indent=2)

            user_prompt = self.prompt_loader.load(
                "section_revision.txt",
                target_section_heading=heading,
                existing_section_json=section_json,
                instruction=instruction,
                collected_data=collected_data[:5000] if collected_data else "(없음)",
                accumulated_special=accumulated_text,
            )

            response = await llm.ainvoke([HumanMessage(content=user_prompt)])

            # 응답 파싱
            revised_section = parse_section_revision_response(response.content, section)
            modified_report["sections"][idx] = revised_section

            print(f"[EditAnalyzer] partial_regenerate - 섹션 '{heading}' 재생성 완료", file=sys.stderr)

        return modified_report
