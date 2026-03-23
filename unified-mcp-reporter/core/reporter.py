"""
보고서 생성 핵심 모듈
수집된 데이터를 AI로 분석하여 전문 한국어 보고서 작성
"""
import sys
import json
from datetime import datetime
from pathlib import Path
from core.llm_registry import llm_registry
from core.image_manager import ImageManager
from core.template_loader import TemplateLoader
from core.prompt_loader import PromptLoader


class Reporter:
    """
    보고서 생성 핵심 클래스
    
    역할:
    - 수집된 데이터를 LLM으로 분석
    - 전문 한국어 보고서 작성
    - 템플릿 기반 보고서 구조 제공
    - 파일 저장 없이 텍스트로 반환
    """
    
    def __init__(self):
        self.image_manager = ImageManager()
        self.template_loader = TemplateLoader()
        self.prompt_loader = PromptLoader()
    
    def _recover_truncated_json(self, json_str: str, title: str, error_msg: str) -> dict:
        """
        잘린 JSON에서 완성된 섹션 + 부분 잘린 마지막 섹션 복구
        
        Args:
            json_str: 잘린 JSON 문자열
            title: 보고서 제목
            error_msg: 파싱 에러 메시지
        
        Returns:
            복구된 report_data 또는 None
        """
        try:
            # 1단계: sections 배열 찾기
            import re
            
            # "sections": [ 패턴 찾기
            sections_match = re.search(r'"sections"\s*:\s*\[', json_str)
            if not sections_match:
                print(f"   ❌ sections 배열을 찾을 수 없음", file=sys.stderr, flush=True)
                return None
            
            sections_start = sections_match.end()
            
            # 2단계: 완전히 닫힌 섹션들 찾기 + 마지막 잘린 섹션 위치 추적
            recovered_sections = []
            depth = 0
            current_section_start = None
            last_incomplete_start = None
            i = sections_start
            
            while i < len(json_str):
                char = json_str[i]
                
                # 문자열 내부 건너뛰기 (따옴표 안의 중괄호 무시)
                if char == '"':
                    i += 1
                    while i < len(json_str):
                        if json_str[i] == '\\':
                            i += 2  # 이스케이프 문자 건너뛰기
                            continue
                        if json_str[i] == '"':
                            break
                        i += 1
                    i += 1
                    continue
                
                if char == '{':
                    if depth == 0:
                        current_section_start = i
                    depth += 1
                elif char == '}':
                    depth -= 1
                    if depth == 0 and current_section_start is not None:
                        # 완전히 닫힌 섹션 발견
                        section_str = json_str[current_section_start:i+1]
                        try:
                            section_obj = json.loads(section_str)
                            recovered_sections.append(section_obj)
                            print(f"   ✅ 섹션 복구: {section_obj.get('heading', 'Unknown')}", file=sys.stderr, flush=True)
                        except json.JSONDecodeError:
                            print(f"   ⚠️  섹션 파싱 실패, 건너뜀", file=sys.stderr, flush=True)
                        current_section_start = None
                elif char == ']':
                    # sections 배열 끝
                    if depth == 0:
                        break
                
                i += 1
            
            # 3단계: 마지막 잘린 섹션 부분 복구 시도
            if current_section_start is not None and depth > 0:
                truncated_str = json_str[current_section_start:]
                partial_section = self._recover_partial_section(truncated_str)
                if partial_section:
                    recovered_sections.append(partial_section)
                    print(f"   🔧 잘린 섹션 부분 복구: {partial_section.get('heading', 'Unknown')}", file=sys.stderr, flush=True)
            
            # 4단계: 복구된 섹션이 있으면 report_data 구성
            if recovered_sections:
                print(f"   ✅ {len(recovered_sections)}개 섹션 복구 완료", file=sys.stderr, flush=True)
                
                # title 추출 시도
                title_match = re.search(r'"title"\s*:\s*"([^"]*)"', json_str)
                recovered_title = title_match.group(1) if title_match else title
                
                # metadata 추출 시도
                metadata = {
                    "created_at": datetime.now().strftime("%Y-%m-%d"),
                    "source": "분석 데이터",
                    "data_count": 0,
                    "summary": "",
                    "partial": True,
                    "warning": "응답이 잘려 일부 섹션이 불완전할 수 있습니다.",
                    "parse_error": error_msg
                }
                
                # metadata 추출 시도
                metadata_match = re.search(r'"metadata"\s*:\s*\{([^}]*)\}', json_str)
                if metadata_match:
                    try:
                        metadata_str = "{" + metadata_match.group(1) + "}"
                        parsed_metadata = json.loads(metadata_str)
                        metadata.update(parsed_metadata)
                    except:
                        pass
                
                return {
                    "title": recovered_title,
                    "sections": recovered_sections,
                    "metadata": metadata
                }
            
            # 5단계: 복구 가능한 섹션이 없음
            print(f"   ❌ 복구 가능한 섹션이 없음", file=sys.stderr, flush=True)
            return None
        
        except Exception as e:
            print(f"   ❌ 복구 중 예외 발생: {str(e)}", file=sys.stderr, flush=True)
            return None

    def _recover_partial_section(self, truncated_str: str) -> dict:
        """
        잘린 섹션 문자열에서 가능한 필드를 추출하여 부분 복구
        
        heading, content 등 완성된 필드만 추출하고,
        잘린 content는 잘린 부분까지만 사용합니다.
        
        Args:
            truncated_str: 잘린 섹션 JSON 문자열 (여는 { 포함)
        
        Returns:
            부분 복구된 섹션 dict 또는 None
        """
        import re
        
        # heading 추출
        heading_match = re.search(r'"heading"\s*:\s*"([^"]*)"', truncated_str)
        if not heading_match:
            # title 또는 name 필드로 폴백
            heading_match = re.search(r'"(?:title|name)"\s*:\s*"([^"]*)"', truncated_str)
        
        if not heading_match:
            return None
        
        heading = heading_match.group(1)
        
        # level 추출
        level_match = re.search(r'"level"\s*:\s*(\d+)', truncated_str)
        level = int(level_match.group(1)) if level_match else 1
        
        # content 추출 (잘린 경우 잘린 부분까지 사용)
        content = ""
        content_match = re.search(r'"content"\s*:\s*"', truncated_str)
        if content_match:
            content_start = content_match.end()
            # 닫는 따옴표 찾기 (이스케이프된 따옴표 무시)
            j = content_start
            while j < len(truncated_str):
                if truncated_str[j] == '\\':
                    j += 2
                    continue
                if truncated_str[j] == '"':
                    content = truncated_str[content_start:j]
                    break
                j += 1
            else:
                # 닫는 따옴표 없음 → 잘린 content, 있는 부분까지 사용
                content = truncated_str[content_start:]
                # JSON 이스케이프 정리
                content = content.rstrip('\\')
        
        # JSON 이스케이프 디코딩
        try:
            content = content.encode().decode('unicode_escape')
        except (UnicodeDecodeError, ValueError):
            pass
        
        if not content:
            # content가 없어도 heading이 있으면 빈 섹션으로 복구
            content = "(내용이 잘려 복구되지 않았습니다)"
        
        section = {
            "heading": heading,
            "level": level,
            "content": content,
            "elements": [
                {"type": "text", "value": content}
            ],
            "children": [],
            "_partial": True  # 부분 복구 표시
        }
        
        return section

    @staticmethod
    def _get_output_tokens(usage: dict) -> int:
        """
        LLM 응답의 출력 토큰 수를 Provider에 관계없이 추출
        
        Provider별 키 매핑:
        - Anthropic: output_tokens
        - OpenAI: completion_tokens
        - Gemini: completion_tokens (candidates_token_count에서 변환됨)
        
        Args:
            usage: LLM 응답의 usage dict
        
        Returns:
            출력 토큰 수 (정보 없으면 0)
        """
        if not usage or not isinstance(usage, dict):
            return 0
        return (
            usage.get("output_tokens")
            or usage.get("completion_tokens")
            or 0
        )
    
    async def list_templates_handler(self, arguments: dict) -> str:
        """템플릿 목록 조회 핸들러"""
        try:
            templates = self.template_loader.list_available_templates()
            
            return json.dumps({
                "status": "success",
                "templates": templates,
                "count": len(templates)
            }, ensure_ascii=False)
        
        except Exception as e:
            import traceback
            error_msg = f"❌ 템플릿 목록 조회 실패: {str(e)}"
            print(error_msg, file=sys.stderr, flush=True)
            print(traceback.format_exc(), file=sys.stderr, flush=True)
            
            return json.dumps({
                "status": "error",
                "message": error_msg
            }, ensure_ascii=False)

    async def generate_report_handler(self, arguments: dict) -> str:
        """보고서 생성 핸들러"""
        try:
            data_raw = arguments["data"]
            title = arguments["title"]
            template_id = arguments.get("template_id", "default")
            custom_sections = arguments.get("custom_sections", [])
            custom_config = arguments.get("custom_config", {})
            report_type = arguments.get("report_type", "analytical")
            llm_provider_name = arguments.get("llm_provider", "anthropic")
            llm_model = arguments.get("llm_model")
            
            # custom_config의 None 값을 기본값으로 교체
            if custom_config:
                if custom_config.get("sections") is None:
                    custom_config["sections"] = []
                if custom_config.get("mode") is None:
                    custom_config["mode"] = "append"
                if custom_config.get("position") is None:
                    custom_config["position"] = "end"
                if custom_config.get("style") is None:
                    custom_config["style"] = "standard"
                if custom_config.get("special_instructions") is None:
                    custom_config["special_instructions"] = ""
                if custom_config.get("base_template") is None:
                    custom_config["base_template"] = "default"
                
                # length 슬롯이 남아있으면 평탄화 후 제거 (방어 코드)
                length = custom_config.pop("length", None)
                if isinstance(length, dict):
                    if "style" in length:
                        custom_config["style"] = length["style"]
                    if "max_chars" in length:
                        custom_config["max_chars"] = length["max_chars"]
                    if "paragraphs_per_section" in length:
                        custom_config["paragraphs_per_section"] = length["paragraphs_per_section"]
                    if "section_lengths" in length and isinstance(length["section_lengths"], list):
                        custom_config["section_lengths"] = length["section_lengths"]
                    print(f"[Reporter] length 슬롯 평탄화 처리 완료", file=sys.stderr, flush=True)
            
            print(f"📝 보고서 생성 시작: {title}", file=sys.stderr, flush=True)
            print(f"   템플릿: {template_id}", file=sys.stderr, flush=True)
            if custom_sections:
                print(f"   커스텀 섹션 (구버전): {custom_sections}", file=sys.stderr, flush=True)
            if custom_config:
                print(f"   커스텀 구성 (신버전): {custom_config}", file=sys.stderr, flush=True)
            print(f"   LLM Provider: {llm_provider_name}", file=sys.stderr, flush=True)
            print(f"   보고서 유형: {report_type}", file=sys.stderr, flush=True)
            
            # data 파라미터 처리 (string/dict 모두 지원)
            if isinstance(data_raw, str):
                data = data_raw
                print(f"   데이터 타입: string (길이: {len(data)})", file=sys.stderr, flush=True)
            elif isinstance(data_raw, dict):
                data = json.dumps(data_raw, ensure_ascii=False, indent=2)
                print(f"   데이터 타입: dict → string 변환", file=sys.stderr, flush=True)
            elif isinstance(data_raw, list):
                data = json.dumps(data_raw, ensure_ascii=False, indent=2)
                print(f"   데이터 타입: list → string 변환", file=sys.stderr, flush=True)
            else:
                data = str(data_raw)
                print(f"   데이터 타입: {type(data_raw).__name__} → string 변환", file=sys.stderr, flush=True)
            
            # 템플릿 로드 및 custom_config 처리
            # document 타입은 LLM이 주제 기반으로 섹션을 자유 생성하므로 템플릿 섹션 구조를 사용하지 않음
            if report_type == "document":
                template = {
                    "id": "document",
                    "name": "문서형 보고서",
                    "description": f"'{title}' 주제에 대한 문서형 보고서. LLM이 주제에 맞는 섹션을 자유 구성합니다.",
                    "sections": []  # 빈 섹션 → LLM이 자유 생성
                }
                print(f"📄 문서형 보고서: 템플릿 섹션 없이 LLM 자유 생성 모드", file=sys.stderr, flush=True)
            else:
                template = self._load_template_with_config(
                    template_id, custom_sections, custom_config
                )
            
            # LLM Provider 가져오기
            from config import Config
            
            try:
                llm_config = Config.get_llm_config(llm_provider_name)
                api_key = llm_config["api_key"]
                model = llm_model or llm_config["model"]
                
                if not api_key:
                    error_msg = f"❌ {llm_provider_name} API 키가 설정되지 않았습니다."
                    print(error_msg, file=sys.stderr, flush=True)
                    return json.dumps({
                        "status": "error",
                        "message": error_msg
                    }, ensure_ascii=False)
            except ValueError as e:
                error_msg = f"❌ LLM 설정 오류: {str(e)}"
                print(error_msg, file=sys.stderr, flush=True)
                return json.dumps({
                    "status": "error",
                    "message": error_msg
                }, ensure_ascii=False)
            
            # LLM Provider 초기화
            llm_provider = llm_registry.get_provider(
                provider_name=llm_provider_name,
                model=model,
                api_key=api_key
            )
            
            # 프롬프트 생성
            system_prompt, user_prompt, prohibition_rules, remove_types, add_types = self._build_prompts(
                template, title, data, custom_config, report_type
            )
            
            # LLM 호출
            print(f"🤖 LLM 호출 중...", file=sys.stderr, flush=True)
            
            # 보고서 생성용 max_tokens 설정 (Provider별 최적값)
            report_max_tokens = self._get_provider_max_tokens(llm_provider_name)
            
            print(f"   Provider: {llm_provider_name}, max_tokens: {report_max_tokens}", file=sys.stderr, flush=True)
            
            # 섹션 수 기반 사전 분할 판단
            from config import Config
            section_count = len(template.get("sections", []))
            section_split_threshold = Config.REPORT_SECTION_SPLIT_THRESHOLD
            token_overflow_threshold = Config.REPORT_TOKEN_OVERFLOW_THRESHOLD
            
            if section_count >= section_split_threshold:
                # 섹션 수가 임계값 이상이면 처음부터 섹션별 분할 생성
                print(
                    f"📊 섹션 수 {section_count} ≥ 임계값 {section_split_threshold} → 섹션별 분할 생성 모드",
                    file=sys.stderr, flush=True,
                )
                report_data = await self._generate_section_by_section(
                    llm_provider, llm_provider_name, system_prompt,
                    template, title, data, custom_config, report_type,
                    report_max_tokens,
                )
            else:
                # 1회 호출 시도
                response = await llm_provider.complete(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.7,
                    max_tokens=report_max_tokens
                )
                llm_response = response.content
                
                # 토큰 사용량 확인 및 초과 감지
                output_tokens = self._get_output_tokens(response.usage)
                token_usage_ratio = output_tokens / report_max_tokens if report_max_tokens > 0 else 0
                
                print(f"✅ LLM 응답 수신 - Provider: {llm_provider_name}, 길이: {len(llm_response)} 문자, 출력 토큰: {output_tokens}/{report_max_tokens} ({token_usage_ratio:.0%})", file=sys.stderr, flush=True)
                
                # JSON 파싱
                report_data = self._parse_llm_response(llm_response, title, data)
                
                # 토큰 초과 감지 → 섹션별 분할 생성으로 자동 전환
                is_partial = report_data and report_data.get("metadata", {}).get("partial")
                if is_partial and token_usage_ratio >= token_overflow_threshold:
                    print(
                        f"🔄 토큰 초과 감지 (사용률 {token_usage_ratio:.0%} ≥ {token_overflow_threshold:.0%}) → 섹션별 분할 생성으로 전환",
                        file=sys.stderr, flush=True,
                    )
                    report_data = await self._generate_section_by_section(
                        llm_provider, llm_provider_name, system_prompt,
                        template, title, data, custom_config, report_type,
                        report_max_tokens,
                    )
            
            # 문서형 보고서: 차트/표 강제 제거 (프롬프트에서 지시했지만 LLM이 무시할 수 있으므로 후처리에서 보장)
            is_document_type = report_type == "document"
            if is_document_type and report_data:
                self._strip_visual_elements_for_document(report_data)
            
            # 후처리: content/elements에 포함된 마크다운 테이블을 tables 배열로 변환
            if report_data:
                self._extract_markdown_tables_from_sections(report_data)
            
            # 후처리: prohibition_rules 검증 및 위반 항목 제거
            if prohibition_rules and report_data:
                self._enforce_prohibition_rules(report_data, prohibition_rules, add_types)
            
            # 후처리: add_types image 요청이 artifacts에 반영됐는지 검증 및 보장
            if add_types:
                self._ensure_add_types_artifacts(report_data, add_types)
            
            # 하위 호환성: 기존 sections[].images → artifacts[] 마이그레이션
            self._migrate_section_images_to_artifacts(report_data)
            
            # 이미지 생성 파이프라인 (artifacts[] 단일 경로)
            print(f"[DEBUG] 이미지 생성 파이프라인 체크 - remove_types: {remove_types}, add_types: {add_types}", file=sys.stderr, flush=True)
            
            # remove_types에서 이미지 제거 여부 판단 (문자열/dict 형식 모두 지원)
            image_removed = any(
                (item == "image") if isinstance(item, str)
                else (isinstance(item, dict) and item.get("type") == "image" and item.get("mode", "all") == "all")
                for item in remove_types
            )
            
            # add_types에 image 요청이 있으면 remove_types보다 우선 (add_types > remove_types)
            image_add_requests = [
                item for item in add_types
                if isinstance(item, dict) and item.get("type") == "image"
            ]
            if image_removed and image_add_requests:
                print(f"🛡️  add_types에 image 요청 있음 → remove_types의 image 전체 스킵 해제", file=sys.stderr, flush=True)
                image_removed = False
            
            if image_removed:
                print(f"⏭️  이미지 생성 스킵 (remove_types에 'image' 포함, add_types에 image 없음)", file=sys.stderr, flush=True)
                # artifacts에서 이미지 타입도 제거
                if "artifacts" in report_data:
                    report_data["artifacts"] = [
                        a for a in report_data["artifacts"]
                        if a.get("type") != "image"
                    ]
            
            # artifacts 처리 (add_types 우선순위 적용)
            await self.image_manager.process_artifacts(report_data, llm_provider_name, remove_types, add_types)
            
            # 최종 정리: URL이 없는 이미지/차트 요소 제거
            self.image_manager.cleanup_failed_elements(report_data)
            
            # 파일명 생성
            date_str = datetime.now().strftime('%Y-%m-%d')
            safe_title = report_data.get("title", title).replace(' ', '_').replace('/', '_').replace('\\', '_')
            import re
            safe_title = re.sub(r'[^\w가-힣]', '_', safe_title)
            
            # JSON으로 반환
            result = {
                "status": "success",
                "report": report_data,
                "suggested_title": report_data.get("title", title),
                "template": {
                    "id": template["id"],
                    "name": template["name"]
                },
                "metadata": {
                    "report_type": report_type,
                    "llm_provider": llm_provider_name,
                    "llm_model": model,
                    "date": date_str
                }
            }
            
            result_json = json.dumps(result, ensure_ascii=False)
            
            if not result_json or not result_json.strip():
                error_msg = "반환값이 비어있습니다"
                print(f"[ReporterPlugin] 에러: {error_msg}", file=sys.stderr, flush=True)
                return json.dumps({
                    "status": "error",
                    "message": error_msg
                }, ensure_ascii=False)
            
            return result_json
        
        except Exception as e:
            import traceback
            error_msg = f"❌ 보고서 생성 실패: {str(e)}"
            print(error_msg, file=sys.stderr, flush=True)
            print(traceback.format_exc(), file=sys.stderr, flush=True)
            
            error_result = json.dumps({
                "status": "error",
                "message": error_msg,
                "details": traceback.format_exc()
            }, ensure_ascii=False)
            
            print(f"[ReporterPlugin] 에러 반환값 타입: {type(error_result)}", file=sys.stderr, flush=True)
            print(f"[ReporterPlugin] 에러 반환값 길이: {len(error_result)}", file=sys.stderr, flush=True)
            print(f"[ReporterPlugin] 에러 반환값 앞 200자: {error_result[:200]}", file=sys.stderr, flush=True)
            
            return error_result

    def _load_template_with_config(self, template_id: str, custom_sections: list, custom_config: dict) -> dict:
        """
        템플릿 로드 및 custom_config 처리
        
        Args:
            template_id: 템플릿 ID
            custom_sections: 커스텀 섹션 목록 (구버전)
            custom_config: 커스텀 구성 (신버전)
        
        Returns:
            처리된 템플릿 딕셔너리
        """
        try:
            # custom_config 우선순위 처리
            if custom_config and custom_config.get("sections"):
                mode = custom_config.get("mode", "append")
                position = custom_config.get("position", "end")
                anchor = custom_config.get("anchor")
                index = custom_config.get("index")
                custom_section_names = custom_config["sections"]
                base_template_id = custom_config.get("base_template", "default")
                
                print(f"🎨 커스텀 섹션 구성 (mode={mode}, position={position})...", file=sys.stderr, flush=True)
                
                if mode == "replace":
                    # replace 모드: custom_config.sections만 사용
                    print(f"   모드: replace - 사용자 섹션만 사용", file=sys.stderr, flush=True)
                    template = {
                        "id": "custom",
                        "name": "사용자 정의 보고서",
                        "description": "사용자가 요청한 섹션으로 구성된 보고서",
                        "sections": []
                    }
                    
                    for section_name in custom_section_names:
                        template["sections"].append({
                            "heading": section_name,
                            "level": 1,
                            "description": f"{section_name}에 대한 분석 내용",
                            "include_table": True
                        })
                    
                    final_sections = custom_section_names
                    print(f"[DEBUG] 최종 섹션 구성 (mode=replace): {final_sections}", file=sys.stderr, flush=True)
                
                elif mode == "append":
                    # append 모드: base_template 섹션 + custom_config.sections 합치기
                    print(f"   모드: append - base_template({base_template_id}) + 사용자 섹션", file=sys.stderr, flush=True)
                    
                    base_template = self.template_loader.load_template(base_template_id)
                    base_section_names = [s["heading"] for s in base_template["sections"]]
                    
                    print(f"   base_template 섹션: {base_section_names}", file=sys.stderr, flush=True)
                    print(f"   추가할 섹션: {custom_section_names}", file=sys.stderr, flush=True)
                    
                    # position에 따라 섹션 배치
                    if position == "start":
                        # 맨 앞에 추가
                        final_section_names = custom_section_names + base_section_names
                        print(f"   위치: start - 사용자 섹션을 맨 앞에 추가", file=sys.stderr, flush=True)
                    
                    elif position == "end":
                        # 맨 뒤에 추가
                        final_section_names = base_section_names + custom_section_names
                        print(f"   위치: end - 사용자 섹션을 맨 뒤에 추가", file=sys.stderr, flush=True)
                    
                    elif position == "after":
                        # 특정 섹션 뒤에 추가
                        if anchor and anchor in base_section_names:
                            anchor_index = base_section_names.index(anchor)
                            final_section_names = (
                                base_section_names[:anchor_index + 1] +
                                custom_section_names +
                                base_section_names[anchor_index + 1:]
                            )
                            print(f"   위치: after '{anchor}' - {anchor} 섹션 뒤에 추가", file=sys.stderr, flush=True)
                        else:
                            # anchor를 찾지 못하면 맨 뒤에 추가 (fallback)
                            final_section_names = base_section_names + custom_section_names
                            print(f"   ⚠️  anchor '{anchor}'를 찾지 못함, 맨 뒤에 추가 (fallback)", file=sys.stderr, flush=True)
                    
                    elif position == "before":
                        # 특정 섹션 앞에 추가
                        if anchor and anchor in base_section_names:
                            anchor_index = base_section_names.index(anchor)
                            final_section_names = (
                                base_section_names[:anchor_index] +
                                custom_section_names +
                                base_section_names[anchor_index:]
                            )
                            print(f"   위치: before '{anchor}' - {anchor} 섹션 앞에 추가", file=sys.stderr, flush=True)
                        else:
                            # anchor를 찾지 못하면 맨 뒤에 추가 (fallback)
                            final_section_names = base_section_names + custom_section_names
                            print(f"   ⚠️  anchor '{anchor}'를 찾지 못함, 맨 뒤에 추가 (fallback)", file=sys.stderr, flush=True)
                    
                    elif position == "index":
                        # 특정 인덱스에 추가
                        if index is not None and 0 <= index <= len(base_section_names):
                            final_section_names = (
                                base_section_names[:index] +
                                custom_section_names +
                                base_section_names[index:]
                            )
                            print(f"   위치: index {index} - {index}번째 위치에 추가", file=sys.stderr, flush=True)
                        else:
                            # 인덱스가 범위를 벗어나면 맨 뒤에 추가 (fallback)
                            final_section_names = base_section_names + custom_section_names
                            print(f"   ⚠️  index {index}가 범위를 벗어남, 맨 뒤에 추가 (fallback)", file=sys.stderr, flush=True)
                    
                    else:
                        # 알 수 없는 position - 기본값 end 사용 (fallback)
                        final_section_names = base_section_names + custom_section_names
                        print(f"   ⚠️  알 수 없는 position: {position}, 맨 뒤에 추가 (fallback)", file=sys.stderr, flush=True)
                    
                    template = {
                        "id": "custom",
                        "name": f"{base_template['name']} + 사용자 정의",
                        "description": f"{base_template['description']} (사용자 섹션 추가)",
                        "sections": []
                    }
                    
                    for section_name in final_section_names:
                        base_section = next((s for s in base_template["sections"] if s["heading"] == section_name), None)
                        if base_section:
                            template["sections"].append(base_section)
                        else:
                            template["sections"].append({
                                "heading": section_name,
                                "level": 1,
                                "description": f"{section_name}에 대한 분석 내용",
                                "include_table": True
                            })
                    
                    final_sections = final_section_names
                    print(f"[DEBUG] 최종 섹션 구성 (mode=append, position={position}): {final_sections}", file=sys.stderr, flush=True)
                
                else:
                    # 알 수 없는 mode - 기본값 append + end 사용
                    print(f"   ⚠️  알 수 없는 mode: {mode}, 기본값(append+end) 사용", file=sys.stderr, flush=True)
                    base_template = self.template_loader.load_template(base_template_id)
                    base_section_names = [s["heading"] for s in base_template["sections"]]
                    final_section_names = base_section_names + custom_section_names
                    
                    template = {
                        "id": "custom",
                        "name": f"{base_template['name']} + 사용자 정의",
                        "description": f"{base_template['description']} (사용자 섹션 추가)",
                        "sections": []
                    }
                    
                    for section_name in final_section_names:
                        base_section = next((s for s in base_template["sections"] if s["heading"] == section_name), None)
                        if base_section:
                            template["sections"].append(base_section)
                        else:
                            template["sections"].append({
                                "heading": section_name,
                                "level": 1,
                                "description": f"{section_name}에 대한 분석 내용",
                                "include_table": True
                            })
                    
                    final_sections = final_section_names
                    print(f"[DEBUG] 최종 섹션 구성 (기본값): {final_sections}", file=sys.stderr, flush=True)
                
                print(f"✅ 커스텀 섹션 생성 완료: {final_sections}", file=sys.stderr, flush=True)
            
            elif custom_config and custom_config.get("base_template"):
                # 2순위: custom_config.base_template이 있으면 해당 템플릿 로드
                base_template_id = custom_config["base_template"]
                print(f"📋 base_template 로드: {base_template_id}", file=sys.stderr, flush=True)
                template = self.template_loader.load_template(base_template_id)
                print(f"✅ 템플릿 로드 완료: {template['name']}", file=sys.stderr, flush=True)
            
            elif template_id == "custom" and custom_sections:
                # 하위 호환성: 구버전 custom_sections 처리
                print(f"🎨 커스텀 템플릿 생성 중 (구버전)...", file=sys.stderr, flush=True)
                base_template = self.template_loader.load_template("default")
                
                # 섹션 ID 매핑
                section_map = {
                    "overview": {"heading": "개요", "level": 1, "description": "데이터의 전반적인 개요와 배경"},
                    "summary": {"heading": "핵심 요약", "level": 1, "description": "주요 발견사항과 핵심 지표 요약"},
                    "detail": {"heading": "상세 분석", "level": 1, "description": "데이터의 상세한 분석과 패턴"},
                    "insight": {"heading": "인사이트", "level": 1, "description": "데이터에서 도출된 통찰과 의미"},
                    "trend": {"heading": "트렌드 분석", "level": 1, "description": "시간에 따른 변화와 추세"},
                    "comparison": {"heading": "비교 분석", "level": 1, "description": "항목 간 비교와 차이점"},
                    "conclusion": {"heading": "결론", "level": 1, "description": "분석 결과의 종합과 제언"}
                }
                
                template = {
                    "id": "custom",
                    "name": "사용자 정의 보고서",
                    "description": "사용자가 선택한 섹션으로 구성된 보고서",
                    "sections": []
                }
                
                for section_id in custom_sections:
                    if section_id in section_map:
                        template["sections"].append(section_map[section_id])
                
                if not template["sections"]:
                    print(f"⚠️  유효한 섹션이 없음, 기본 템플릿 사용", file=sys.stderr, flush=True)
                    template = base_template
                else:
                    print(f"✅ 커스텀 템플릿 생성 완료: {len(template['sections'])}개 섹션", file=sys.stderr, flush=True)
            
            elif template_id == "custom":
                print(f"⚠️  custom_sections가 없음, 기본 템플릿 사용", file=sys.stderr, flush=True)
                template = self.template_loader.load_template("default")
            
            else:
                # 3순위: 일반 템플릿 로드
                template = self.template_loader.load_template(template_id)
                print(f"✅ 템플릿 로드 완료: {template['name']}", file=sys.stderr, flush=True)
        
        except FileNotFoundError:
            print(f"⚠️  템플릿을 찾을 수 없음, 기본 템플릿 사용", file=sys.stderr, flush=True)
            template = self.template_loader.load_template("default")
        
        return template

    # Provider별 기본 max_tokens 설정
    _DEFAULT_PROVIDER_MAX_TOKENS = {
        "gemini": 32768,
        "google": 32768,
        "openai": 16384,
        "gpt": 16384,
        "anthropic": 16384,
        "claude": 16384,
    }

    @classmethod
    def _get_provider_max_tokens(cls, provider_name: str) -> int:
        """
        Provider별 max_tokens 값을 반환합니다.
        환경변수 오버라이드가 있으면 우선 적용합니다.

        Args:
            provider_name: LLM Provider 이름

        Returns:
            max_tokens 값
        """
        from config import Config

        # 환경변수 오버라이드 확인
        env_override = Config.REPORT_PROVIDER_MAX_TOKENS
        if env_override:
            try:
                overrides = json.loads(env_override)
                if isinstance(overrides, dict) and provider_name.lower() in overrides:
                    return int(overrides[provider_name.lower()])
            except (json.JSONDecodeError, ValueError):
                pass

        return cls._DEFAULT_PROVIDER_MAX_TOKENS.get(provider_name.lower(), 8000)

    async def _generate_section_by_section(
        self,
        llm_provider,
        llm_provider_name: str,
        system_prompt: str,
        template: dict,
        title: str,
        data: str,
        custom_config: dict,
        report_type: str,
        max_tokens: int,
    ) -> dict:
        """
        섹션별 분할 생성: 구조 생성 → 섹션별 LLM 호출 → 병합

        1단계: 전체 보고서 구조(섹션 목록 + 메타데이터)만 생성
        2단계: 각 섹션 내용을 개별 LLM 호출로 생성
        3단계: 생성된 섹션들을 병합하여 최종 보고서 구성

        Args:
            llm_provider: LLM Provider 인스턴스
            llm_provider_name: Provider 이름
            system_prompt: 시스템 프롬프트
            template: 템플릿 dict
            title: 보고서 제목
            data: 원본 데이터
            custom_config: 커스텀 구성
            report_type: 보고서 유형
            max_tokens: Provider별 max_tokens

        Returns:
            병합된 report_data dict
        """
        sections_structure = template.get("sections", [])
        section_count = len(sections_structure)

        print(
            f"📋 섹션별 분할 생성 시작 (총 {section_count}개 섹션)",
            file=sys.stderr, flush=True,
        )

        # ------------------------------------------------------------------
        # 1단계: 전체 보고서 구조 생성 (섹션 목록 + 메타데이터)
        # ------------------------------------------------------------------
        section_guides = self._build_section_guides(sections_structure)

        structure_prompt = self.prompt_loader.load(
            "section_structure.txt",
            data=data,
            title=title,
            template_name=template.get("name", "default"),
            report_type=report_type,
            section_guides=section_guides,
        )

        print(f"🤖 [1단계] 보고서 구조 생성 중...", file=sys.stderr, flush=True)
        structure_response = await llm_provider.complete(
            system_prompt=system_prompt,
            user_prompt=structure_prompt,
            temperature=0.5,
            max_tokens=2000,
        )

        structure_data = self._parse_llm_response(
            structure_response.content, title, data
        )

        report_title = structure_data.get("title", title)
        metadata = structure_data.get("metadata", {
            "created_at": datetime.now().strftime("%Y-%m-%d"),
            "source": "분석 데이터",
            "data_count": 0,
            "summary": "",
        })
        report_summary = metadata.get("summary", "")

        # 구조에서 섹션 목록 추출 (description 포함)
        structure_sections = structure_data.get("sections", [])
        if not structure_sections:
            if sections_structure:
                # 구조 생성 실패 시 템플릿 섹션 사용
                structure_sections = [
                    {"heading": s["heading"], "level": s.get("level", 1),
                     "description": s.get("description", "")}
                    for s in sections_structure
                ]
            else:
                # document 타입 등 템플릿 섹션이 없는 경우: 기본 구조 생성
                structure_sections = [
                    {"heading": title, "level": 1,
                     "description": f"{title}에 대한 종합 내용"}
                ]

        print(
            f"✅ [1단계] 구조 생성 완료: {len(structure_sections)}개 섹션",
            file=sys.stderr, flush=True,
        )

        # ------------------------------------------------------------------
        # 2단계: 각 섹션 내용을 개별 LLM 호출로 생성
        # ------------------------------------------------------------------
        is_document = report_type == "document"
        section_json_schema = self._get_section_json_schema(is_document)

        # 섹션별 max_tokens: 전체 max_tokens를 섹션 수로 나눈 값
        # document 타입은 children 생성이 필요하므로 더 넉넉하게 할당
        min_per_section = 4000 if is_document else 2000
        per_section_max_tokens = max(min_per_section, max_tokens // max(section_count, 1))

        completed_sections = []
        previous_headings = []

        for idx, sec_info in enumerate(structure_sections):
            heading = sec_info.get("heading", f"섹션 {idx + 1}")
            description = sec_info.get("description", "")
            level = sec_info.get("level", 1)

            print(
                f"🤖 [2단계] 섹션 {idx + 1}/{len(structure_sections)}: '{heading}' 생성 중...",
                file=sys.stderr, flush=True,
            )

            previous_sections_text = (
                "\n".join(f"- {h}" for h in previous_headings)
                if previous_headings
                else "(첫 번째 섹션)"
            )

            section_prompt = self.prompt_loader.load(
                "section_content.txt",
                data=data,
                title=report_title,
                report_type=report_type,
                section_heading=heading,
                section_description=description,
                report_summary=report_summary,
                previous_sections=previous_sections_text,
                section_json_schema=section_json_schema,
            )

            try:
                section_response = await llm_provider.complete(
                    system_prompt=system_prompt,
                    user_prompt=section_prompt,
                    temperature=0.7,
                    max_tokens=per_section_max_tokens,
                )

                section_data = self._parse_section_response(
                    section_response.content, heading, level, is_document
                )
                completed_sections.append(section_data)

                section_tokens = self._get_output_tokens(section_response.usage)
                print(
                    f"✅ 섹션 '{heading}' 완료 (토큰: {section_tokens})",
                    file=sys.stderr, flush=True,
                )

            except Exception as e:
                print(
                    f"⚠️  섹션 '{heading}' 생성 실패: {e}, 빈 섹션으로 대체",
                    file=sys.stderr, flush=True,
                )
                completed_sections.append({
                    "heading": heading,
                    "level": level,
                    "content": f"(섹션 생성 실패: {str(e)})",
                    "elements": [{"type": "text", "value": f"(섹션 생성 실패: {str(e)})"}],
                    "tables": [],
                    "charts": [],
                    "children": [],
                })

            previous_headings.append(heading)

        # ------------------------------------------------------------------
        # 3단계: 병합
        # ------------------------------------------------------------------
        # artifacts 수집 (각 섹션에서 추출)
        all_artifacts = []
        for section in completed_sections:
            section_artifacts = section.pop("_artifacts", [])
            all_artifacts.extend(section_artifacts)

        report_data = {
            "title": report_title,
            "sections": completed_sections,
            "metadata": {
                **metadata,
                "generation_mode": "section_by_section",
                "section_count": len(completed_sections),
            },
            "artifacts": all_artifacts,
        }

        print(
            f"✅ [3단계] 병합 완료: {len(completed_sections)}개 섹션, "
            f"{len(all_artifacts)}개 artifacts",
            file=sys.stderr, flush=True,
        )

        return report_data

    @staticmethod
    def _build_section_guides(sections_structure: list) -> str:
        """섹션 구조에서 작성 가이드 텍스트를 생성합니다."""
        guides = ""
        for section_info in sections_structure:
            required_text = "(필수)" if section_info.get("required") else "(선택)"
            table_text = " - 표 포함" if section_info.get("include_table") else ""
            guides += (
                f"\n- {section_info['heading']} {required_text}{table_text}: "
                f"{section_info.get('description', '')}"
            )
        return guides

    @staticmethod
    def _get_section_json_schema(is_document: bool) -> str:
        """섹션별 생성 시 사용할 JSON 스키마를 반환합니다."""
        if is_document:
            return (
                '{\n'
                '  "heading": "섹션 제목",\n'
                '  "level": 1,\n'
                '  "content": "섹션 전체 내용 텍스트 (마크다운 테이블 금지)",\n'
                '  "elements": [\n'
                '    {"type": "text", "value": "서술형 텍스트"},\n'
                '    {"type": "table", "index": 0}\n'
                '  ],\n'
                '  "tables": [{"headers": ["항목", "값"], "rows": [["예시", "100"]]}],\n'
                '  "charts": [],\n'
                '  "children": [\n'
                '    {\n'
                '      "heading": "하위 섹션 제목",\n'
                '      "level": 2,\n'
                '      "content": "하위 섹션 내용 (마크다운 테이블 금지)",\n'
                '      "elements": [\n'
                '        {"type": "text", "value": "하위 섹션 텍스트"},\n'
                '        {"type": "table", "index": 0}\n'
                '      ],\n'
                '      "tables": [{"headers": ["항목", "값"], "rows": [["예시", "100"]]}],\n'
                '      "charts": [],\n'
                '      "children": []\n'
                '    }\n'
                '  ]\n'
                '}'
            )
        else:
            return (
                '{\n'
                '  "heading": "섹션 제목",\n'
                '  "level": 1,\n'
                '  "content": "섹션 전체 내용 텍스트",\n'
                '  "elements": [\n'
                '    {"type": "text", "value": "분석 텍스트"},\n'
                '    {"type": "table", "index": 0},\n'
                '    {"type": "chart", "index": 0}\n'
                '  ],\n'
                '  "tables": [{"headers": [...], "rows": [[...]]}],\n'
                '  "charts": [{"type": "bar", "title": "차트 제목", '
                '"data": {"labels": [...], "values": [...]}}],\n'
                '  "children": [],\n'
                '  "_artifacts": [\n'
                '    {"type": "image", "section": "섹션 제목", '
                '"prompt": "이미지 설명 (영어, 50단어 이내)"}\n'
                '  ]\n'
                '}'
            )

    def _parse_section_response(
        self, content: str, heading: str, level: int, is_document: bool
    ) -> dict:
        """
        개별 섹션 LLM 응답을 파싱합니다.

        Args:
            content: LLM 응답 문자열
            heading: 섹션 제목
            level: 섹션 레벨
            is_document: 문서형 여부

        Returns:
            파싱된 섹션 dict
        """
        import re

        clean = content.strip()

        # 마크다운 코드블록 제거
        if "```" in clean:
            match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', clean, re.DOTALL)
            if match:
                clean = match.group(1).strip()
            else:
                clean = re.sub(r'```(?:json)?\s*|\s*```', '', clean).strip()

        try:
            parsed = json.loads(clean)
            if isinstance(parsed, dict):
                # heading/level 보정
                parsed.setdefault("heading", heading)
                parsed.setdefault("level", level)
                parsed.setdefault("content", "")
                parsed.setdefault("elements", [])
                parsed.setdefault("tables", [])
                parsed.setdefault("charts", [])
                parsed.setdefault("children", [])
                return parsed
        except json.JSONDecodeError:
            pass

        # JSON 블록 추출 시도
        try:
            json_match = re.search(r'\{.*\}', clean, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group(0))
                if isinstance(parsed, dict):
                    parsed.setdefault("heading", heading)
                    parsed.setdefault("level", level)
                    parsed.setdefault("content", "")
                    parsed.setdefault("elements", [])
                    parsed.setdefault("tables", [])
                    parsed.setdefault("charts", [])
                    parsed.setdefault("children", [])
                    return parsed
        except (json.JSONDecodeError, AttributeError):
            pass

        # 파싱 실패 시 텍스트 폴백
        print(
            f"⚠️  섹션 '{heading}' JSON 파싱 실패, 텍스트 폴백",
            file=sys.stderr, flush=True,
        )
        return {
            "heading": heading,
            "level": level,
            "content": clean,
            "elements": [{"type": "text", "value": clean}],
            "tables": [],
            "charts": [],
            "children": [],
        }

    # 스타일별 분량 기준 정의
    STYLE_VOLUME_SPECS = {
        "summary": {
            "sentences_per_section": "2~3문장",
            "paragraphs_per_section": "1문단",
            "total_chars": "500자 이내",
            "chart_table_guide": "핵심 데이터만 최소한으로 포함",
            "style_instruction": "\n\n스타일 지시 (summary): 각 섹션을 간결하게 요약하세요.\n"
                                 "- 섹션당 2~3문장, 1문단\n"
                                 "- 전체 보고서 500자 이내\n"
                                 "- 차트/표는 핵심 데이터만 최소한으로 포함",
        },
        "standard": {
            "sentences_per_section": "3~4문장",
            "paragraphs_per_section": "1~2문단",
            "total_chars": "1000~1500자",
            "chart_table_guide": "핵심 데이터만 포함",
            "style_instruction": "\n\n스타일 지시 (standard): 각 섹션을 적절한 분량으로 작성하세요.\n"
                                 "- 섹션당 3~4문장, 1~2문단\n"
                                 "- 전체 보고서 1000~1500자\n"
                                 "- 차트/표는 핵심 데이터만 포함",
        },
        "detailed": {
            "sentences_per_section": "5문장 이상",
            "paragraphs_per_section": "3문단 이상",
            "total_chars": "2000자 이상",
            "chart_table_guide": "차트/표 상세 포함",
            "style_instruction": "\n\n스타일 지시 (detailed): 각 섹션을 상세하게 작성하세요.\n"
                                 "- 섹션당 5문장 이상, 3문단 이상\n"
                                 "- 전체 보고서 2000자 이상\n"
                                 "- 차트/표 상세 포함",
        },
    }

    def _get_style_volume_instructions(self, style: str) -> dict:
        """
        스타일에 해당하는 분량 기준을 반환합니다.
        정의되지 않은 스타일은 standard 기준을 사용합니다.
        """
        return self.STYLE_VOLUME_SPECS.get(style, self.STYLE_VOLUME_SPECS["standard"])

    def _build_section_length_instructions(self, section_lengths: list, sections_structure: list) -> str:
        """
        section_lengths 오버라이드를 LLM 프롬프트 지시사항으로 변환합니다.

        Args:
            section_lengths: 섹션별 분량 오버라이드 목록
                [{"target": "결론", "min_chars": 500, "paragraphs": 3},
                 {"target": "요약", "max_chars": 200, "paragraphs": 1}]
            sections_structure: 현재 템플릿의 섹션 구조

        Returns:
            LLM 프롬프트 지시사항 문자열
        """
        if not section_lengths:
            return ""

        valid_headings = {s["heading"] for s in sections_structure}
        instructions = ["\n\n[섹션별 분량 오버라이드 - 해당 섹션은 위 스타일 기준 대신 아래 기준 적용]"]

        for entry in section_lengths:
            if not isinstance(entry, dict):
                continue
            target = entry.get("target", "")
            if target not in valid_headings:
                continue

            parts = [f"- '{target}' 섹션:"]
            if "min_chars" in entry:
                parts.append(f"최소 {entry['min_chars']}자")
            if "max_chars" in entry:
                parts.append(f"최대 {entry['max_chars']}자")
            if "paragraphs" in entry:
                parts.append(f"{entry['paragraphs']}문단")
            if len(parts) > 1:
                instructions.append(" ".join(parts))

        if len(instructions) <= 1:
            return ""
        return "\n".join(instructions)


    def _build_add_types_instructions(self, add_types: list, sections_structure: list) -> str:
        """
        add_types를 LLM 프롬프트 지시사항으로 변환
        
        Args:
            add_types: 추가할 콘텐츠 타입 목록
                [{"type": "image", "section": "결론"}, {"type": "chart", "section": "데이터 통계"}]
            sections_structure: 섹션 구조 정보
        
        Returns:
            LLM 프롬프트 지시사항 문자열
        """
        if not add_types:
            return ""
        
        instructions = ["[콘텐츠 추가 요청 - 반드시 준수]"]
        
        # 섹션명 목록 추출
        section_names = [s["heading"] for s in sections_structure]
        
        for item in add_types:
            content_type = item.get("type")
            section = item.get("section")
            
            if not content_type:
                continue
            
            # 섹션이 지정되지 않았거나 존재하지 않는 섹션이면 첫 번째 섹션 사용
            if not section or section not in section_names:
                if section_names:
                    section = section_names[0]
                    print(f"[DEBUG] add_types: 섹션 미지정 또는 존재하지 않음, 첫 번째 섹션 사용: {section}", file=sys.stderr, flush=True)
                else:
                    print(f"[DEBUG] add_types: 섹션 정보 없음, 건너뜀", file=sys.stderr, flush=True)
                    continue
            
            if content_type == "image":
                # 이미지 추가 지시
                instructions.append(f"""
'{section}' 섹션에 이미지를 반드시 추가하세요.
- artifacts 배열에 다음 형식으로 추가:
  {{
    "type": "image",
    "section": "{section}",
    "prompt": "{section} 섹션 내용을 시각적으로 표현하는 이미지 (영어로 상세하게 작성, 50단어 이내)"
  }}
- prompt는 DALL-E가 이해할 수 있도록 영어로 작성하세요.
- 이미지는 섹션 내용과 관련성이 높아야 합니다.""")
            
            elif content_type == "chart":
                # 차트 추가 지시
                instructions.append(f"""
'{section}' 섹션에 차트를 반드시 추가하세요.
- 해당 섹션의 charts 배열에 차트 메타데이터를 추가하세요.
- 차트 형식: {{"type": "bar|line|pie", "title": "차트 제목", "data": {{"labels": [...], "values": [...]}}}}
- 데이터가 있는 경우 실제 데이터를 사용하세요.""")
            
            elif content_type == "table":
                # 표 추가 지시
                instructions.append(f"""
'{section}' 섹션에 표를 반드시 추가하세요.
- 해당 섹션의 tables 배열에 표 데이터를 추가하세요.
- 표 형식: {{"headers": [...], "rows": [[...], [...]]}}
- 데이터가 있는 경우 실제 데이터를 사용하세요.""")
        
        result = "\n".join(instructions)
        print(f"[DEBUG] add_types 지시사항 생성 완료:\n{result}", file=sys.stderr, flush=True)
        
        return result

    def _ensure_add_types_artifacts(self, report_data: dict, add_types: list):
        """
        add_types의 요청이 LLM 응답의 artifacts에 반영됐는지 검증하고,
        누락된 경우 직접 artifact 객체를 생성하여 보장합니다.
        
        LLM이 프롬프트 지시를 무시할 수 있으므로,
        add_types 요청은 이 후처리에서 최종 보장됩니다.
        
        Args:
            report_data: 파싱된 보고서 JSON 데이터
            add_types: 추가 요청 목록 [{"type": "image", "section": "결론"}, ...]
        """
        if not add_types:
            return
        
        # 기존 artifacts 목록 가져오기
        if "artifacts" not in report_data:
            report_data["artifacts"] = []
        existing_artifacts = report_data["artifacts"]
        
        # 기존 artifacts에서 (type, section) 쌍 추출
        existing_pairs = set()
        for a in existing_artifacts:
            a_type = a.get("type", "")
            a_section = a.get("section", "")
            existing_pairs.add((a_type, a_section))
        
        # 섹션명 목록 (보고서에 실제 존재하는 섹션, children 포함)
        section_names = []
        flat_sections = self.flatten_sections(report_data.get("sections", []))
        for s in flat_sections:
            name = s.get("heading") or s.get("title") or s.get("name", "")
            if name:
                section_names.append(name)
        
        added_count = 0
        for item in add_types:
            if not isinstance(item, dict):
                continue
            
            content_type = item.get("type")
            section = item.get("section")
            
            if not content_type:
                continue
            
            # 섹션 매칭: 부분 일치 허용
            matched_section = None
            if section:
                for s_name in section_names:
                    if section in s_name or s_name in section:
                        matched_section = s_name
                        break
            
            # 섹션 미지정이면 첫 번째 섹션 사용
            if not matched_section and section_names:
                matched_section = section_names[0]
            
            if not matched_section:
                print(f"⚠️  add_types 보장 실패: 매칭 가능한 섹션 없음 (type={content_type}, section={section})", file=sys.stderr, flush=True)
                continue
            
            # 이미 존재하는지 확인 (부분 일치)
            already_exists = any(
                a.get("type") == content_type and (
                    a.get("section") == matched_section or
                    (a.get("section") and matched_section and (
                        a.get("section") in matched_section or matched_section in a.get("section")
                    ))
                )
                for a in existing_artifacts
            )
            
            if already_exists:
                print(f"✅ add_types 검증 통과: {content_type} → '{matched_section}' (LLM이 생성함)", file=sys.stderr, flush=True)
                continue
            
            # 누락된 artifact 직접 생성
            if content_type == "image":
                artifact = {
                    "id": f"add_{matched_section}_{content_type}",
                    "type": "image",
                    "section": matched_section,
                    "prompt": f"A professional illustration representing the '{matched_section}' section of a report, clean and modern style",
                    "position": "after_content"
                }
                existing_artifacts.append(artifact)
                added_count += 1
                print(f"🔧 add_types 보장: {content_type} artifact 직접 생성 → '{matched_section}'", file=sys.stderr, flush=True)
            
            elif content_type == "chart":
                # 차트는 LLM이 데이터 기반으로 생성해야 하므로 artifact가 아닌 섹션에 직접 추가
                for s in report_data.get("sections", []):
                    s_name = s.get("heading") or s.get("title") or s.get("name", "")
                    if matched_section in s_name or s_name in matched_section:
                        if "charts" not in s:
                            s["charts"] = []
                        if not s["charts"]:
                            s["charts"].append({
                                "type": "bar",
                                "title": f"{matched_section} 차트",
                                "data": {"labels": [], "values": []},
                                "description": "데이터 시각화"
                            })
                            if "elements" not in s:
                                s["elements"] = []
                            s["elements"].append({
                                "type": "chart",
                                "index": len(s["charts"]) - 1
                            })
                            added_count += 1
                            print(f"🔧 add_types 보장: chart 직접 생성 → '{matched_section}'", file=sys.stderr, flush=True)
                        break
            
            elif content_type == "table":
                for s in report_data.get("sections", []):
                    s_name = s.get("heading") or s.get("title") or s.get("name", "")
                    if matched_section in s_name or s_name in matched_section:
                        if "tables" not in s:
                            s["tables"] = []
                        if not s["tables"]:
                            s["tables"].append({
                                "title": f"{matched_section} 표",
                                "headers": ["항목", "값"],
                                "rows": [],
                                "description": "데이터 요약"
                            })
                            if "elements" not in s:
                                s["elements"] = []
                            s["elements"].append({
                                "type": "table",
                                "index": len(s["tables"]) - 1
                            })
                            added_count += 1
                            print(f"🔧 add_types 보장: table 직접 생성 → '{matched_section}'", file=sys.stderr, flush=True)
                        break
        
        if added_count > 0:
            print(f"🔧 add_types 보장 완료: {added_count}개 항목 직접 생성", file=sys.stderr, flush=True)
        else:
            print(f"✅ add_types 검증 완료: 모든 요청이 LLM 응답에 반영됨", file=sys.stderr, flush=True)

    @staticmethod
    def flatten_sections(sections: list[dict]) -> list[dict]:
        """
        계층 구조 섹션을 flat 리스트로 변환합니다.

        children이 있는 섹션은 부모 → 자식 순서로 펼칩니다.
        exporter에서 순차 렌더링 시 사용합니다.

        Args:
            sections: 계층 구조 섹션 리스트

        Returns:
            flat 섹션 리스트 (children 제거됨)
        """
        result = []
        for section in sections:
            if not isinstance(section, dict):
                continue
            # 부모 섹션 추가 (children 제외한 복사본)
            flat_section = {k: v for k, v in section.items() if k != "children"}
            result.append(flat_section)
            # 자식 섹션 재귀 처리
            children = section.get("children", [])
            if children and isinstance(children, list):
                result.extend(Reporter.flatten_sections(children))
        return result

    @staticmethod
    def _strip_visual_elements_for_document(report_data: dict) -> None:
        """
        문서형(document) 보고서에서 차트 요소를 강제 제거합니다.

        프롬프트에서 지시했더라도 LLM이 무시할 수 있으므로,
        후처리에서 charts 배열과 elements 내 chart 타입을 제거합니다.
        tables는 문서형에서도 허용되므로 유지합니다.
        이미지(artifacts)도 문서형에서 허용되므로 유지합니다.
        children 섹션도 재귀적으로 처리합니다.
        """
        removed_charts = 0

        def _strip_section(section: dict):
            nonlocal removed_charts
            if not isinstance(section, dict):
                return

            # charts 배열 제거
            charts = section.pop("charts", None)
            if charts:
                removed_charts += len(charts)

            # elements에서 chart 타입 제거 (table은 유지)
            if "elements" in section:
                section["elements"] = [
                    e for e in section["elements"]
                    if e.get("type") != "chart"
                ]

            # children 재귀 처리
            for child in section.get("children", []):
                _strip_section(child)

        for section in report_data.get("sections", []):
            _strip_section(section)

        if removed_charts:
            print(
                f"📄 문서형 후처리: charts {removed_charts}개 제거",
                file=sys.stderr, flush=True,
            )

    @staticmethod
    def _extract_markdown_tables_from_sections(report_data: dict) -> None:
        """
        content/elements의 text에 포함된 마크다운 테이블을 감지하여
        tables 배열로 변환하고, elements에 table 참조를 추가합니다.
        
        LLM이 프롬프트 지시를 무시하고 content에 마크다운 테이블을 넣는 경우의
        방어적 후처리입니다. children 섹션도 재귀적으로 처리합니다.
        """
        import re
        
        # 마크다운 테이블 패턴: | col1 | col2 | 형태의 연속된 행
        # 헤더행 + 구분행(|---|---| 등) + 데이터행으로 구성
        TABLE_PATTERN = re.compile(
            r'(\|[^\n]+\|\s*\n'       # 헤더행
            r'\|[\s:]*-+[\s:]*'       # 구분행 시작
            r'(?:\|[\s:]*-+[\s:]*)*'  # 구분행 나머지 컬럼
            r'\|\s*\n'                # 구분행 끝
            r'(?:\|[^\n]+\|\s*\n?)+)' # 데이터행 (1개 이상)
        )
        
        extracted_count = 0
        
        def _parse_md_table(md_table_str: str) -> dict:
            """마크다운 테이블 문자열을 {"headers": [...], "rows": [[...]]} 형태로 파싱"""
            lines = [line.strip() for line in md_table_str.strip().split('\n') if line.strip()]
            if len(lines) < 3:
                return None
            
            def _parse_row(row_str: str) -> list:
                """| col1 | col2 | → ["col1", "col2"]"""
                cells = row_str.strip().strip('|').split('|')
                return [cell.strip() for cell in cells]
            
            headers = _parse_row(lines[0])
            # lines[1]은 구분행 (|---|---|) → 스킵
            rows = [_parse_row(line) for line in lines[2:]]
            
            if not headers:
                return None
            
            return {"headers": headers, "rows": rows}
        
        def _process_section(section: dict):
            nonlocal extracted_count
            if not isinstance(section, dict):
                return
            
            tables = section.setdefault("tables", [])
            elements = section.setdefault("elements", [])
            
            # elements의 text value에서 마크다운 테이블 추출
            new_elements = []
            for elem in elements:
                if elem.get("type") != "text":
                    new_elements.append(elem)
                    continue
                
                value = elem.get("value", "")
                if not value or '|' not in value:
                    new_elements.append(elem)
                    continue
                
                # 마크다운 테이블 패턴 검색
                matches = list(TABLE_PATTERN.finditer(value))
                if not matches:
                    new_elements.append(elem)
                    continue
                
                # 테이블 전후 텍스트를 분리하여 elements 재구성
                last_end = 0
                for match in matches:
                    # 테이블 앞 텍스트
                    before_text = value[last_end:match.start()].strip()
                    if before_text:
                        new_elements.append({"type": "text", "value": before_text})
                    
                    # 마크다운 테이블 → tables 배열로 변환
                    parsed = _parse_md_table(match.group())
                    if parsed:
                        table_index = len(tables)
                        tables.append(parsed)
                        new_elements.append({"type": "table", "index": table_index})
                        extracted_count += 1
                    
                    last_end = match.end()
                
                # 테이블 뒤 텍스트
                after_text = value[last_end:].strip()
                if after_text:
                    new_elements.append({"type": "text", "value": after_text})
            
            section["elements"] = new_elements
            
            # content에서도 마크다운 테이블 제거 (elements에서 이미 추출했으므로)
            content = section.get("content", "")
            if content and '|' in content:
                cleaned = TABLE_PATTERN.sub('', content).strip()
                # 연속된 빈 줄 정리
                cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
                section["content"] = cleaned
            
            # children 재귀 처리
            for child in section.get("children", []):
                _process_section(child)
        
        for section in report_data.get("sections", []):
            _process_section(section)
        
        if extracted_count:
            print(
                f"📄 마크다운 테이블 후처리: {extracted_count}개 테이블을 tables 배열로 변환",
                file=sys.stderr, flush=True,
            )

    @staticmethod
    def _migrate_section_images_to_artifacts(report_data: dict) -> None:
        """
        하위 호환성: 기존 sections[].images 항목을 artifacts[] 로 변환합니다.

        LLM이 여전히 sections[].images를 생성하거나, 기존 보고서에 해당 데이터가
        남아 있는 경우를 처리합니다. 변환 후 원본 images 배열은 비웁니다.
        children 섹션도 재귀적으로 처리합니다.
        """
        artifacts = report_data.setdefault("artifacts", [])
        migrated = 0

        def _migrate_section(section: dict):
            nonlocal migrated
            images = section.get("images")
            if images and isinstance(images, list):
                section_title = (
                    section.get("title")
                    or section.get("heading")
                    or section.get("name", "")
                )

                for img in images:
                    artifact = {
                        "type": "image",
                        "source": img.get("source", "auto"),
                        "section": section_title,
                        "position": img.get("position", "after_content"),
                        "prompt": img.get("prompt", ""),
                        "caption": img.get("caption", ""),
                    }
                    # 이미 URL이 있으면 보존
                    if img.get("url"):
                        artifact["url"] = img["url"]

                    artifacts.append(artifact)
                    migrated += 1

                # 원본 images 배열 비우기
                section["images"] = []

            # children 재귀 처리
            for child in section.get("children", []):
                if isinstance(child, dict):
                    _migrate_section(child)

        for section in report_data.get("sections", []):
            _migrate_section(section)

        if migrated:
            print(
                f"🔄 sections[].images → artifacts[] 마이그레이션 완료: {migrated}개",
                file=sys.stderr, flush=True,
            )

    def _build_prompts(self, template: dict, title: str, data: str, custom_config: dict, report_type: str) -> tuple:
        """
        LLM 프롬프트 생성
        
        Returns:
            (system_prompt, user_prompt, prohibition_rules, remove_types)
        """
        # 템플릿 기반 섹션 구조 생성
        sections_structure = []
        for section in template["sections"]:
            section_info = {
                "heading": section["heading"],
                "level": section["level"],
                "description": section["description"],
                "required": section.get("required", False)
            }
            if section.get("include_table"):
                section_info["include_table"] = True
            sections_structure.append(section_info)
        
        # custom_config 처리 및 프롬프트 지시사항 생성
        style_instructions = ""
        special_instructions_text = ""
        position_instructions = ""
        prohibition_rules = []
        remove_types = []
        add_types = []
        
        if custom_config:
            style = custom_config.get("style", "standard")
            # style 유효성 검증: STYLE_VOLUME_SPECS에 없는 값이면 standard로 폴백
            if style not in self.STYLE_VOLUME_SPECS and style not in ("chart_heavy", "table_only"):
                print(f"[Reporter] 유효하지 않은 style '{style}', 'standard'로 폴백", file=sys.stderr, flush=True)
                style = "standard"
            special_instructions = custom_config.get("special_instructions", "")
            mode = custom_config.get("mode", "append")
            position = custom_config.get("position", "end")
            
            # special_instructions 정규화: str → dict 변환 (MCP 경유 시 JSON 문자열로 전달됨)
            if isinstance(special_instructions, str) and special_instructions:
                if special_instructions.strip().startswith('{'):
                    try:
                        deserialized = json.loads(special_instructions)
                        if isinstance(deserialized, dict):
                            special_instructions = deserialized
                    except json.JSONDecodeError:
                        pass  # 파싱 실패 시 문자열 그대로 유지
            
            # special_instructions가 dict인 경우 remove_types와 add_types 추출
            if isinstance(special_instructions, dict):
                remove_types = special_instructions.get("remove_types", [])
                if not isinstance(remove_types, list):
                    remove_types = []
                print(f"[DEBUG] special_instructions에서 remove_types 추출 (dict): {remove_types}", file=sys.stderr, flush=True)
                
                # remove_types 처리 (target 기준 포함)
                for remove_item in remove_types:
                    if isinstance(remove_item, dict):
                        # 새로운 형식: {"type": "chart", "target": "section|title", "mode": "exclude", "sections": ["결론"], "titles": [...]}
                        remove_type = remove_item.get("type")
                        target = remove_item.get("target", "section")
                        mode = remove_item.get("mode", "all")
                        sections = remove_item.get("sections", [])
                        titles = remove_item.get("titles", [])
                        
                        # prohibition_rules에 target, 섹션 조건 및 title 조건 포함하여 추가
                        if remove_type == "chart":
                            prohibition_rules.append({
                                "type": "charts",
                                "target": target,
                                "mode": mode,
                                "sections": sections,
                                "titles": titles
                            })
                        elif remove_type == "image":
                            prohibition_rules.append({
                                "type": "images",
                                "target": target,
                                "mode": mode,
                                "sections": sections,
                                "titles": titles
                            })
                        elif remove_type == "table":
                            prohibition_rules.append({
                                "type": "tables",
                                "target": target,
                                "mode": mode,
                                "sections": sections,
                                "titles": titles
                            })
                    else:
                        # 기존 형식: "chart", "image", "table" (하위 호환성)
                        if remove_item == "chart":
                            prohibition_rules.append("charts")
                        elif remove_item == "image":
                            prohibition_rules.append("images")
                        elif remove_item == "table":
                            prohibition_rules.append("tables")
                
                # add_types 추출 및 처리
                add_types = special_instructions.get("add_types", [])
                if add_types and isinstance(add_types, list):
                    print(f"[DEBUG] special_instructions에서 add_types 추출: {add_types}", file=sys.stderr, flush=True)
                    
                    # add_types를 LLM 프롬프트 지시사항으로 변환
                    add_instructions = self._build_add_types_instructions(add_types, sections_structure)
                    if add_instructions:
                        special_instructions_text += "\n\n" + add_instructions
                
                special_instructions = json.dumps(special_instructions, ensure_ascii=False)
            
            # special_instructions가 문자열인 경우 - 하위 호환성만 유지 (하드코딩 키워드 제거됨)
            elif isinstance(special_instructions, str) and special_instructions:
                print(f"[DEBUG] special_instructions 문자열 (하위 호환성): {special_instructions[:100]}", file=sys.stderr, flush=True)
                # LLM이 이미 파싱했으므로 하드코딩 키워드 매칭 제거
                # 문자열 그대로 전달
                pass
            
            # position 지시사항 생성 (필요시)
            position_instructions = ""
            if custom_config:
                position = custom_config.get("position", "end")
                anchor = custom_config.get("anchor")
                index = custom_config.get("index")
                
                # position별 지시사항 (디버깅용, LLM에게는 이미 섹션 순서가 정해져 있음)
                if position == "start":
                    position_instructions = "\n\n섹션 배치: 사용자 요청 섹션이 맨 앞에 배치되었습니다."
                elif position == "after" and anchor:
                    position_instructions = f"\n\n섹션 배치: 사용자 요청 섹션이 '{anchor}' 섹션 뒤에 배치되었습니다."
                elif position == "before" and anchor:
                    position_instructions = f"\n\n섹션 배치: 사용자 요청 섹션이 '{anchor}' 섹션 앞에 배치되었습니다."
                elif position == "index" and index is not None:
                    position_instructions = f"\n\n섹션 배치: 사용자 요청 섹션이 {index + 1}번째 위치에 배치되었습니다."
            
            # style에 따른 지시사항 (분량 기준 포함)
            style_volume = self._get_style_volume_instructions(style)
            style_instructions = style_volume["style_instruction"]
            
            if style == "chart_heavy":
                style_instructions += "\n차트를 최대한 많이 포함하세요. 데이터가 있는 모든 섹션에 차트를 추가하세요."
            elif style == "table_only":
                style_instructions += "\n차트 없이 표만 사용하세요. charts 배열을 생성하지 마세요."
                prohibition_rules.append("charts")
            
            # max_chars 오버라이드
            max_chars = custom_config.get("max_chars")
            if isinstance(max_chars, (int, float)) and max_chars > 0:
                style_instructions += f"\n- 전체 보고서 분량: {int(max_chars)}자 이내로 작성하세요."
            
            # paragraphs_per_section 오버라이드
            paragraphs_per_section = custom_config.get("paragraphs_per_section")
            if isinstance(paragraphs_per_section, (int, float)) and paragraphs_per_section > 0:
                style_instructions += f"\n- 각 섹션을 {int(paragraphs_per_section)}문단으로 작성하세요."
            
            # section_lengths 오버라이드 처리
            section_lengths = custom_config.get("section_lengths", [])
            if section_lengths and isinstance(section_lengths, list):
                section_length_instructions = self._build_section_length_instructions(section_lengths, sections_structure)
                if section_length_instructions:
                    style_instructions += section_length_instructions
        
        custom_config_instructions = style_instructions + special_instructions_text + position_instructions
        
        # 템플릿 섹션 이름 목록에서 결론 섹션 탐지
        section_headings = [s["heading"] for s in template.get("sections", [])]
        conclusion_section = next(
            (h for h in section_headings if "결론" in h),
            None
        )
        
        # add_types에 image 요청이 있을 때만 이미지 생성 지시사항 포함
        has_image_request = any(
            isinstance(item, dict) and item.get("type") == "image"
            for item in add_types
        )
        
        if has_image_request:
            # 사용자가 이미지를 명시적으로 요청한 경우에만 섹션 지정 지시
            if conclusion_section:
                image_instruction = f"- 사용자가 이미지를 요청했습니다. '{conclusion_section}' 섹션에 artifacts 이미지를 추가하세요"
            else:
                last_section = section_headings[-1] if section_headings else None
                if last_section:
                    image_instruction = f"- 사용자가 이미지를 요청했습니다. 마지막 섹션('{last_section}')에 artifacts 이미지를 추가하세요. 결론 섹션을 임의로 추가하지 마세요"
                else:
                    image_instruction = "- 사용자가 이미지를 요청했습니다. 적절한 섹션에 artifacts 이미지를 추가하세요"
        else:
            # 이미지 요청이 없으면 이미지 생성 금지
            image_instruction = "- 이미지 요청이 없으므로 artifacts 배열은 빈 배열([])로 설정하세요. 이미지를 자동으로 추가하지 마세요"
        
        # report_type별 시스템 프롬프트 변수 구성
        is_document = report_type == "document"

        _REPORT_TYPE_LABELS = {
            "analytical": "분석형 (데이터 분석, 차트/표/이미지 포함)",
            "document": "문서형 (텍스트 중심, 계층 구조)",
        }
        _REPORT_TYPE_INSTRUCTIONS = {
            "analytical": "",
            "document": (
                "이 보고서는 문서형입니다. 텍스트 중심으로 서술하세요.\n"
                "charts 배열은 빈 배열([])로 설정하세요.\n"
                "표 데이터가 필요하면 tables 배열에 추가하고 elements에 {\"type\": \"table\", \"index\": N}을 배치하세요.\n"
                "content나 elements의 text 안에 마크다운 테이블(| |)을 직접 작성하지 마세요.\n"
                "각 level 1 섹션에 children 배열로 level 2 하위 섹션을 추가하세요.\n"
                "children이 없는 섹션은 children을 빈 배열([])로 설정하세요."
            ),
        }
        report_type_key = report_type if report_type in _REPORT_TYPE_LABELS else "analytical"
        report_type_label = _REPORT_TYPE_LABELS[report_type_key]
        report_type_instruction = _REPORT_TYPE_INSTRUCTIONS[report_type_key]

        if is_document:
            visualization_system_rules = (
                "시각화 규칙:\n"
                "- 문서형 보고서이므로 charts 배열을 생성하지 마세요\n"
                "- 표 데이터가 필요하면 tables 배열에 추가하고 elements에 {\"type\": \"table\", \"index\": N}을 배치하세요\n"
                "- content나 elements의 text 안에 마크다운 테이블(| |)을 직접 작성하지 마세요\n"
                "- 이미지(artifacts)는 필요 시 생성 가능합니다\n"
                f"{image_instruction}"
            )
        else:
            visualization_system_rules = (
                "시각화 필수 규칙:\n"
                "- 수치 데이터가 있는 섹션에는 반드시 차트(charts)와 표(tables)를 생성하세요\n"
                f"{image_instruction}\n"
                "- 각 섹션의 elements 배열에 text, table, chart를 적절히 배치하세요"
            )

        # 시스템 프롬프트: 외부 파일에서 로드
        system_prompt = self.prompt_loader.load(
            "base_system.txt",
            template_name=template['name'],
            template_description=template['description'],
            custom_config_instructions=custom_config_instructions,
            image_instruction=image_instruction,
            report_type_label=report_type_label,
            report_type_instruction=report_type_instruction,
            visualization_system_rules=visualization_system_rules,
        )
        
        # 섹션별 작성 가이드 텍스트 생성
        section_guides = self._build_section_guides(sections_structure)
        
        # report_type에 따라 프롬프트 분기
        is_document = report_type == "document"

        if is_document:
            # 문서형: 텍스트 중심, 차트/표 없음
            user_prompt = self.prompt_loader.load(
                "document_report.txt",
                data=data,
                title=title,
                template_name=template['name'],
                section_guides=section_guides,
            )
        else:
            # 분석형 (기본): 차트/표/이미지 포함
            user_prompt = self.prompt_loader.load(
                "analytical_report.txt",
                data=data,
                title=title,
                template_name=template['name'],
                section_guides=section_guides,
            )
        
            # 시각화 규칙: 분석형에서만 적용
            visualization_rules = self.prompt_loader.load(
                "visualization_rules.txt",
                conclusion_section=conclusion_section or "(해당 없음)",
            )
            user_prompt += "\n\n" + visualization_rules
        
        # 금지 규칙 반복 강조
        if prohibition_rules:
            prohibition_entries = self._build_prohibition_entries(prohibition_rules)
            prohibition_text = self.prompt_loader.load(
                "prohibition_rules.txt",
                prohibition_entries=prohibition_entries,
            )
            user_prompt += "\n\n" + prohibition_text
        
        return system_prompt, user_prompt, prohibition_rules, remove_types, add_types

    # 금지 규칙 타입별 텍스트 매핑 (확장 가능한 구조)
    _PROHIBITION_TEMPLATES = {
        "tables": {
            "all": [
                "- tables 배열을 절대 생성하지 마세요.",
                "- elements에 table 타입을 절대 포함하지 마세요.",
            ],
            "exclude": [
                "- '{sections}' 섹션을 제외한 모든 섹션에서 tables 배열을 생성하지 마세요.",
                "- '{sections}' 섹션을 제외한 모든 섹션의 elements에 table 타입을 포함하지 마세요.",
            ],
            "include": [
                "- '{sections}' 섹션에서만 tables 배열을 생성하지 마세요.",
                "- '{sections}' 섹션의 elements에만 table 타입을 포함하지 마세요.",
            ],
        },
        "charts": {
            "all": [
                "- charts 배열을 절대 생성하지 마세요.",
                "- elements에 chart 타입을 절대 포함하지 마세요.",
            ],
            "exclude": [
                "- '{sections}' 섹션을 제외한 모든 섹션에서 charts 배열을 생성하지 마세요.",
                "- '{sections}' 섹션을 제외한 모든 섹션의 elements에 chart 타입을 포함하지 마세요.",
            ],
            "include": [
                "- '{sections}' 섹션에서만 charts 배열을 생성하지 마세요.",
                "- '{sections}' 섹션의 elements에만 chart 타입을 포함하지 마세요.",
            ],
        },
        "images": {
            "all": [
                "- artifacts 배열에 image 타입을 절대 추가하지 마세요.",
                "- sections[].images 배열을 절대 생성하지 마세요.",
            ],
            "exclude": [
                "- artifacts 배열에서 section이 '{sections}'가 아닌 image 타입을 추가하지 마세요.",
            ],
            "include": [
                "- artifacts 배열에서 section이 '{sections}'인 image 타입을 추가하지 마세요.",
            ],
        },
    }

    # 기존 문자열 형식 → 타입 매핑 (하위 호환성)
    _PROHIBITION_LEGACY_MAP = {
        "tables": "tables",
        "charts": "charts",
        "images": "images",
    }

    def _build_prohibition_entries(self, prohibition_rules: list) -> str:
        """
        금지 규칙 목록을 텍스트 항목으로 변환
        
        Args:
            prohibition_rules: 금지 규칙 목록 (dict 또는 문자열)
        
        Returns:
            줄바꿈으로 구분된 금지 규칙 텍스트
        """
        lines = []
        
        for rule in prohibition_rules:
            if isinstance(rule, dict):
                rule_type = rule.get("type", "")
                mode = rule.get("mode", "all")
                sections = rule.get("sections", [])
                sections_str = ", ".join(sections)
                
                templates = self._PROHIBITION_TEMPLATES.get(rule_type, {}).get(mode, [])
                for tmpl in templates:
                    lines.append(tmpl.format(sections=sections_str))
            else:
                # 기존 형식: 문자열 (하위 호환성)
                mapped_type = self._PROHIBITION_LEGACY_MAP.get(rule)
                if mapped_type:
                    templates = self._PROHIBITION_TEMPLATES.get(mapped_type, {}).get("all", [])
                    lines.extend(templates)
        
        return "\n".join(lines)

    def _parse_llm_response(self, llm_response: str, title: str, data: str) -> dict:
        """
        LLM 응답 JSON 파싱
        
        Args:
            llm_response: LLM 응답 문자열
            title: 보고서 제목
            data: 원본 데이터
        
        Returns:
            파싱된 report_data 딕셔너리
        """
        report_data = None
        parse_error = None
        
        try:
            # 1단계: 마크다운 코드블록 제거
            import re
            clean = llm_response.strip()
            
            if "```" in clean:
                match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', clean, re.DOTALL)
                if match:
                    clean = match.group(1).strip()
                else:
                    clean = re.sub(r'```(?:json)?\s*|\s*```', '', clean).strip()
            
            print(f"📝 코드블록 제거 후 길이: {len(clean)}", file=sys.stderr, flush=True)
            
            # 2단계: JSON 파싱 시도
            parsed = json.loads(clean)
            
            # 3단계: 올바른 구조인지 검증
            if isinstance(parsed, dict) and "title" in parsed and "sections" in parsed:
                report_data = parsed
                print(f"✅ 정상 구조 확인: title={parsed.get('title')}, sections={len(parsed.get('sections', []))}", file=sys.stderr, flush=True)
            else:
                parse_error = "필수 키(title, sections)가 없음"
                print(f"⚠️  구조 검증 실패: {parse_error}", file=sys.stderr, flush=True)
            
            # 4단계: 중첩된 JSON 문자열 처리 (Gemini 대응)
            if report_data and isinstance(report_data.get("sections"), list):
                for section in report_data["sections"]:
                    if isinstance(section, dict) and "content" in section:
                        content = section["content"]
                        if isinstance(content, str) and content.strip().startswith("{"):
                            try:
                                nested = json.loads(content)
                                if isinstance(nested, dict) and "title" in nested and "sections" in nested:
                                    print(f"⚠️  중첩된 JSON 감지, 교체 중...", file=sys.stderr, flush=True)
                                    report_data = nested
                                    break
                            except json.JSONDecodeError:
                                pass
        
        except json.JSONDecodeError as e:
            parse_error = f"JSON 파싱 실패: {str(e)}"
            print(f"⚠️  {parse_error}", file=sys.stderr, flush=True)
            print(f"   응답 앞부분: {llm_response[:500]}", file=sys.stderr, flush=True)
            
            # 잘린 JSON 복구 시도
            print(f"🔧 잘린 JSON 복구 시도 중...", file=sys.stderr, flush=True)
            report_data = self._recover_truncated_json(clean, title, parse_error)
        
        except Exception as e:
            parse_error = f"파싱 중 예외 발생: {str(e)}"
            print(f"⚠️  {parse_error}", file=sys.stderr, flush=True)
        
        # 5단계: 파싱 실패 시 폴백
        if not report_data:
            print(f"⚠️  JSON 파싱 실패, 폴백 처리 시작", file=sys.stderr, flush=True)
            
            # content_revision 모드 감지
            is_revision_mode = "기존 보고서:" in data or "사용자 수정 요청:" in data
            
            if is_revision_mode:
                print(f"⚠️  content_revision 모드 감지, 기존 보고서 추출 시도", file=sys.stderr, flush=True)
                
                try:
                    import re
                    match = re.search(r'기존 보고서:\s*(\{.*?\})\s*사용자 수정 요청:', data, re.DOTALL)
                    if match:
                        existing_report_json = match.group(1).strip()
                        existing_report = json.loads(existing_report_json)
                        
                        if isinstance(existing_report, dict) and "title" in existing_report:
                            print(f"✅ 기존 보고서 추출 성공, 원본 반환", file=sys.stderr, flush=True)
                            report_data = existing_report
                            
                            if "metadata" not in report_data:
                                report_data["metadata"] = {}
                            report_data["metadata"]["parse_failed"] = True
                            report_data["metadata"]["parse_error"] = parse_error
                            report_data["metadata"]["fallback"] = "existing_report"
                except Exception as e:
                    print(f"⚠️  기존 보고서 추출 실패: {str(e)}", file=sys.stderr, flush=True)
            
            # 여전히 report_data가 없으면 텍스트 폴백
            if not report_data:
                print(f"⚠️  텍스트 폴백 사용", file=sys.stderr, flush=True)
                report_data = {
                    "title": title,
                    "sections": [
                        {
                            "heading": "분석 결과",
                            "level": 1,
                            "content": llm_response,
                            "elements": [
                                {"type": "text", "value": llm_response}
                            ],
                            "children": []
                        }
                    ],
                    "metadata": {
                        "created_at": datetime.now().strftime("%Y-%m-%d"),
                        "source": "분석 데이터",
                        "data_count": 0,
                        "summary": "",
                        "parse_error": parse_error
                    }
                }
        
        print(f"✅ 보고서 생성 완료 (섹션 수: {len(report_data.get('sections', []))})", file=sys.stderr, flush=True)
        
        return report_data
    
    def _enforce_prohibition_rules(self, report_data: dict, prohibition_rules: list, add_types: list = None):
        """
        금지 규칙 검증 및 위반 항목 제거
        add_types에 포함된 섹션/타입은 제거 대상에서 제외 (add_types > remove_types 우선순위)
        
        Args:
            report_data: 보고서 JSON 데이터
            prohibition_rules: 금지 규칙 목록 (문자열 또는 dict 형태)
            add_types: 추가 요청 목록 [{"type": "image", "section": "결론"}, ...]
        """
        if add_types is None:
            add_types = []
        
        # add_types에서 예외 맵 구성: {타입: {섹션1, 섹션2, ...}}
        # 섹션이 None이면 해당 타입 전체가 예외 (add_types가 전체 우선)
        add_type_exceptions = {}
        for item in add_types:
            if not isinstance(item, dict):
                continue
            item_type = item.get("type")
            item_section = item.get("section")
            if item_type:
                # type → prohibition_rules의 type 매핑 (image → images)
                rule_type_key = item_type + "s" if not item_type.endswith("s") else item_type
                if rule_type_key not in add_type_exceptions:
                    add_type_exceptions[rule_type_key] = set()
                if item_section:
                    add_type_exceptions[rule_type_key].add(item_section)
                else:
                    # 섹션 미지정 → 전체 예외 (None을 sentinel로 사용)
                    add_type_exceptions[rule_type_key].add(None)
        
        if add_type_exceptions:
            print(f"🛡️  add_types 예외 맵: {add_type_exceptions}", file=sys.stderr, flush=True)
        
        print(f"🔍 금지 규칙 검증 시작: {prohibition_rules}", file=sys.stderr, flush=True)
        violations_found = False
        
        # children 포함 모든 섹션을 flat 리스트로 변환하여 순회
        all_sections = self.flatten_sections(report_data.get("sections", []))
        
        for section in all_sections:
            if not isinstance(section, dict):
                continue
            
            section_title = section.get("heading") or section.get("title") or section.get("name", "")
            
            for rule in prohibition_rules:
                if isinstance(rule, dict):
                    # 새로운 형식: target 기준 포함
                    rule_type = rule.get("type")
                    target = rule.get("target", "section")
                    mode = rule.get("mode", "all")
                    sections = rule.get("sections", [])
                    titles = rule.get("titles", [])
                    
                    # title 기준 제거
                    if target == "title" and titles:
                        type_array_map = {
                            "tables": "tables",
                            "charts": "charts",
                            "images": "images"
                        }
                        
                        array_key = type_array_map.get(rule_type)
                        if array_key and array_key in section:
                            original_items = section[array_key]
                            filtered_items = []
                            removed_indices = []
                            
                            for idx, item in enumerate(original_items):
                                item_title = item.get("title", "")
                                # 부분 일치 또는 완전 일치
                                if any(title in item_title or item_title in title for title in titles):
                                    removed_indices.append(idx)
                                    print(f"   ⚠️  섹션 '{section_title}'에서 {rule_type} title 일치로 제거: {item_title}", file=sys.stderr, flush=True)
                                    violations_found = True
                                else:
                                    filtered_items.append(item)
                            
                            section[array_key] = filtered_items
                            
                            # elements 배열에서도 해당 인덱스 제거
                            if "elements" in section and removed_indices:
                                element_type = rule_type.rstrip('s')  # "charts" -> "chart"
                                original_count = len(section["elements"])
                                section["elements"] = [
                                    elem for elem in section["elements"]
                                    if not (elem.get("type") == element_type and elem.get("index") in removed_indices)
                                ]
                                if len(section["elements"]) < original_count:
                                    print(f"   ⚠️  섹션 '{section_title}'의 elements에서 {element_type} 타입 제거 (title 기준)", file=sys.stderr, flush=True)
                        
                        continue  # title 기준은 여기서 처리 완료
                    
                    # section 기준 제거: 섹션 조건 확인
                    should_remove = False
                    if target == "section":
                        if mode == "all":
                            should_remove = True
                        elif mode == "exclude":
                            # 특정 섹션 제외하고 제거
                            should_remove = not any(sec in section_title for sec in sections)
                        elif mode == "include":
                            # 특정 섹션만 제거
                            should_remove = any(sec in section_title for sec in sections)
                    
                    if should_remove:
                        # add_types 예외 체크: 해당 섹션/타입이 add_types에 있으면 스킵
                        if rule_type in add_type_exceptions:
                            exception_sections = add_type_exceptions[rule_type]
                            if None in exception_sections:
                                # 전체 예외 (섹션 미지정 add_types)
                                print(f"   🛡️  섹션 '{section_title}'의 {rule_type} 제거 스킵 (add_types 전체 예외)", file=sys.stderr, flush=True)
                                should_remove = False
                            elif any(sec in section_title for sec in exception_sections if sec):
                                # 특정 섹션 예외
                                print(f"   🛡️  섹션 '{section_title}'의 {rule_type} 제거 스킵 (add_types 섹션 예외)", file=sys.stderr, flush=True)
                                should_remove = False
                    
                    if should_remove:
                        # tables 금지 검증
                        if rule_type == "tables":
                            if "tables" in section and section["tables"]:
                                print(f"   ⚠️  섹션 '{section_title}'에서 tables 발견 - 제거 (mode: {mode})", file=sys.stderr, flush=True)
                                del section["tables"]
                                violations_found = True
                            
                            if "elements" in section:
                                original_count = len(section["elements"])
                                section["elements"] = [e for e in section["elements"] if e.get("type") != "table"]
                                if len(section["elements"]) < original_count:
                                    print(f"   ⚠️  섹션 '{section_title}'의 elements에서 table 타입 제거", file=sys.stderr, flush=True)
                                    violations_found = True
                        
                        # charts 금지 검증
                        elif rule_type == "charts":
                            if "charts" in section and section["charts"]:
                                print(f"   ⚠️  섹션 '{section_title}'에서 charts 발견 - 제거 (mode: {mode})", file=sys.stderr, flush=True)
                                del section["charts"]
                                violations_found = True
                            
                            if "elements" in section:
                                original_count = len(section["elements"])
                                section["elements"] = [e for e in section["elements"] if e.get("type") != "chart"]
                                if len(section["elements"]) < original_count:
                                    print(f"   ⚠️  섹션 '{section_title}'의 elements에서 chart 타입 제거", file=sys.stderr, flush=True)
                                    violations_found = True
                        
                        # images 금지 검증
                        elif rule_type == "images":
                            if "images" in section and section["images"]:
                                print(f"   ⚠️  섹션 '{section_title}'에서 images 발견 - 제거 (mode: {mode})", file=sys.stderr, flush=True)
                                del section["images"]
                                violations_found = True
                            
                            if "elements" in section:
                                original_count = len(section["elements"])
                                section["elements"] = [e for e in section["elements"] if e.get("type") != "image"]
                                if len(section["elements"]) < original_count:
                                    print(f"   ⚠️  섹션 '{section_title}'의 elements에서 image 타입 제거", file=sys.stderr, flush=True)
                                    violations_found = True
                
                else:
                    # 기존 형식: 문자열 (하위 호환성)
                    # add_types 예외 체크
                    if rule in add_type_exceptions:
                        exception_sections = add_type_exceptions[rule]
                        if None in exception_sections:
                            # 전체 예외
                            print(f"   🛡️  섹션 '{section_title}'의 {rule} 제거 스킵 (add_types 전체 예외)", file=sys.stderr, flush=True)
                            continue
                        elif any(sec in section_title for sec in exception_sections if sec):
                            # 특정 섹션 예외
                            print(f"   🛡️  섹션 '{section_title}'의 {rule} 제거 스킵 (add_types 섹션 예외)", file=sys.stderr, flush=True)
                            continue
                    
                    # tables 금지 검증
                    if rule == "tables":
                        if "tables" in section and section["tables"]:
                            print(f"   ⚠️  섹션 '{section_title}'에서 tables 발견 - 제거", file=sys.stderr, flush=True)
                            del section["tables"]
                            violations_found = True
                        
                        if "elements" in section:
                            original_count = len(section["elements"])
                            section["elements"] = [e for e in section["elements"] if e.get("type") != "table"]
                            if len(section["elements"]) < original_count:
                                print(f"   ⚠️  섹션 '{section_title}'의 elements에서 table 타입 제거", file=sys.stderr, flush=True)
                                violations_found = True
                    
                    # charts 금지 검증
                    elif rule == "charts":
                        if "charts" in section and section["charts"]:
                            print(f"   ⚠️  섹션 '{section_title}'에서 charts 발견 - 제거", file=sys.stderr, flush=True)
                            del section["charts"]
                            violations_found = True
                        
                        if "elements" in section:
                            original_count = len(section["elements"])
                            section["elements"] = [e for e in section["elements"] if e.get("type") != "chart"]
                            if len(section["elements"]) < original_count:
                                print(f"   ⚠️  섹션 '{section_title}'의 elements에서 chart 타입 제거", file=sys.stderr, flush=True)
                                violations_found = True
                    
                    # images 금지 검증
                    elif rule == "images":
                        if "images" in section and section["images"]:
                            print(f"   ⚠️  섹션 '{section_title}'에서 images 발견 - 제거", file=sys.stderr, flush=True)
                            del section["images"]
                            violations_found = True
                        
                        if "elements" in section:
                            original_count = len(section["elements"])
                            section["elements"] = [e for e in section["elements"] if e.get("type") != "image"]
                            if len(section["elements"]) < original_count:
                                print(f"   ⚠️  섹션 '{section_title}'의 elements에서 image 타입 제거", file=sys.stderr, flush=True)
                                violations_found = True
        
        if violations_found:
            print(f"✅ 금지 규칙 위반 항목 제거 완료", file=sys.stderr, flush=True)
            if "metadata" not in report_data:
                report_data["metadata"] = {}
            report_data["metadata"]["post_processed"] = True
            report_data["metadata"]["removed_elements"] = prohibition_rules
        else:
            print(f"✅ 금지 규칙 위반 없음", file=sys.stderr, flush=True)


# Tool 스키마 정의
REPORTER_TOOLS = {
    "list_templates": {
        "name": "list_templates",
        "description": """사용 가능한 보고서 템플릿 목록을 조회합니다.

각 템플릿은 특정 유형의 보고서에 최적화된 구조를 제공합니다.
템플릿을 선택하면 해당 구조에 맞춰 보고서가 생성됩니다.""",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    "generate_report": {
        "name": "generate_report",
        "description": """수집된 데이터를 AI로 분석하여 한국어 보고서를 작성합니다.

데이터 수집 Tool(get_products, get_users 등) 호출 후
반드시 이 Tool을 호출하여 보고서를 완성하세요.

템플릿을 지정하면 해당 구조에 맞춰 보고서가 생성됩니다.
템플릿을 지정하지 않으면 기본 템플릿(default)이 사용됩니다.

파일 저장은 하지 않으며 보고서 내용을 텍스트로 반환합니다.
브라우저에서 다운로드할 수 있도록 JSON 형식으로 반환합니다.""",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {
                    "type": "string",
                    "description": "분석할 데이터 JSON 문자열 (이전 Tool의 반환값을 그대로 사용)"
                },
                "title": {
                    "type": "string",
                    "description": "보고서 제목 (예: 쇼핑몰 상품현황)"
                },
                "template_id": {
                    "type": "string",
                    "enum": ["default", "executive", "technical", "trend", "custom", "document"],
                    "default": "default",
                    "description": "사용할 템플릿 ID (list_templates로 조회 가능, custom은 사용자 정의, document는 문서형 보고서)"
                },
                "custom_sections": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "custom 템플릿 사용 시 포함할 섹션 ID 목록 (예: ['overview', 'summary', 'conclusion']) - 하위 호환성"
                },
                "custom_config": {
                    "type": "object",
                    "properties": {
                        "sections": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "사용자가 요청한 섹션 목록 (자유 텍스트)"
                        },
                        "mode": {
                            "type": "string",
                            "enum": ["append", "replace"],
                            "description": "섹션 추가 모드 (append: 기존 템플릿에 추가, replace: 사용자 섹션만 사용)"
                        },
                        "position": {
                            "type": "string",
                            "enum": ["start", "end", "after", "before", "index"],
                            "description": "섹션 위치 (start: 맨 앞, end: 맨 뒤, after: 특정 섹션 뒤, before: 특정 섹션 앞, index: 특정 인덱스)"
                        },
                        "anchor": {
                            "type": "string",
                            "description": "기준 섹션명 (position이 after/before일 때 사용)"
                        },
                        "index": {
                            "type": "integer",
                            "description": "삽입 위치 인덱스 (position이 index일 때 사용, 0부터 시작)"
                        },
                        "style": {
                            "type": "string",
                            "enum": ["summary", "standard", "detailed", "chart_heavy", "table_only"],
                            "default": "standard",
                            "description": "보고서 스타일"
                        },
                        "base_template": {
                            "type": "string",
                            "description": "기반 템플릿 ID (있으면 해당 템플릿 기반으로 수정)"
                        },
                        "special_instructions": {
                            "type": "string",
                            "description": "추가 지시사항"
                        }
                    },
                    "description": "사용자 정의 보고서 구성 (자유 텍스트 기반)"
                },
                "report_type": {
                    "type": "string",
                    "enum": ["analytical", "document"],
                    "default": "analytical",
                    "description": "보고서 유형 (analytical: 데이터 분석형, document: 문서형)"
                },
                "llm_provider": {
                    "type": "string",
                    "enum": ["anthropic", "openai", "gemini"],
                    "default": "anthropic",
                    "description": "사용할 LLM Provider"
                },
                "llm_model": {
                    "type": "string",
                    "description": "사용할 모델명 (optional, 없으면 기본값 사용)"
                }
            },
            "required": ["data", "title"]
        }
    }
}
