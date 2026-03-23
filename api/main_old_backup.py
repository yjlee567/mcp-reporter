"""
FastAPI Backend - Web과 MCP 서버를 연결하는 중간 레이어
LangChain 기반 대화 관리 및 멀티턴 처리
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager
from urllib.parse import quote
import asyncio
import json
import uuid
from datetime import datetime

from mcp_client import MCPClient
from core.orchestrator import Orchestrator
from core.state import ConversationState

# MCP 클라이언트 (unified-mcp-reporter와 통신)
mcp_client = MCPClient()

# Orchestrator (대화 흐름 조율) - 모든 대화 처리의 중심
orchestrator = Orchestrator(mcp_client=mcp_client)

# 보고서 임시 저장소 (메모리)
report_store: Dict[str, Dict[str, Any]] = {}
# {
#   report_id: {
#     "content": "마크다운 원본",
#     "filename": "파일명 (확장자 제외)",
#     "format": "md | docx | xlsx",
#     "created_at": "ISO 날짜"
#   }
# }


@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버 시작/종료 시 실행되는 lifespan 이벤트"""
    # Startup
    print("🚀 API 서버 시작 중...")
    
    # MCP 서버 연결 재시도 로직 (최대 3회, 간격 3초)
    max_retries = 3
    retry_delay = 3  # 초
    connected = False
    
    for attempt in range(1, max_retries + 1):
        try:
            print(f"🔌 MCP 서버 연결 시도 ({attempt}/{max_retries})...")
            # MCP 서버 연결 시도 (anyio 호환 - timeout 없이 직접 호출)
            await mcp_client.connect()
            print("✅ MCP 서버 연결 완료")
            connected = True
            break
        except Exception as e:
            print(f"⚠️  MCP 서버 연결 실패: {e}")
            # 재시도 전 반드시 disconnect() 호출하여 이전 연결 정리
            try:
                await mcp_client.disconnect()
            except:
                pass
            
            if attempt < max_retries:
                print(f"   {retry_delay}초 후 재시도...")
                await asyncio.sleep(retry_delay)
            else:
                print("⚠️  MCP 서버 연결 실패 - 최대 재시도 횟수 초과")
                print("⚠️  MCP 서버 없이 API 서버만 실행됩니다")
                import traceback
                traceback.print_exc()
    
    yield
    
    # Shutdown
    print("🛑 API 서버 종료 중...")
    await mcp_client.disconnect()
    print("✅ MCP 서버 연결 종료")


app = FastAPI(
    title="MCP Reporter API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SessionCreate(BaseModel):
    """세션 생성 요청"""
    llm_provider: Optional[str] = "anthropic"


class ChatMessage(BaseModel):
    """채팅 메시지"""
    content: str
    llm_provider: Optional[str] = "anthropic"


@app.get("/")
async def root():
    """API 정보"""
    return {
        "name": "MCP Reporter API",
        "version": "1.0.0",
        "status": "running",
        "mcp_connected": mcp_client.is_connected()
    }


@app.get("/api/health")
async def health_check():
    """헬스 체크"""
    return {
        "status": "healthy",
        "mcp_connected": mcp_client.is_connected(),
        "sessions": len(orchestrator.sessions),
        "reports": len(report_store)
    }


@app.get("/api/report/{report_id}/download")
async def download_report(report_id: str, format: Optional[str] = None, filename: Optional[str] = None):
    """
    보고서 다운로드
    
    Args:
        report_id: 보고서 ID
        format: 파일 형식 (md, docx, xlsx) - 없으면 저장된 형식 사용
        filename: 파일명 (확장자 제외) - 없으면 저장된 파일명 사용
    
    Returns:
        파일 바이트 데이터
    """
    import sys
    
    print(f"[DEBUG] 다운로드 요청 - report_id: {report_id}, format 파라미터: {format}, filename 파라미터: {filename}", file=sys.stderr)
    
    if report_id not in report_store:
        raise HTTPException(status_code=404, detail="보고서를 찾을 수 없습니다")
    
    report = report_store[report_id]
    print(f"[DEBUG] report_store에서 가져온 report: {report}", file=sys.stderr)
    
    # 형식 결정 (파라미터 우선, 없으면 저장된 형식)
    export_format = format or report["format"]
    print(f"[DEBUG] 사용할 export_format: {export_format}", file=sys.stderr)
    
    # 파일명 결정 (파라미터 우선, 없으면 저장된 파일명)
    filename_base = filename or report["filename"]
    print(f"[DEBUG] 사용할 filename_base: {filename_base}", file=sys.stderr)
    
    try:
        # Exporter 가져오기
        exporter = get_exporter(export_format)
        print(f"[DEBUG] 사용된 exporter: {exporter.__class__.__name__}", file=sys.stderr)
        
        # 파일 변환 (구조화된 JSON 전달)
        file_bytes = exporter.export(report["report_data"])
        
        # 파일명 생성 (확장자 포함)
        full_filename = f"{filename_base}.{export_format}"
        print(f"[DEBUG] 생성된 파일명: {full_filename}", file=sys.stderr)
        
        # MIME 타입
        media_type = exporter.get_media_type()
        print(f"[DEBUG] MIME 타입: {media_type}", file=sys.stderr)
        
        # 응답 헤더 (UTF-8 파일명 지원)
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(full_filename)}"
        }
        
        return Response(
            content=file_bytes,
            media_type=media_type,
            headers=headers
        )
    
    except ValueError as e:
        print(f"[DEBUG] ValueError: {str(e)}", file=sys.stderr)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        print(f"[DEBUG] Exception: {str(e)}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        raise HTTPException(status_code=500, detail=f"파일 생성 실패: {str(e)}")


@app.post("/api/sessions")
async def create_session(request: SessionCreate):
    """세션 생성"""
    session_id = str(uuid.uuid4())
    orchestrator.create_session(session_id, request.llm_provider)
    return {"session_id": session_id}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    """세션 삭제"""
    orchestrator.delete_session(session_id)
    return {"status": "deleted"}


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str):
    """세션 조회"""
    if session_id not in orchestrator.sessions:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다")
    
    return {
        "id": session_id,
        "state": orchestrator.get_state(session_id).value,
        "context": orchestrator.get_context(session_id),
        "history": orchestrator.get_conversation_history(session_id)
    }


@app.get("/api/health")
async def health_check():
    """헬스 체크"""
    return {
        "status": "healthy",
        "mcp_connected": mcp_client.is_connected(),
        "sessions": len(orchestrator.sessions),
        "reports": len(report_store)
    }


@app.websocket("/ws/chat/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    WebSocket 채팅 엔드포인트 (LangChain 기반 멀티턴 대화)
    
    흐름:
    1. 사용자 메시지 수신
    2. LLM이 의도 파악 (이전 대화 맥락 포함)
    3. 상태에 따라 적절한 MCP Tool 호출
    4. 결과를 스트리밍으로 반환
    """
    
    try:
        await websocket.accept()
        print(f"✅ WebSocket 연결 수락: {session_id}")
    except Exception as e:
        print(f"❌ WebSocket accept 실패: {e}")
        return
    
    if session_id not in conversation_manager.sessions:
        print(f"❌ 세션을 찾을 수 없음: {session_id}")
        try:
            await websocket.send_json({
                "type": "error",
                "content": "세션을 찾을 수 없습니다"
            })
            await websocket.close()
        except:
            pass
        return
    
    try:
        # 환영 메시지
        await websocket.send_json({
            "type": "message",
            "role": "assistant",
            "content": "안녕하세요! 보고서 생성을 도와드리겠습니다.\n\n예시:\n- '이번주 CPU 사용량 레포트 작성해줘 (with openai)'\n- '매출 데이터 분석 보고서 만들어줘'\n- '고객 만족도 리포트 생성'"
        })
        await websocket.send_json({"type": "done"})
        print(f"✅ 환영 메시지 전송 완료: {session_id}")
        
        while True:
            # 클라이언트 메시지 수신
            try:
                data = await websocket.receive_json()
                message_content = data.get("content", "")
                llm_provider = data.get("llm_provider")
                print(f"📨 메시지 수신: {message_content[:50]}...")
            except Exception as e:
                print(f"❌ 메시지 수신 실패: {e}")
                break
            
            # LLM Provider를 컨텍스트에 저장
            if llm_provider:
                # Provider 이름 매핑 (claude → anthropic)
                provider_map = {
                    "claude": "anthropic",
                    "gpt": "openai",
                    "gemini": "gemini"
                }
                mapped_provider = provider_map.get(llm_provider, llm_provider)
                conversation_manager.update_context(session_id, "llm_provider", mapped_provider)
            
            # 상태 메시지
            try:
                await websocket.send_json({
                    "type": "status",
                    "content": "🤔 요청을 분석하고 있습니다..."
                })
            except Exception as e:
                print(f"❌ 상태 메시지 전송 실패: {e}")
                break
            
            # 전역 에러 핸들러 시작
            try:
                # 변수 초기화 (모든 코드 경로에서 사용 가능하도록)
                response_text = ""
                
                # 현재 상태 가져오기 (에러 복구를 위해 저장)
                current_state = conversation_manager.get_state(session_id)
                original_state = current_state  # 에러 발생 시 복구용
                context = conversation_manager.get_context(session_id)
                
                import sys
                print(f"[DEBUG] 현재 상태: {current_state.value}", file=sys.stderr)
                print(f"[DEBUG] 사용자 입력: {message_content}", file=sys.stderr)
                
                # FORMAT_SELECTION, TEMPLATE_SELECTION, TEMPLATE_CUSTOMIZE, REVISION, FILE_READY 상태에서는 LLM 의도 분석 건너뛰기
                if current_state == ConversationState.TEMPLATE_SELECTION:
                    # 템플릿 선택 처리 - Orchestrator로 위임
                    print(f"[DEBUG] TEMPLATE_SELECTION 상태 - Orchestrator 호출", file=sys.stderr)
                    
                    result = await orchestrator._handle_template_selection(session_id, message_content)
                    
                    for msg in result["messages"]:
                        await websocket.send_json(msg)
                    
                    if result["continue_to_report_generation"]:
                        # 보고서 생성으로 계속 진행
                        current_state = ConversationState.REPORT_GENERATION
                        # 아래 REPORT_GENERATION 로직으로 fall through
                    elif result["continue_to_customize"]:
                        # 커스터마이징으로 계속
                        await websocket.send_json({"type": "done"})
                        continue
                    else:
                        # 잘못된 입력
                        await websocket.send_json({"type": "done"})
                        continue
                
                elif current_state == ConversationState.TEMPLATE_CUSTOMIZE:
                    # 템플릿 커스터마이징 처리 - Orchestrator로 위임
                    print(f"[DEBUG] TEMPLATE_CUSTOMIZE 상태 - Orchestrator 호출", file=sys.stderr)
                    
                    result = await orchestrator._handle_template_customize(session_id, message_content)
                    
                    for msg in result["messages"]:
                        await websocket.send_json(msg)
                    
                    await websocket.send_json({"type": "done"})
                    
                    if result["continue_to_report_generation"]:
                        # 보고서 생성으로 계속 진행
                        current_state = ConversationState.REPORT_GENERATION
                        # 아래 REPORT_GENERATION 로직으로 fall through
                    else:
                        continue
                
                elif current_state == ConversationState.REVISION:
                    # 보고서 수정 처리 - Orchestrator로 위임
                    print(f"[DEBUG] REVISION 상태 - Orchestrator 호출", file=sys.stderr)
                    
                    result = await orchestrator._handle_revision(session_id, message_content, report_store)
                    
                    # 메시지 전송
                    for msg in result:
                        # continue_to_idle 플래그 확인 (new_report인 경우)
                        if msg.get("type") == "continue_to_idle":
                            # IDLE 로직으로 계속 진행
                            current_state = ConversationState.IDLE
                            message_content = msg.get("message")
                            # 아래 IDLE 로직으로 fall through
                            break
                        else:
                            await websocket.send_json(msg)
                    else:
                        # new_report가 아니면 done 신호 전송
                        await websocket.send_json({"type": "done"})
                        continue
                    # new_report면 아래 IDLE 로직으로 계속 진행
                
                elif current_state == ConversationState.FORMAT_SELECTION:
                    # 확장자 선택 처리 - Orchestrator로 위임
                    print(f"[DEBUG] FORMAT_SELECTION 상태 - Orchestrator 호출", file=sys.stderr)
                    
                    result = await orchestrator._handle_format_selection(session_id, message_content, report_store)
                    for msg in result:
                        await websocket.send_json(msg)
                    
                    await websocket.send_json({"type": "done"})
                    continue
                
                elif current_state == ConversationState.FILE_READY:
                    # FILE_READY 상태 처리 - Orchestrator로 위임
                    print(f"[DEBUG] FILE_READY 상태 - Orchestrator 호출", file=sys.stderr)
                    
                    result = await orchestrator._handle_file_ready(session_id, message_content, report_store)
                    
                    # 메시지 전송
                    for msg in result:
                        # continue_to_revision 플래그 확인 (content_revision인 경우)
                        if msg.get("type") == "continue_to_revision":
                            # REVISION 로직으로 계속 진행하지 않고 done 전송
                            # (다음 루프에서 REVISION 로직이 revision_request를 처리)
                            pass
                        else:
                            await websocket.send_json(msg)
                    
                    # done 신호 전송
                    await websocket.send_json({"type": "done"})
                    continue
                
                # IDLE 상태에서만 LLM 기반 의도 파악 실행
                if current_state == ConversationState.IDLE:
                    # 0. 단순 숫자 입력 차단
                    if message_content.strip().isdigit():
                        print(f"[DEBUG] 단순 숫자 입력 차단: {message_content}", file=sys.stderr)
                        await websocket.send_json({
                            "type": "message",
                            "role": "assistant",
                            "content": "보고서 생성을 원하시면 구체적으로 말씀해주세요.\n\n예시:\n- 쇼핑몰 매출 분석 보고서 만들어줘\n- 사용자 데이터 분석해줘\n- 상품 현황 보고서 작성해줘"
                        })
                        await websocket.send_json({"type": "done"})
                        continue
                    
                    # 1. LLM 기반 의도 파악 (Orchestrator.process()가 모든 처리 수행)
                    print(f"🔍 의도 분석 시작...")
                    intent_data = await conversation_manager.analyze_intent(
                        session_id, 
                        message_content
                    )
                    print(f"✅ 의도 분석 완료: {intent_data.get('intent')}")
                    
                    # 2. Orchestrator가 이미 처리 완료 - 결과만 확인
                    intent = intent_data["intent"]
                    next_state_str = intent_data.get("next_state")
                    execution_result = intent_data.get("execution_result", {})
                    
                    # 3. greeting 또는 out_of_scope 처리
                    if intent == "greeting":
                        # 인사 응답
                        await websocket.send_json({
                            "type": "message",
                            "role": "assistant",
                            "content": intent_data.get("clarification_question", "안녕하세요! 보고서 생성을 도와드리겠습니다. 어떤 데이터를 분석할까요?")
                        })
                        await websocket.send_json({"type": "done"})
                        continue
                    
                    if intent == "out_of_scope":
                        # 범위 밖 응답
                        await websocket.send_json({
                            "type": "message",
                            "role": "assistant",
                            "content": intent_data.get("clarification_question", "저는 보고서 생성 전문 AI입니다. 데이터 분석이나 보고서 생성을 요청해주세요.")
                        })
                        await websocket.send_json({"type": "done"})
                        continue
                    
                    # 4. 추가 정보 필요 시
                    if intent_data.get("needs_clarification"):
                        await websocket.send_json({
                            "type": "message",
                            "role": "assistant",
                            "content": intent_data["clarification_question"]
                        })
                        await websocket.send_json({"type": "done"})
                        continue
                    
                    # 5. Orchestrator가 데이터 수집 완료한 경우
                    if "tool_result" in execution_result:
                        # 데이터 수집 완료 알림
                        await websocket.send_json({
                            "type": "status",
                            "content": "✅ 데이터 수집 완료\n🎯 템플릿 추천 중..."
                        })
                        
                        # 템플릿 선택으로 진행
                        # 현재 상태 업데이트
                        current_state = conversation_manager.get_state(session_id)
                        
                        # 템플릿 목록 가져오기
                        try:
                            templates_result = await orchestrator._execute_tool("list_templates", {})
                            templates_data = json.loads(templates_result)
                            
                            if templates_data.get("status") == "success":
                                templates = templates_data.get("templates", [])
                                context = conversation_manager.get_context(session_id)
                                collected_data = context.get("collected_data", "")
                                
                                # AI 템플릿 추천 (간단한 휴리스틱 사용)
                                recommended_id = "default"
                                recommended_reason = "범용적인 데이터 분석에 적합합니다"
                                
                                # 데이터 특성에 따라 추천
                                data_str = str(collected_data).lower()
                                if "date" in data_str or "time" in data_str or "period" in data_str:
                                    recommended_id = "trend"
                                    recommended_reason = "시계열 데이터가 포함되어 있어 트렌드 분석형이 적합합니다"
                                elif len(str(collected_data)) > 1000:
                                    recommended_id = "technical"
                                    recommended_reason = "대량의 데이터로 기술 분석형이 적합합니다"
                                
                                # 템플릿 옵션 구성
                                template_order = ["executive", "technical", "default", "trend"]
                                template_dict = {t["id"]: t for t in templates}
                                
                                template_options = []
                                for template_id in template_order:
                                    if template_id in template_dict:
                                        template = template_dict[template_id]
                                        label = template["name"]
                                        if template["id"] == recommended_id:
                                            label += " (추천 ⭐)"
                                        template_options.append({
                                            "id": template["id"],
                                            "name": label,
                                            "description": template["description"]
                                        })
                                
                                # 직접 구성하기 옵션 추가
                                template_options.append({
                                    "id": "custom",
                                    "name": "직접 구성하기",
                                    "description": "섹션을 직접 선택하여 커스텀 보고서 작성"
                                })
                                
                                # 상태 전환: TEMPLATE_SELECTION
                                conversation_manager.update_state(session_id, ConversationState.TEMPLATE_SELECTION)
                                
                                # 추천 템플릿 ID 저장
                                conversation_manager.update_context(session_id, "recommended_template_id", recommended_id)
                                
                                # 템플릿 선택 요청
                                await websocket.send_json({
                                    "type": "template_selection",
                                    "content": f"데이터를 분석했습니다. 아래 템플릿을 추천합니다:\n\n{recommended_reason}",
                                    "recommended": recommended_id,
                                    "recommended_reason": recommended_reason,
                                    "options": template_options
                                })
                                await websocket.send_json({"type": "done"})
                                continue
                            else:
                                # 템플릿 목록 조회 실패 시 기본 템플릿으로 진행
                                print(f"⚠️  템플릿 목록 조회 실패, 기본 템플릿 사용", file=sys.stderr)
                                conversation_manager.update_context(session_id, "selected_template_id", "default")
                                conversation_manager.update_state(session_id, ConversationState.REPORT_GENERATION)
                                current_state = ConversationState.REPORT_GENERATION
                                # 보고서 생성으로 계속 진행
                        
                        except Exception as e:
                            print(f"⚠️  템플릿 추천 실패: {e}, 기본 템플릿 사용", file=sys.stderr)
                            conversation_manager.update_context(session_id, "selected_template_id", "default")
                            conversation_manager.update_state(session_id, ConversationState.REPORT_GENERATION)
                            current_state = ConversationState.REPORT_GENERATION
                            # 보고서 생성으로 계속 진행
                    
                    # 6. Orchestrator가 보고서 생성 완료한 경우
                    elif "report_result" in execution_result:
                        # 보고서 생성 완료 처리
                        report_result = execution_result["report_result"]
                        
                        try:
                            report_data = json.loads(report_result)
                            
                            if report_data.get("status") == "success":
                                # 보고서 ID 생성
                                report_id = str(uuid.uuid4())
                                context = conversation_manager.get_context(session_id)
                                topic = context.get("topic", "데이터 분석")
                                
                                # 구조화된 JSON을 서버 메모리에 저장
                                report_json = report_data.get("report", {})
                                
                                report_store[report_id] = {
                                    "report_data": report_json,
                                    "filename": topic.replace(' ', '_').replace('/', '_'),
                                    "title": report_json.get("title", topic),
                                    "format": "md",
                                    "created_at": datetime.now().isoformat()
                                }
                                
                                # 컨텍스트에 report_id 저장
                                conversation_manager.update_context(session_id, "report_id", report_id)
                                
                                # 보고서 생성 완료 알림
                                await websocket.send_json({
                                    "type": "report_generated",
                                    "report_id": report_id
                                })
                                
                                # 확장자 선택 요청
                                await websocket.send_json({
                                    "type": "format_selection",
                                    "content": "보고서가 생성되었습니다! 어떤 형식으로 다운로드하시겠어요?",
                                    "options": [
                                        {"label": "마크다운 (.md)", "value": "md"},
                                        {"label": "워드 (.docx)", "value": "docx"},
                                        {"label": "엑셀 (.xlsx)", "value": "xlsx"},
                                        {"label": "PDF (.pdf)", "value": "pdf"}
                                    ]
                                })
                                await websocket.send_json({"type": "done"})
                                continue
                            else:
                                # 에러 처리
                                error_message = report_data.get("message", "보고서 생성 실패")
                                await websocket.send_json({
                                    "type": "error",
                                    "content": f"❌ {error_message}"
                                })
                                await websocket.send_json({"type": "done"})
                                continue
                        
                        except Exception as e:
                            print(f"❌ 보고서 처리 실패: {e}", file=sys.stderr)
                            await websocket.send_json({
                                "type": "error",
                                "content": "❌ 보고서 생성 중 오류가 발생했습니다."
                            })
                            await websocket.send_json({"type": "done"})
                            continue
                    
                    # 7. 에러 발생한 경우
                    elif "error" in execution_result:
                        error_msg = execution_result["error"]
                        await websocket.send_json({
                            "type": "error",
                            "content": f"❌ 처리 중 오류가 발생했습니다: {error_msg}"
                        })
                        await websocket.send_json({"type": "done"})
                        continue
                    
                    # 8. 기타 경우 - done 신호만 전송
                    await websocket.send_json({"type": "done"})
                
                # REPORT_GENERATION 상태 처리: 템플릿 선택 완료 후 보고서 생성
                if current_state == ConversationState.REPORT_GENERATION:
                    # 상태 메시지
                    await websocket.send_json({
                        "type": "status",
                        "content": f"📝 2단계: AI 보고서 생성 중..."
                    })
                    
                    # 2단계: generate_report Tool 호출
                    print(f"🔧 2단계: generate_report Tool 호출 중...")
                    llm_provider = context.get("llm_provider", "anthropic")
                    topic = context.get("topic", "데이터 분석")
                    template_id = context.get("selected_template_id", "default")
                    collected_data = context.get("collected_data", "")
                    custom_sections = context.get("custom_sections", [])
                    custom_config = context.get("custom_config", {})
                    
                    # generate_report 파라미터 구성
                    report_params = {
                        "data": collected_data,
                        "title": topic,
                        "template_id": template_id,
                        "report_type": "detailed",
                        "llm_provider": llm_provider
                    }
                    
                    # custom 섹션이 있으면 추가 (하위 호환성)
                    if custom_sections:
                        report_params["custom_sections"] = custom_sections
                        print(f"[DEBUG] custom_sections 전달: {custom_sections}", file=sys.stderr)
                    
                    # custom_config가 있으면 추가 (새로운 방식)
                    if custom_config:
                        report_params["custom_config"] = custom_config
                        print(f"[DEBUG] custom_config 전달: {custom_config}", file=sys.stderr)
                    
                    # generate_report Tool 호출 (MCP 서버에서 보고서 생성) - Orchestrator로 이동
                    report_result = await orchestrator._execute_tool("generate_report", report_params)
                    
                    print(f"✅ 2단계 완료: 보고서 생성됨")
                    
                    # JSON 파싱
                    try:
                        # 빈 문자열 체크
                        if not report_result or not report_result.strip():
                            raise ValueError("generate_report가 빈 응답을 반환했습니다")
                        
                        report_data = json.loads(report_result)
                        
                        # status 체크
                        if report_data.get("status") == "error":
                            # 에러 응답 처리
                            error_message = report_data.get("message", "보고서 생성 중 오류가 발생했습니다")
                            print(f"❌ 보고서 생성 에러: {error_message}", file=sys.stderr)
                            
                            await websocket.send_json({
                                "type": "error",
                                "content": f"❌ {error_message}"
                            })
                            
                            # State를 IDLE로 복귀
                            conversation_manager.update_state(session_id, ConversationState.IDLE)
                            print(f"[DEBUG] 에러 발생 - State를 IDLE로 복귀", file=sys.stderr)
                            
                            await websocket.send_json({"type": "done"})
                            continue
                        
                        if report_data.get("status") == "success":
                            # 보고서 ID 생성
                            report_id = str(uuid.uuid4())
                            
                            # 구조화된 JSON을 서버 메모리에 저장
                            report_json = report_data.get("report", {})
                            
                            report_store[report_id] = {
                                "report_data": report_json,  # 구조화된 JSON
                                "filename": topic.replace(' ', '_').replace('/', '_'),
                                "title": report_json.get("title", topic),
                                "format": "md",  # 기본값, 사용자가 선택 후 변경
                                "created_at": datetime.now().isoformat()
                            }
                            
                            # 컨텍스트에 report_id 저장
                            conversation_manager.update_context(session_id, "report_id", report_id)
                            
                            print(f"✅ 보고서 생성 완료 - report_id: {report_id}")
                            
                            # 보고서 생성 완료 알림 (content 포함하지 않음)
                            await websocket.send_json({
                                "type": "report_generated",
                                "report_id": report_id
                            })
                            
                            # 상태 전환: FORMAT_SELECTION
                            conversation_manager.update_state(session_id, ConversationState.FORMAT_SELECTION)
                            print(f"✅ 상태 전환: REPORT_GENERATION → FORMAT_SELECTION")
                            
                            # 확장자 선택 요청
                            await websocket.send_json({
                                "type": "format_selection",
                                "content": "보고서가 생성되었습니다! 어떤 형식으로 다운로드하시겠어요?",
                                "options": [
                                    {"label": "마크다운 (.md)", "value": "md"},
                                    {"label": "워드 (.docx)", "value": "docx"},
                                    {"label": "엑셀 (.xlsx)", "value": "xlsx"},
                                    {"label": "PDF (.pdf)", "value": "pdf"}
                                ]
                            })
                            print(f"✅ format_selection 메시지 전송 완료")
                        else:
                            # status가 success도 error도 아닌 경우
                            error_message = report_data.get("message", "알 수 없는 응답 형식입니다")
                            print(f"❌ 예상치 못한 응답: {error_message}", file=sys.stderr)
                            
                            await websocket.send_json({
                                "type": "error",
                                "content": f"❌ {error_message}"
                            })
                            
                            # State를 IDLE로 복귀
                            conversation_manager.update_state(session_id, ConversationState.IDLE)
                            print(f"[DEBUG] 예상치 못한 응답 - State를 IDLE로 복귀", file=sys.stderr)
                    
                    except (json.JSONDecodeError, ValueError) as e:
                        # JSON 파싱 실패 또는 빈 응답 처리
                        print(f"❌ JSON 파싱 실패: {e}", file=sys.stderr)
                        print(f"[DEBUG] 응답 내용: {report_result[:200] if report_result else '(빈 응답)'}", file=sys.stderr)
                        
                        await websocket.send_json({
                            "type": "error",
                            "content": "❌ 보고서 생성 중 오류가 발생했습니다. 다시 시도해주세요."
                        })
                        
                        # State를 IDLE로 복귀
                        conversation_manager.update_state(session_id, ConversationState.IDLE)
                        print(f"[DEBUG] 파싱 실패 - State를 IDLE로 복귀", file=sys.stderr)
                    
                    # 파이프라인 완료 - 컨텍스트 정리
                    conversation_manager.update_context(session_id, "pipeline_stage", None)
                    conversation_manager.update_context(session_id, "report_requested", False)
                    
                    # done 신호 전송 (REPORT_GENERATION 상태 처리 완료)
                    await websocket.send_json({"type": "done"})
                    print(f"✅ REPORT_GENERATION 상태 처리 완료 - done 신호 전송")
                    continue
                
                else:
                    # 일반 Tool 호출 (파이프라인 아님)
                    # generate_report는 반드시 REPORT_GENERATION 상태에서만 호출되어야 함
                    if intent == "generate_report":
                        print(f"⚠️  generate_report는 REPORT_GENERATION 상태에서만 호출 가능 (현재: {current_state.value})")
                        await websocket.send_json({
                            "type": "message",
                            "role": "assistant",
                            "content": "보고서 생성을 원하시면 먼저 분석할 데이터를 말씀해주세요.\n\n예시:\n- 쇼핑몰 상품 데이터 분석해줘\n- 사용자 현황 보고서 만들어줘\n- 업무 진행 상황 리포트 작성해줘"
                        })
                        
                        # State를 IDLE로 초기화
                        conversation_manager.update_state(session_id, ConversationState.IDLE)
                        print(f"[DEBUG] 잘못된 Tool 호출 - State를 IDLE로 초기화", file=sys.stderr)
                        
                        await websocket.send_json({"type": "done"})
                        continue
                    
                    # 상태 메시지
                    await websocket.send_json({
                        "type": "status",
                        "content": f"🔧 {intent} 처리 중..."
                    })
                    
                    # MCP Tool 호출
                    async for chunk in mcp_client.process_intent(
                        intent=intent,
                        parameters=parameters,
                        context=context,
                        session_id=session_id
                    ):
                        response_text += chunk
                        # llm_provider 정보를 chunk에 포함
                        await websocket.send_json({
                            "type": "chunk",
                            "content": chunk,
                            "llm_provider": context.get("llm_provider", "anthropic")
                        })
                
                # 5. 응답에서 중요 정보 추출하여 컨텍스트에 저장 (response_text가 있을 때만)
                if response_text:
                    # 제안 파일명 추출
                    import re
                    filename_match = re.search(r'제안 파일명.*?`([^`]+)`', response_text)
                    if filename_match:
                        suggested_filename = filename_match.group(1)
                        conversation_manager.update_context(session_id, "suggested_filename", suggested_filename)
                
                # 6. 상태에 따라 후속 질문
                if next_state == ConversationState.TEMPLATE_SELECTION:
                    await websocket.send_json({
                        "type": "message",
                        "role": "assistant",
                        "content": "\n\n어떤 템플릿을 사용하시겠습니까? (번호를 입력하세요)"
                    })
                # Note: COMPLETED state no longer exists, tasks complete to IDLE automatically
            
            # 전역 에러 핸들러
            except Exception as e:
                import traceback
                
                # 에러 로그 통일
                print(f"[ERROR] State: {original_state.value}", file=sys.stderr)
                print(f"[ERROR] 에러 종류: {type(e).__name__}", file=sys.stderr)
                print(f"[ERROR] 메시지: {str(e)}", file=sys.stderr)
                traceback.print_exc(file=sys.stderr)
                
                # State별 복구 전략
                recovery_state = original_state
                recovery_message = "처리 중 오류가 발생했습니다.\n다시 시도하거나 다른 방식으로 입력해주세요."
                
                # LLM 호출 실패 전용 처리
                error_type = type(e).__name__
                error_msg = str(e).lower()
                
                if "api" in error_msg and "key" in error_msg:
                    recovery_message = "❌ LLM API 키를 확인해주세요.\n설정을 확인하고 다시 시도해주세요."
                elif "timeout" in error_msg or "timed out" in error_msg:
                    recovery_message = "❌ 응답 시간이 초과되었습니다.\n다시 시도해주세요."
                elif "connection" in error_msg or "network" in error_msg:
                    recovery_message = "❌ 네트워크 연결 오류가 발생했습니다.\n연결을 확인하고 다시 시도해주세요."
                elif "llm" in error_msg or "anthropic" in error_msg or "openai" in error_msg or "gemini" in error_msg:
                    recovery_message = "❌ LLM 호출 중 오류가 발생했습니다.\n다시 시도해주세요."
                
                # State별 복구 전략
                if original_state == ConversationState.IDLE:
                    recovery_state = ConversationState.IDLE
                    recovery_message += "\n\n다시 말씀해주세요."
                    recovery_strategy = "IDLE 유지"
                
                elif original_state == ConversationState.TEMPLATE_SELECTION:
                    recovery_state = ConversationState.TEMPLATE_SELECTION
                    recovery_message += "\n\n템플릿 선택을 다시 시도해주세요."
                    recovery_strategy = "TEMPLATE_SELECTION 유지"
                
                elif original_state == ConversationState.TEMPLATE_CUSTOMIZE:
                    recovery_state = ConversationState.TEMPLATE_CUSTOMIZE
                    recovery_message += "\n\n다시 입력해주시거나 '기본으로 해줘'라고 말씀해주세요."
                    recovery_strategy = "TEMPLATE_CUSTOMIZE 유지"
                
                elif original_state == ConversationState.REPORT_GENERATION:
                    recovery_state = ConversationState.IDLE
                    recovery_message = "❌ 보고서 생성 중 오류가 발생했습니다.\n처음부터 다시 시도해주세요."
                    recovery_strategy = "IDLE로 복귀 (생성 재시도는 처음부터)"
                
                elif original_state == ConversationState.FORMAT_SELECTION:
                    recovery_state = ConversationState.FORMAT_SELECTION
                    recovery_message += "\n\n형식 선택을 다시 시도해주세요. (md/docx/xlsx/pdf)"
                    recovery_strategy = "FORMAT_SELECTION 유지"
                
                elif original_state == ConversationState.FILE_READY:
                    recovery_state = ConversationState.FILE_READY
                    recovery_message += "\n\n무엇을 도와드릴까요?\n• 파일명 변경: '파일명 xxx로 해줘'\n• 내용 수정: '결론 더 자세히 써줘'\n• 템플릿 변경: '경영진용으로 바꿔줘'\n• 새 보고서: '새 보고서 만들어줘'"
                    recovery_strategy = "FILE_READY 유지"
                
                elif original_state == ConversationState.REVISION:
                    recovery_state = ConversationState.REVISION
                    recovery_message = "❌ 수정 요청 처리 중 오류가 발생했습니다.\n다시 말씀해주세요."
                    recovery_strategy = "REVISION 유지"
                
                else:
                    # 기타 상태는 IDLE로 복귀
                    recovery_state = ConversationState.IDLE
                    recovery_strategy = "IDLE로 복귀 (알 수 없는 상태)"
                
                print(f"[ERROR] 복구 전략: {recovery_strategy}", file=sys.stderr)
                
                # State 복구
                conversation_manager.update_state(session_id, recovery_state)
                
                # 사용자에게 에러 메시지 전송
                try:
                    await websocket.send_json({
                        "type": "error",
                        "content": recovery_message,
                        "current_state": recovery_state.value,
                        "recoverable": True
                    })
                except:
                    pass
            
            finally:
                # 성공/실패 관계없이 반드시 done 신호 전송
                try:
                    await websocket.send_json({
                        "type": "done"
                    })
                    print(f"✅ 메시지 처리 완료")
                except:
                    pass
    
    except WebSocketDisconnect:
        print(f"🔌 WebSocket 연결 종료: {session_id}")
    except Exception as e:
        print(f"❌ WebSocket 에러: {e}")
        import traceback
        traceback.print_exc()
        try:
            await websocket.send_json({
                "type": "error",
                "content": str(e)
            })
        except:
            pass


@app.post("/api/chat")
async def chat(session_id: str, message: ChatMessage):
    """
    REST API 채팅 엔드포인트 (WebSocket 대신 사용 가능)
    """
    if session_id not in conversation_manager.sessions:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다")
    
    # LLM 기반 의도 파악
    intent_data = await conversation_manager.analyze_intent(session_id, message.content)
    
    # 추가 정보 필요 시
    if intent_data.get("needs_clarification"):
        return {
            "response": intent_data["clarification_question"],
            "session_id": session_id,
            "state": conversation_manager.get_state(session_id).value
        }
    
    # 상태 업데이트
    next_state = ConversationState(intent_data["next_state"])
    conversation_manager.update_state(session_id, next_state)
    
    # MCP Tool 호출
    context = conversation_manager.get_context(session_id)
    result = await mcp_client.process_intent_sync(
        intent=intent_data["intent"],
        parameters=intent_data.get("parameters", {}),
        context=context,
        session_id=session_id
    )
    
    return {
        "response": result,
        "session_id": session_id,
        "state": next_state.value
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
