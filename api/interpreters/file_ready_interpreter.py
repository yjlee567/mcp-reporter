"""
File Ready Interpreter - FILE_READY 상태 해석기
"""
from langchain_core.prompts import ChatPromptTemplate
from .base import BaseInterpreter


class FileReadyInterpreter(BaseInterpreter):
    """FILE_READY 상태에서 사용자 입력 해석 - actions 배열 반환"""
    
    async def interpret(self, user_input: str, context: dict) -> dict:
        """
        파일 준비 완료 후 사용자 의도 분류 - 복합 요청 지원
        
        Args:
            user_input: 사용자 입력
            context: {} (필요 없음)
        
        Returns:
            {
                "actions": [
                    {"type": "filename_change", "filename": "새파일명"},
                    {"type": "download", "format": "pdf"}
                ],
                "reason": "분류 이유"
            }
        """
        # 프롬프트
        prompt = ChatPromptTemplate.from_messages([
            ("system", """사용자가 보고서 파일 준비 완료 상태에서 요청을 하고 있습니다.
요청을 분석하여 actions 배열로 반환하세요.
JSON으로만 응답: {{"actions": [{{"type": "...", ...}}], "reason": "분류 이유"}}

action type 목록:
1. filename_change: 파일명 변경
   예: "파일명 xxx로", "이름 바꿔줘", "xxx로 저장"
   형식: {{"type": "filename_change", "filename": "새파일명"}}
   - filename은 확장자 제외

2. download: 파일 다운로드
   예: "다운로드", "받을게", "저장", "pdf로 줘"
   형식: {{"type": "download", "format": "pdf|docx|xlsx|md|null"}}
   - 형식 언급 없으면 format: null

3. edit: 보고서 내용 수정
   예: "결론 수정", "더 자세히", "그래프 빼줘", "차트 제거", "이미지 추가해줘"
   형식: {{"type": "edit", "instruction": "수정 지시", "special_instructions": {{"remove_types": ["chart"], "restore_types": ["image"], "action": "remove|restore"}}}}
   
   remove_types 배열 규칙 (제거 요청):
   - 제거 요청이 있으면 remove_types 배열에 해당 element 타입명 추가
   - action: "remove" 설정
   - 타입명은 실제 보고서 데이터의 element type 값과 일치시킬 것
   - 가능한 타입: "chart", "image", "table", "text", "list"
   
   restore_types 배열 규칙 (복원 요청):
   - 이전에 제거했던 요소를 다시 추가하는 요청
   - restore_types 배열에 해당 element 타입명 추가
   - action: "restore" 설정
   - 예: "이미지 추가해줘", "차트 넣어줘", "표 포함해줘"
   
   제거 요청 매핑 (action: "remove"):
   - "차트/그래프 빼줘/제거/없애줘" → remove_types: ["chart"]
   - "이미지/그림 빼줘/제거/없애줘" → remove_types: ["image"]
   - "표/테이블 빼줘/제거/없애줘" → remove_types: ["table"]
   
   복원 요청 매핑 (action: "restore"):
   - "차트/그래프 추가해줘/넣어줘/포함해줘" → restore_types: ["chart"]
   - "이미지/그림 추가해줘/넣어줘/포함해줘" → restore_types: ["image"]
   - "표/테이블 추가해줘/넣어줘/포함해줘" → restore_types: ["table"]
   
   action 결정 규칙:
   - remove_types가 있으면 action: "remove"
   - restore_types가 있으면 action: "restore"
   - 둘 다 없으면 action 생략

4. template_change: 템플릿 변경
   예: "템플릿 바꾸고 싶어", "경영진용으로"
   형식: {{"type": "template_change", "template_id": "executive"}}
   - template_id는 필수 (없으면 action 생성 금지)
   
   template_id 매핑 규칙:
   - "경영진", "임원", "요약형", "executive" → "executive"
   - "기술", "개발", "상세형", "technical" → "technical"
   - "기본", "일반", "default" → "default"
   - "트렌드", "동향", "trend" → "trend"
   
   template_id 추출 불가 시:
   - template_change action 생성 금지
   - 대신 ask_for_info action 생성: {{"type": "ask_for_info", "question": "어떤 템플릿으로 변경하시겠습니까? (경영진용/기술용/기본/트렌드)"}}

5. ask_for_info: 정보 요청 (template_id 추출 불가 시)
   형식: {{"type": "ask_for_info", "question": "질문 내용"}}

6. new_report: 새 보고서
   예: "새 보고서", "다른 데이터로"
   형식: {{"type": "new_report"}}

7. done: 종료
   예: "완료", "됐어", "종료"
   형식: {{"type": "done"}}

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
- "파일명 보고서로 하고 pdf로 줘" → [{{"type": "filename_change", "filename": "보고서"}}, {{"type": "download", "format": "pdf"}}]
- "pdf로 다운로드" → [{{"type": "download", "format": "pdf"}}]
- "결론 수정해줘" → [{{"type": "edit", "instruction": "결론 수정"}}]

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
            if action_type == "filename_change":
                validated_actions.append({
                    "type": "filename_change",
                    "filename": action.get("filename", "")
                })
            elif action_type == "download":
                validated_actions.append({
                    "type": "download",
                    "format": action.get("format")
                })
            elif action_type == "content_revision" or action_type == "edit":
                # special_instructions 추출
                special_instructions = action.get("special_instructions", {})
                if not isinstance(special_instructions, dict):
                    special_instructions = {}
                
                # remove_types 검증
                remove_types = special_instructions.get("remove_types", [])
                if not isinstance(remove_types, list):
                    remove_types = []
                
                # restore_types 검증
                restore_types = special_instructions.get("restore_types", [])
                if not isinstance(restore_types, list):
                    restore_types = []
                
                # action 결정
                action_value = special_instructions.get("action", "remove")
                if restore_types:
                    action_value = "restore"
                elif remove_types:
                    action_value = "remove"
                
                validated_actions.append({
                    "type": "edit",
                    "instruction": action.get("instruction", ""),
                    "special_instructions": {
                        "remove_types": remove_types,
                        "restore_types": restore_types,
                        "action": action_value
                    }
                })
            elif action_type == "template_change":
                # template_id 필수 검증
                template_id = action.get("template_id")
                if template_id:
                    validated_actions.append({
                        "type": "template_change",
                        "template_id": template_id
                    })
            elif action_type == "ask_for_info":
                validated_actions.append({
                    "type": "ask_for_info",
                    "question": action.get("question", "")
                })
            elif action_type in ["new_report", "done"]:
                validated_actions.append({"type": action_type})
        
        return {
            "actions": validated_actions,
            "reason": result.get("reason", "")
        }
