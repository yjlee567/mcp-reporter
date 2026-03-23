"""
FastAPI Backend - Orchestrator 중심 아키텍처
모든 대화 처리는 Orchestrator.process()로 통합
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
import sys
import base64
from datetime import datetime

from mcp_client import MCPClient
from core.orchestrator import Orchestrator
from core.state import ConversationState

# MCP 클라이언트
mcp_client = MCPClient()

# Orchestrator - 모든 대화 처리의 중심
orchestrator = Orchestrator(mcp_client=mcp_client)

# 보고서 임시 저장소
report_store: Dict[str, Dict[str, Any]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버 시작/종료 시 실행되는 lifespan 이벤트"""
    # Startup
    print("🚀 API 서버 시작 중...")
    
    # MCP 서버 연결 재시도 로직
    max_retries = 3
    retry_delay = 3
    
    for attempt in range(1, max_retries + 1):
        try:
            print(f"🔌 MCP 서버 연결 시도 ({attempt}/{max_retries})...")
            await mcp_client.connect()
            print("✅ MCP 서버 연결 완료")
            break
        except Exception as e:
            print(f"⚠️  MCP 서버 연결 실패: {e}")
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
        "sessions": len(orchestrator.session_manager.sessions),
        "reports": len(report_store)
    }

@app.get("/api/tools")
async def get_tools():
    """등록된 데이터 소스 Tool 목록 반환 (UI 소스 패널용)"""
    from core.tool_registry import get_data_source_tools
    tools = get_data_source_tools()
    # 프론트엔드 호환: description을 display_description으로도 제공
    for tool in tools:
        tool["display_description"] = tool.get("description", "")
    return {"tools": tools}



@app.get("/api/report/{report_id}/download")
async def download_report(report_id: str, format: Optional[str] = None, filename: Optional[str] = None):
    """보고서 다운로드 (MCP export_report tool 사용)"""
    print(f"[DEBUG] 다운로드 요청 - report_id: {report_id}, format: {format}, filename: {filename}", file=sys.stderr)
    
    if report_id not in report_store:
        raise HTTPException(status_code=404, detail="보고서를 찾을 수 없습니다")
    
    report = report_store[report_id]
    # 요청 파라미터 format 우선, 없으면 세션 저장 format 사용
    export_format = (format and format.strip()) or report.get("format", "md")
    filename_base = (filename and filename.strip()) or report.get("filename", "report")
    
    print(f"[DEBUG] export_format: {export_format}, filename_base: {filename_base}", file=sys.stderr)
    print(f"[DEBUG] report_data 타입: {type(report['report_data'])}", file=sys.stderr)
    
    try:
        # MCP export_report tool 호출
        print(f"[DEBUG] MCP export_report tool 호출 시작", file=sys.stderr)
        result = await mcp_client.call_tool(
            "export_report",
            {
                "report_data": report["report_data"],
                "format": export_format,
                "filename": filename_base
            }
        )
        
        print(f"[DEBUG] MCP 응답 타입: {type(result)}", file=sys.stderr)
        print(f"[DEBUG] MCP 응답 길이: {len(result) if result else 0}", file=sys.stderr)
        print(f"[DEBUG] MCP 응답 앞 200자: {result[:200] if result else 'None'}", file=sys.stderr)
        
        # 빈 응답 체크
        if not result or not result.strip():
            print(f"[DEBUG] 빈 응답 수신", file=sys.stderr)
            raise HTTPException(status_code=500, detail="MCP 서버에서 빈 응답을 반환했습니다")
        
        # 결과 파싱
        try:
            result_data = json.loads(result)
            print(f"[DEBUG] JSON 파싱 성공", file=sys.stderr)
        except json.JSONDecodeError as e:
            print(f"[DEBUG] JSON 파싱 실패: {e}", file=sys.stderr)
            print(f"[DEBUG] 파싱 실패한 응답 전체:\n{result}", file=sys.stderr)
            raise HTTPException(status_code=500, detail=f"MCP 응답 파싱 실패: {str(e)}")
        
        # 에러 체크
        if "error" in result_data:
            error_type = result_data.get("type", "Unknown")
            error_msg = result_data.get("error", "알 수 없는 오류")
            
            print(f"[DEBUG] Export 오류: {error_msg}", file=sys.stderr)
            
            if error_type == "ValueError":
                raise HTTPException(status_code=400, detail=error_msg)
            else:
                if "traceback" in result_data:
                    print(f"[DEBUG] Traceback:\n{result_data['traceback']}", file=sys.stderr)
                raise HTTPException(status_code=500, detail=f"파일 생성 실패: {error_msg}")
        
        # 필수 필드 체크
        if "file_data" not in result_data:
            print(f"[DEBUG] file_data 필드 없음", file=sys.stderr)
            raise HTTPException(status_code=500, detail="MCP 응답에 file_data 필드가 없습니다")
        
        # Base64 디코딩
        try:
            file_bytes = base64.b64decode(result_data["file_data"])
            print(f"[DEBUG] Base64 디코딩 성공, 파일 크기: {len(file_bytes)} bytes", file=sys.stderr)
        except Exception as e:
            print(f"[DEBUG] Base64 디코딩 실패: {e}", file=sys.stderr)
            raise HTTPException(status_code=500, detail=f"파일 데이터 디코딩 실패: {str(e)}")
        
        full_filename = result_data.get("filename", f"{filename_base}.{export_format}")
        media_type = result_data.get("media_type", "application/octet-stream")
        
        print(f"[DEBUG] 다운로드 준비 완료 - filename: {full_filename}, media_type: {media_type}", file=sys.stderr)
        
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(full_filename)}"
        }
        
        return Response(
            content=file_bytes,
            media_type=media_type,
            headers=headers
        )
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"[DEBUG] 예외 발생: {str(e)}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        raise HTTPException(status_code=500, detail=f"파일 생성 실패: {str(e)}")


@app.post("/api/sessions")
async def create_session(request: SessionCreate):
    """세션 생성"""
    session_id = str(uuid.uuid4())
    orchestrator.session_manager.create(session_id, request.llm_provider)
    return {"session_id": session_id}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    """세션 삭제"""
    orchestrator.session_manager.delete(session_id)
    return {"status": "deleted"}


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str):
    """세션 조회"""
    if session_id not in orchestrator.session_manager.sessions:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다")
    
    return {
        "id": session_id,
        "state": orchestrator.session_manager.get_state(session_id).value,
        "context": orchestrator.session_manager.get_context(session_id),
        "history": orchestrator.session_manager.get_conversation_history(session_id)
    }


@app.websocket("/ws/chat/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    WebSocket 채팅 엔드포인트 - 단순화된 아키텍처
    
    핵심 원칙:
    - orchestrator.process() 한 번만 호출
    - State별 분기 제거
    - 메시지 순서대로 전송
    """
    
    try:
        await websocket.accept()
        print(f"✅ WebSocket 연결 수락: {session_id}")
    except Exception as e:
        print(f"❌ WebSocket accept 실패: {e}")
        return
    
    if session_id not in orchestrator.session_manager.sessions:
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
            "content": "안녕하세요! 보고서 생성을 도와드리겠습니다.\n\n예시:\n- '이번주 CPU 사용량 레포트 작성해줘'\n- '매출 데이터 분석 보고서 만들어줘'\n- '고객 만족도 리포트 생성'"
        })
        await websocket.send_json({"type": "done"})
        
        while True:
            # 1. 메시지 수신
            try:
                data = await websocket.receive_json()
                message_content = data.get("content", "")
                llm_provider = data.get("llm_provider")
                print(f"📨 메시지 수신: {message_content[:50]}...")
            except Exception as e:
                print(f"❌ 메시지 수신 실패: {e}")
                break
            
            # 2. LLM Provider 설정
            if llm_provider:
                provider_map = {"claude": "anthropic", "gpt": "openai", "gemini": "gemini"}
                mapped_provider = provider_map.get(llm_provider, llm_provider)
                orchestrator.session_manager.update_context(session_id, "llm_provider", mapped_provider)
            
            # 3. orchestrator.process() 호출
            try:
                result = await orchestrator.process(session_id, message_content, report_store)
                
                # 4. result["messages"] 순서대로 전송
                messages = result.get("messages", [])
                for msg in messages:
                    await websocket.send_json(msg)
                    # loading 메시지는 즉시 전송 보장
                    if msg.get("type") == "loading":
                        await asyncio.sleep(0)
                
                # 5. done 전송
                await websocket.send_json({"type": "done"})
            
            except Exception as e:
                import traceback
                print(f"[ERROR] 메시지 처리 실패: {e}", file=sys.stderr)
                traceback.print_exc(file=sys.stderr)
                
                await websocket.send_json({
                    "type": "error",
                    "content": "처리 중 오류가 발생했습니다. 다시 시도해주세요."
                })
                await websocket.send_json({"type": "done"})
    
    except WebSocketDisconnect:
        print(f"🔌 WebSocket 연결 종료: {session_id}")
        
        # 세션의 보고서들을 report_store에서 제거
        try:
            session_reports = orchestrator.session_manager.get_context(session_id).get("reports", [])
            for r in session_reports:
                report_id = r.get("report_id")
                if report_id and report_id in report_store:
                    report_store.pop(report_id)
                    print(f"🗑️  보고서 제거: {report_id}")
        except Exception as cleanup_error:
            print(f"⚠️  보고서 정리 중 오류: {cleanup_error}")
    except Exception as e:
        print(f"❌ WebSocket 에러: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
