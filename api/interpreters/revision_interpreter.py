"""
Revision Interpreter - REVISION 상태 해석기
"""
from langchain_core.prompts import ChatPromptTemplate
from .base import BaseInterpreter


class RevisionInterpreter(BaseInterpreter):
    """REVISION 상태에서 사용자 입력 해석 - actions 배열 반환"""
    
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
        보고서 수정 중 사용자 의도 분류 - 복합 요청 지원
        
        Args:
            user_input: 사용자 입력
            context: {} (필요 없음)
        
        Returns:
            {
                "actions": [
                    {"type": "revise", "instruction": "수정 지시", "visualization_changes": {...}},
                    {"type": "download", "format": "pdf"}
                ],
                "reason": "판단 이유"
            }
        """
        import sys
        
        # 1. IntentAnalyzer로 visualization_changes 추출 (있으면)
        visualization_changes = {}
        if self.intent_analyzer:
            try:
                print(f"[RevisionInterpreter] IntentAnalyzer 호출 시작", file=sys.stderr)
                intent_result = await self.intent_analyzer.analyze(
                    message=user_input,
                    state="REVISION",
                    context=context,
                    history=[]
                )
                print(f"[RevisionInterpreter] IntentAnalyzer 결과: {intent_result}", file=sys.stderr)
                
                visualization_changes = intent_result.get("slots", {}).get("visualization_changes", {})
                if visualization_changes:
                    print(f"[RevisionInterpreter] visualization_changes 추출 성공: {visualization_changes}", file=sys.stderr)
                else:
                    print(f"[RevisionInterpreter] visualization_changes 없음", file=sys.stderr)
            except Exception as e:
                print(f"[RevisionInterpreter] IntentAnalyzer 호출 실패: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc(file=sys.stderr)
        else:
            print(f"[RevisionInterpreter] IntentAnalyzer가 None입니다", file=sys.stderr)
        
        # 2. 기존 로직으로 action type 분류
        # 프롬프트
        prompt = ChatPromptTemplate.from_messages([
            ("system", """사용자가 보고서 관련 요청을 하고 있습니다.
요청을 분석하여 actions 배열로 반환하세요.
JSON으로만 응답: {{"actions": [{{"type": "...", ...}}], "reason": "판단 이유"}}

action type 목록:
1. revise: 보고서 내용 수정
   예: "결론 더 자세히", "3장으로 늘려줘", "인사이트 추가", "차트 제거", "표 추가"
   형식: {{"type": "revise", "instruction": "수정 지시 내용"}}

2. download: 파일 다운로드
   예: "pdf로 받고 싶어", "다운로드", "워드로 줘"
   형식: {{"type": "download", "format": "pdf|docx|xlsx|md|null"}}
   - 형식 언급 없으면 format: null

3. new_report: 새 보고서 생성
   예: "새 보고서", "다른 데이터로", "처음부터"
   형식: {{"type": "new_report"}}

4. done: 종료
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

복합 요청 처리:
- "결론 수정하고 pdf로 줘" → [{{"type": "revise", "instruction": "결론 수정"}}, {{"type": "download", "format": "pdf"}}]
- "pdf로 만들어줘" → [{{"type": "download", "format": "pdf"}}]
- "결론 더 자세히" → [{{"type": "revise", "instruction": "결론 더 자세히"}}]
- "차트 제거해줘" → [{{"type": "revise", "instruction": "차트 제거"}}]

actions 배열 순서:
- revise가 있으면 항상 먼저
- download는 revise 다음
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
            if action_type == "revise":
                revise_action = {
                    "type": "revise",
                    "instruction": action.get("instruction", "")
                }
                # visualization_changes 추가 (있으면)
                if visualization_changes:
                    revise_action["visualization_changes"] = visualization_changes
                    print(f"[DEBUG] revise action에 visualization_changes 추가: {visualization_changes}", file=sys.stderr)
                else:
                    print(f"[DEBUG] visualization_changes 없음, revise action에 추가 안 함", file=sys.stderr)
                validated_actions.append(revise_action)
            elif action_type == "download":
                validated_actions.append({
                    "type": "download",
                    "format": action.get("format")
                })
            elif action_type in ["new_report", "done"]:
                validated_actions.append({"type": action_type})
        
        print(f"[DEBUG] RevisionInterpreter 최종 validated_actions: {validated_actions}", file=sys.stderr)
        
        return {
            "actions": validated_actions,
            "reason": result.get("reason", "")
        }
