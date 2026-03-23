"""
Completed Interpreter - COMPLETED 상태 전용 해석기
FILE_READY와 REVISION 기능 통합
"""
from langchain_core.prompts import ChatPromptTemplate
from .base import BaseInterpreter


class CompletedInterpreter(BaseInterpreter):
    """COMPLETED 상태에서 사용자 입력 해석 - actions 배열 반환"""
    
    def __init__(self, llm, intent_analyzer=None):
        """
        Args:
            llm: LangChain LLM 인스턴스
            intent_analyzer: IntentAnalyzer 인스턴스 (visualization_changes 추출용)
        """
        super().__init__(llm)
        self.intent_analyzer = intent_analyzer
    
    async def interpret(self, user_input: str, context: dict) -> dict:
        """
        보고서 완료 후 사용자 의도 분류 - 복합 요청 지원
        
        Args:
            user_input: 사용자 입력
            context: 컨텍스트 (current_visualizations 포함 가능)
        
        Returns:
            {
                "actions": [
                    {"type": "download|edit|new_report|done|filename_change", ...}
                ],
                "reason": "판단 이유"
            }
        """
        import sys
        
        # 1. IntentAnalyzer로 슬롯 추출
        visualization_changes = {}
        custom_config_slot = {}
        if self.intent_analyzer:
            try:
                print(f"[CompletedInterpreter] IntentAnalyzer 호출 시작", file=sys.stderr)
                intent_result = await self.intent_analyzer.analyze(
                    message=user_input,
                    state="COMPLETED",
                    context=context,
                    history=[]
                )
                print(f"[CompletedInterpreter] IntentAnalyzer 결과: {intent_result}", file=sys.stderr)
                
                extracted_slots = intent_result.get("slots", {})
                
                # data_source 슬롯이 있으면 → 새 보고서 요청으로 판단
                # LLM action 분류를 거치지 않고 바로 new_report action 생성
                data_source_slot = extracted_slots.get("data_source")
                if data_source_slot:
                    new_report_slots = {
                        k: v for k, v in extracted_slots.items()
                        if v is not None and k not in ("visualization_changes", "custom_config")
                    }
                    print(f"[CompletedInterpreter] data_source 감지 → new_report action 자동 생성: {new_report_slots}", file=sys.stderr)
                    return {
                        "actions": [{"type": "new_report", "slots": new_report_slots}],
                        "reason": "data_source 슬롯 감지로 새 보고서 요청 판단"
                    }
                
                visualization_changes = extracted_slots.get("visualization_changes", {})
                if visualization_changes:
                    print(f"[CompletedInterpreter] visualization_changes 추출 성공: {visualization_changes}", file=sys.stderr)
                else:
                    print(f"[CompletedInterpreter] visualization_changes 없음", file=sys.stderr)
                
                custom_config_slot = extracted_slots.get("custom_config", {})
                if custom_config_slot:
                    print(f"[CompletedInterpreter] custom_config 추출 성공: {custom_config_slot}", file=sys.stderr)
                else:
                    print(f"[CompletedInterpreter] custom_config 없음", file=sys.stderr)
                
            except Exception as e:
                print(f"[CompletedInterpreter] IntentAnalyzer 호출 실패: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc(file=sys.stderr)
        else:
            print(f"[CompletedInterpreter] IntentAnalyzer가 None입니다", file=sys.stderr)
        
        # 2. 기존 로직으로 action type 분류 (data_source가 없는 경우에만 도달)
        # 프롬프트
        prompt = ChatPromptTemplate.from_messages([
            ("system", """사용자가 보고서 완료 상태에서 요청을 하고 있습니다.
요청을 분석하여 actions 배열로 반환하세요.
JSON으로만 응답: {{"actions": [{{"type": "...", ...}}], "reason": "판단 이유"}}

action type 목록:
1. download: 파일 다운로드
   예: "다운로드", "받을게", "저장", "pdf로 줘"
   형식: {{"type": "download", "format": "pdf|docx|xlsx|md|null"}}
   - 형식 언급 없으면 format: null

2. edit: 보고서 내용 수정
   예: "결론 수정", "더 자세히", "그래프 빼줘", "차트 제거", "이미지 추가해줘"
   형식: {{"type": "edit", "instruction": "수정 지시", "slots": {{}}}}
   
   slots 규칙 (선택적):
   - 제거 요청: {{"remove_elements": ["chart", "image", "table"]}}
   - 복원 요청: {{"restore_elements": ["chart", "image", "table"]}}
   
   제거 요청 매핑:
   - "차트/그래프 빼줘/제거/없애줘" → remove_elements: ["chart"]
   - "이미지/그림 빼줘/제거/없애줘" → remove_elements: ["image"]
   - "표/테이블 빼줘/제거/없애줘" → remove_elements: ["table"]
   
   복원 요청 매핑:
   - "차트/그래프 추가해줘/넣어줘/포함해줘" → restore_elements: ["chart"]
   - "이미지/그림 추가해줘/넣어줘/포함해줘" → restore_elements: ["image"]
   - "표/테이블 추가해줘/넣어줘/포함해줘" → restore_elements: ["table"]

3. new_report: 새 보고서
   예: "새 보고서", "다른 데이터로"
   형식: {{"type": "new_report", "slots": {{}}}}

4. done: 종료
   예: "완료", "됐어", "종료"
   형식: {{"type": "done"}}

5. filename_change: 파일명 변경
   예: "파일명 xxx로", "이름 바꿔줘", "xxx로 저장"
   형식: {{"type": "filename_change", "filename": "새파일명", "slots": {{}}}}
   - filename은 확장자 제외

download 판단 기준 (중요):
- 명시적 표현: "다운로드", "받을게", "저장", "출력"
- 형식 언급 + 어떤 동사든:
  * "pdf로 만들어줘/뽑아줘/줘/변환/출력/저장"
  * "워드로", "엑셀로", "md로" + 어떤 동사
- 핵심: 파일 형식(pdf/docx/xlsx/md)이 언급되면 동사 무관하게 download action 추가

형식 추출 규칙:
- "pdf", "피디에프" → "pdf"
- "docx", "워드", "word" → "docx"
- "xlsx", "엑셀", "excel" → "xlsx"
- "md", "마크다운", "markdown" → "md"
- 추출 불가 → null

파일명 추출 규칙:
- 확장자는 제외하고 파일명만 추출
- 예: "보고서.docx로 해줘" → "보고서"
- 예: "고객분석으로 바꿔줘" → "고객분석"

복합 요청 처리:
- "결론 추가하고 pdf로" → [{{"type": "edit", "instruction": "결론 추가", "slots": {{}}}}, {{"type": "download", "format": "pdf"}}]
- "파일명 보고서로 하고 pdf로 줘" → [{{"type": "filename_change", "filename": "보고서", "slots": {{}}}}, {{"type": "download", "format": "pdf"}}]
- "pdf로 다운로드" → [{{"type": "download", "format": "pdf"}}]

actions 배열 순서:
- filename_change가 있으면 먼저
- edit이 있으면 그 다음
- download는 마지막
- 단일 요청도 배열로 반환

unknown 처리:
- 판단 불가 시 빈 배열 반환: {{"actions": [], "reason": "판단 불가"}}"""),
            ("human", """사용자 입력: {user_input}

위 입력을 분석하여 actions 배열로 반환하세요.""")
        ])
        
        chain = prompt | self.llm
        
        response = await chain.ainvoke({
            "user_input": user_input
        })
        
        result = self._extract_json(response.content)
        
        # actions 배열 검증
        actions = result.get("actions", [])
        if not isinstance(actions, list):
            actions = []
        
        # 각 action 검증 및 정규화
        validated_actions = []
        for action in actions:
            if not isinstance(action, dict):
                continue
            
            action_type = action.get("type")
            if action_type == "download":
                validated_actions.append({
                    "type": "download",
                    "format": action.get("format")
                })
            elif action_type == "edit":
                # slots 추출 및 검증
                slots = action.get("slots", {})
                if not isinstance(slots, dict):
                    slots = {}
                
                # remove_elements 검증 (하위 호환성)
                remove_elements = slots.get("remove_elements", [])
                if not isinstance(remove_elements, list):
                    remove_elements = []
                
                # restore_elements 검증 (하위 호환성)
                restore_elements = slots.get("restore_elements", [])
                if not isinstance(restore_elements, list):
                    restore_elements = []
                
                # slots 정리
                clean_slots = {}
                if remove_elements:
                    clean_slots["remove_elements"] = remove_elements
                if restore_elements:
                    clean_slots["restore_elements"] = restore_elements
                
                edit_action = {
                    "type": "edit",
                    "instruction": action.get("instruction", ""),
                    "slots": clean_slots
                }
                
                # visualization_changes 추가 (있으면)
                if visualization_changes:
                    edit_action["visualization_changes"] = visualization_changes
                    print(f"[DEBUG] edit action에 visualization_changes 추가: {visualization_changes}", file=sys.stderr)
                else:
                    print(f"[DEBUG] visualization_changes 없음, edit action에 추가 안 함", file=sys.stderr)
                
                # custom_config 추가 (length 등 분량 설정)
                if custom_config_slot:
                    edit_action["custom_config"] = custom_config_slot
                    print(f"[DEBUG] edit action에 custom_config 추가: {custom_config_slot}", file=sys.stderr)
                
                validated_actions.append(edit_action)
            elif action_type == "new_report":
                slots = action.get("slots", {})
                if not isinstance(slots, dict):
                    slots = {}
                validated_actions.append({
                    "type": "new_report",
                    "slots": slots
                })
            elif action_type == "filename_change":
                slots = action.get("slots", {})
                if not isinstance(slots, dict):
                    slots = {}
                validated_actions.append({
                    "type": "filename_change",
                    "filename": action.get("filename", ""),
                    "slots": slots
                })
            elif action_type == "done":
                validated_actions.append({"type": "done"})
        
        print(f"[DEBUG] CompletedInterpreter 최종 validated_actions: {validated_actions}", file=sys.stderr)
        
        return {
            "actions": validated_actions,
            "reason": result.get("reason", "")
        }
