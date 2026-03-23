"""
이미지 생성 및 관리 모듈
보고서의 이미지 생성, artifacts 처리, 정리 담당
"""
import sys
import os
import asyncio


class ImageManager:
    """
    이미지 생성 및 관리 클래스
    
    역할:
    - 단일 이미지 생성 (retry, timeout 포함)
    - 보고서 이미지 병렬 생성
    - artifacts 처리 및 섹션 삽입
    - 실패한 이미지 요소 정리
    """
    
    async def generate_single_image(self, image_provider, image: dict, section_idx: int, img_idx: int, max_retries: int = 3):
        """
        단일 이미지 생성 (retry 및 timeout 포함)
        
        Args:
            image_provider: 이미지 생성 Provider
            image: 이미지 객체 (prompt, caption 포함)
            section_idx: 섹션 인덱스
            img_idx: 이미지 인덱스
            max_retries: 최대 시도 횟수 (기본 3회)
        
        Returns:
            None (image 객체를 직접 수정)
        """
        prompt = image.get("prompt")
        if not prompt:
            print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: prompt 없음", file=sys.stderr, flush=True)
            image["error"] = "이미지 프롬프트가 없습니다"
            return
        
        # 최대 3번 시도 (최초 1회 + retry 2회)
        for attempt in range(max_retries):
            try:
                # 30초 timeout 적용
                image_url = await asyncio.wait_for(
                    image_provider.generate_image(prompt),
                    timeout=30.0
                )
                
                if image_url:
                    image["url"] = image_url
                    if attempt > 0:
                        print(f"✅ 섹션 {section_idx}, 이미지 {img_idx}: 생성 완료 (재시도 {attempt}회)", file=sys.stderr, flush=True)
                    else:
                        print(f"✅ 섹션 {section_idx}, 이미지 {img_idx}: 생성 완료", file=sys.stderr, flush=True)
                    return
                else:
                    if attempt < max_retries - 1:
                        print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: 생성 실패, 재시도 {attempt + 1}/{max_retries - 1}", file=sys.stderr, flush=True)
                        await asyncio.sleep(1)  # 1초 대기 후 재시도
                    else:
                        image["error"] = "이미지 생성 실패 (3회 시도)"
                        print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: 생성 실패 (3회 시도 모두 실패)", file=sys.stderr, flush=True)
            
            except asyncio.TimeoutError:
                if attempt < max_retries - 1:
                    print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: timeout (30초), 재시도 {attempt + 1}/{max_retries - 1}", file=sys.stderr, flush=True)
                    await asyncio.sleep(1)  # 1초 대기 후 재시도
                else:
                    image["error"] = "이미지 생성 timeout (30초)"
                    print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: timeout (30초, 3회 시도 모두 실패)", file=sys.stderr, flush=True)
            
            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: {str(e)}, 재시도 {attempt + 1}/{max_retries - 1}", file=sys.stderr, flush=True)
                    await asyncio.sleep(1)  # 1초 대기 후 재시도
                else:
                    image["error"] = f"이미지 생성 오류: {str(e)}"
                    print(f"⚠️  섹션 {section_idx}, 이미지 {img_idx}: {str(e)} (3회 시도 모두 실패)", file=sys.stderr, flush=True)

    async def generate_image_for_tool(self, prompt: str, section: str = None, max_retries: int = 3, timeout: float = 30.0) -> dict:
        """
        MCP Tool용 단일 이미지 생성 핸들러

        기존 generate_single_image의 retry/timeout 로직을 재사용하여
        프롬프트 기반으로 이미지를 생성하고 URL을 반환합니다.

        Args:
            prompt: 이미지 생성 프롬프트 (영어)
            section: 대상 섹션명 (선택)
            max_retries: 최대 시도 횟수 (기본 3회)
            timeout: 타임아웃 초 (기본 30초)

        Returns:
            dict: {"url": "https://...", "section": "..."} 또는 {"error": "...", "url": null}
        """
        import os
        from image_providers import get_image_provider

        image_provider_name = os.getenv("IMAGE_PROVIDER", "dalle")
        image_provider = get_image_provider(image_provider_name)

        for attempt in range(max_retries):
            try:
                image_url = await asyncio.wait_for(
                    image_provider.generate_image(prompt),
                    timeout=timeout
                )

                if image_url:
                    if attempt > 0:
                        print(f"✅ generate_image Tool: 생성 완료 (재시도 {attempt}회)", file=sys.stderr, flush=True)
                    else:
                        print(f"✅ generate_image Tool: 생성 완료", file=sys.stderr, flush=True)
                    return {"url": image_url, "section": section}
                else:
                    if attempt < max_retries - 1:
                        print(f"⚠️  generate_image Tool: 생성 실패, 재시도 {attempt + 1}/{max_retries - 1}", file=sys.stderr, flush=True)
                        await asyncio.sleep(1)
                    else:
                        return {"error": f"이미지 생성 실패 ({max_retries}회 시도)", "url": None}

            except asyncio.TimeoutError:
                if attempt < max_retries - 1:
                    print(f"⚠️  generate_image Tool: timeout ({timeout}초), 재시도 {attempt + 1}/{max_retries - 1}", file=sys.stderr, flush=True)
                    await asyncio.sleep(1)
                else:
                    return {"error": f"이미지 생성 timeout ({timeout}초, {max_retries}회 시도)", "url": None}

            except Exception as e:
                if attempt < max_retries - 1:
                    print(f"⚠️  generate_image Tool: {str(e)}, 재시도 {attempt + 1}/{max_retries - 1}", file=sys.stderr, flush=True)
                    await asyncio.sleep(1)
                else:
                    return {"error": f"이미지 생성 오류: {str(e)}", "url": None}

        return {"error": "알 수 없는 오류", "url": None}

    
    
    
    async def process_artifacts(self, report_data: dict, llm_provider_name: str, remove_types: list, add_types: list = None):
        """
        artifacts 배열 처리
        
        - remove_types 필터링 적용 (add_types 예외 처리 포함)
        - image 타입만 AI 생성 (기존 generate_single_image 재사용)
        - 생성 완료 후 해당 섹션 elements에 삽입
        
        Args:
            report_data: 보고서 JSON 데이터
            llm_provider_name: LLM Provider 이름 (참고용)
            remove_types: 제거할 타입 목록
            add_types: 추가 요청 목록 [{"type": "image", "section": "결론"}, ...]
                       add_types > remove_types 우선순위 적용
        
        Note:
            retry, timeout은 generate_single_image()에서 처리
        """
        if add_types is None:
            add_types = []
        
        artifacts = report_data.get("artifacts", [])
        if not artifacts:
            print(f"📦 artifacts 없음, 건너뜀", file=sys.stderr, flush=True)
            return
        
        print(f"📦 artifacts 처리 시작 ({len(artifacts)}개)", file=sys.stderr, flush=True)
        
        # add_types에서 예외 맵 구성: {타입: {섹션1, 섹션2, ...}}
        # 섹션이 None이면 해당 타입 전체가 예외
        add_type_exceptions = {}
        for item in add_types:
            if not isinstance(item, dict):
                continue
            item_type = item.get("type")
            item_section = item.get("section")
            if item_type:
                if item_type not in add_type_exceptions:
                    add_type_exceptions[item_type] = set()
                if item_section:
                    add_type_exceptions[item_type].add(item_section)
                else:
                    add_type_exceptions[item_type].add(None)
        
        if add_type_exceptions:
            print(f"   add_types 예외 맵: {add_type_exceptions}", file=sys.stderr, flush=True)
        
        # remove_types 필터링 (add_types 예외 적용)
        # remove_types에서 문자열 타입만 추출 (dict 형식은 타입 필드 사용)
        remove_type_set = set()
        for item in remove_types:
            if isinstance(item, str):
                remove_type_set.add(item)
            elif isinstance(item, dict):
                rt = item.get("type")
                if rt:
                    remove_type_set.add(rt)
        
        filtered_artifacts = []
        for a in artifacts:
            artifact_type = a.get("type")
            artifact_section = a.get("section", "")
            
            if artifact_type not in remove_type_set:
                # remove 대상이 아님 → 유지
                filtered_artifacts.append(a)
            elif artifact_type in add_type_exceptions:
                # remove 대상이지만 add_types 예외 확인
                exception_sections = add_type_exceptions[artifact_type]
                if None in exception_sections:
                    # 전체 예외 → 유지
                    print(f"   🛡️  artifact '{a.get('id')}' ({artifact_type}) 제거 스킵 (add_types 전체 예외)", file=sys.stderr, flush=True)
                    filtered_artifacts.append(a)
                elif any(sec in artifact_section or artifact_section in sec for sec in exception_sections if sec):
                    # 섹션 매칭 예외 → 유지
                    print(f"   🛡️  artifact '{a.get('id')}' ({artifact_type}, 섹션: {artifact_section}) 제거 스킵 (add_types 섹션 예외)", file=sys.stderr, flush=True)
                    filtered_artifacts.append(a)
                else:
                    # add_types 예외에 해당하지 않음 → 제거
                    pass
            else:
                # remove 대상이고 add_types 예외 없음 → 제거
                pass
        
        if len(filtered_artifacts) < len(artifacts):
            removed_count = len(artifacts) - len(filtered_artifacts)
            print(f"   remove_types 필터링: {removed_count}개 제거", file=sys.stderr, flush=True)
        
        # image 타입만 AI 생성
        image_artifacts = [a for a in filtered_artifacts if a.get("type") == "image"]
        
        if image_artifacts:
            print(f"🎨 artifact 이미지 생성 시작 ({len(image_artifacts)}개)", file=sys.stderr, flush=True)
            
            # IMAGE_PROVIDER 가져오기
            image_provider_name = os.getenv("IMAGE_PROVIDER", "dalle")
            from image_providers import get_image_provider
            image_provider = get_image_provider(image_provider_name)
            
            # 병렬 처리 (기존 generate_single_image 재사용)
            tasks = []
            for idx, artifact in enumerate(image_artifacts):
                # generate_single_image는 image 객체를 직접 수정하므로
                # artifact 객체를 그대로 전달
                task = self.generate_single_image(image_provider, artifact, idx, 0)
                tasks.append(task)
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 예외 발생한 태스크 로깅
            for idx, result in enumerate(results):
                if isinstance(result, Exception):
                    print(f"⚠️  artifact {idx} 예외 발생: {str(result)}", file=sys.stderr, flush=True)
            
            print(f"✅ artifact 이미지 생성 완료", file=sys.stderr, flush=True)
        
        # 생성 완료 후 해당 섹션 elements에 삽입
        for artifact in filtered_artifacts:
            section_heading = artifact.get("section")
            position = artifact.get("position", "after_content")
            
            if not section_heading:
                print(f"⚠️  artifact '{artifact.get('id')}': section 필드 없음", file=sys.stderr, flush=True)
                continue
            
            # 해당 섹션 찾기 (title, heading, name 순서로 확인 - 통일된 방식)
            target_section = None
            for s in report_data.get("sections", []):
                section_title = s.get("title") or s.get("heading") or s.get("name", "")
                if section_title and section_heading:
                    # 부분 일치 또는 완전 일치 모두 허용
                    if section_heading in section_title or section_title in section_heading:
                        target_section = s
                        print(f"   섹션 매칭 성공: '{section_heading}' → '{section_title}'", file=sys.stderr, flush=True)
                        break
            
            if not target_section:
                print(f"⚠️  artifact '{artifact.get('id')}': 섹션 '{section_heading}' 찾을 수 없음", file=sys.stderr, flush=True)
                continue
            
            # element 생성
            element = {
                "type": artifact.get("type"),
                "url": artifact.get("url"),
                "caption": artifact.get("caption"),
                "artifact_id": artifact.get("id")   
            }
            
            # URL 확인 로깅
            if element.get("url"):
                print(f"   artifact '{artifact.get('id')}' URL 있음: {element['url'][:50]}...", file=sys.stderr, flush=True)
            else:
                print(f"   ⚠️  artifact '{artifact.get('id')}' URL 없음 (생성 실패)", file=sys.stderr, flush=True)
            
            # elements 배열에 삽입
            elements = target_section.get("elements", [])
            
            if position == "before_content":
                elements.insert(0, element)
                print(f"   artifact '{artifact.get('id')}' → 섹션 '{section_heading}' 앞에 삽입", file=sys.stderr, flush=True)
            else:  # after_content
                elements.append(element)
                print(f"   artifact '{artifact.get('id')}' → 섹션 '{section_heading}' 뒤에 삽입", file=sys.stderr, flush=True)
            
            target_section["elements"] = elements
        
        print(f"✅ artifacts 처리 완료", file=sys.stderr, flush=True)
    
    def cleanup_failed_elements(self, report_data: dict):
        """
        URL이 없는 이미지 요소 제거 (생성 실패 또는 스킵된 요소)
        
        Args:
            report_data: 보고서 JSON 데이터
        
        Note:
            - URL이 없는 image 요소를 sections의 elements와 images 배열에서 제거
            - chart는 exporter에서 matplotlib로 즉석 생성하므로 URL 체크 제외
            - exporter에서 "[이미지 생성 실패]" 텍스트가 표시되지 않도록 사전 정리
        """
        removed_count = 0
        
        for section in report_data.get("sections", []):
            # 섹션 제목 안전하게 가져오기 (title 우선, 통일된 방식)
            section_title = section.get("title") or section.get("heading") or section.get("name", "Unknown")
            
            # 1. images 배열에서 URL 없는 이미지 제거
            images = section.get("images", [])
            if images:
                original_image_count = len(images)
                filtered_images = []
                
                for img in images:
                    if img.get("url"):
                        filtered_images.append(img)
                    else:
                        removed_count += 1
                        print(f"   제거: images 배열의 이미지 (URL 없음) - 섹션: {section_title}", file=sys.stderr, flush=True)
                
                section["images"] = filtered_images
            
            # 2. elements 배열에서 URL 없는 image 요소 제거
            elements = section.get("elements", [])
            original_count = len(elements)
            
            # URL이 없는 image 요소만 필터링 (chart는 제외)
            filtered_elements = []
            for element in elements:
                element_type = element.get("type")
                
                # image 타입 처리
                if element_type == "image":
                    should_remove = False
                    
                    # 참조 방식: {"type": "image", "index": 0}
                    if "index" in element:
                        img_index = element.get("index")
                        images = section.get("images", [])
                        
                        # 인덱스 범위 확인
                        if img_index < len(images):
                            # images[index]에 URL이 있는지 확인
                            if not images[img_index].get("url"):
                                should_remove = True
                                print(f"   제거: elements의 image (참조 방식, images[{img_index}]에 URL 없음) - 섹션: {section_title}", file=sys.stderr, flush=True)
                        else:
                            # 인덱스 범위 초과
                            should_remove = True
                            print(f"   제거: elements의 image (참조 방식, 인덱스 {img_index} 범위 초과) - 섹션: {section_title}", file=sys.stderr, flush=True)
                    
                    # 직접 방식: {"type": "image", "url": "...", "caption": "..."}
                    elif "url" not in element:
                        should_remove = True
                        print(f"   제거: elements의 image (직접 방식, URL 없음) - 섹션: {section_title}", file=sys.stderr, flush=True)
                    
                    # 제거 여부에 따라 처리
                    if should_remove:
                        removed_count += 1
                    else:
                        filtered_elements.append(element)
                
                # chart는 exporter에서 즉석 생성하므로 URL 체크 안 함
                else:
                    filtered_elements.append(element)
            
            # 필터링된 elements로 교체
            section["elements"] = filtered_elements
        
        if removed_count > 0:
            print(f"🧹 URL 없는 이미지 정리 완료: {removed_count}개 제거", file=sys.stderr, flush=True)
        else:
            print(f"✅ 정리할 요소 없음 (모든 요소 정상)", file=sys.stderr, flush=True)
