"""
FastAPI Backend - 단순화된 버전 (Orchestrator 기반)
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

# MCP 클라이언트
mcp_client = MCPClient()

# Orchestrator (대화 흐름 조율)
orchestrator = Orchestrator(mcp_client=mcp_client)

# 보고서 임시 저장소
report_store: Dict[str, Dict[str, Any]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버 시작/종료 시 실행되는 lifespan 이벤트"""
    # Startup
    print("🚀 API 서버 시작 중...")
    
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
    """보고서 다운로드"""
    import sys
    
    print(f"[DEBUG] 다운로드 요청 - report_id: {report_id}, format: {format}, filename: {filename}", file=sys.stderr)
    
    if report_id not in report_store:
        raise HTTPException(status_code=404, detail="보고서를 찾을 수 없습니다")
    
    report = report_store[report_id]
    export_format = format or report["format"]
    filename_base = filename or report["filename"]
    
    try:
        exporter = get_exporter(export_format)
        file_bytes = exporter.export(report["report_data"])
        full_filename = f"{filename_base}.{export_format}"
        media_type = exporter.get_media_type()
        
        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(full_filename)}"
        }
        
        return Response(
            content=file_bytes,
            media_type=media_type,
            headers=headers
        )
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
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


@app.websocket("/ws/chat/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    WebSocket 채팅 엔드포인트 (단순화된 버전)
    
    흐름:
    1. 메시지 수신
    2. orchestrator.process() 호출
    3. result["messages"] 순서대로 WebSocket 전송
    4. 끝
    """
    try:
        await websocket.accept()
        print(f"✅ WebSocket 연결 수락: {session_id}")
    except Exception as e:
        print(f"❌ WebSocket accept 실패: {e}")
        return
    
    if session_id not in orchestrator.sessions:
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
            "content": "안녕하세요! 보고서 생성을 도와드리겠습니다."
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
            
            # LLM Provider 저장
            if llm_provider:
                provider_map = {
                    "claude": "anthropic",
                    "gpt": "openai",
                    "gemini": "gemini"
                }
                mapped_provider = provider_map.get(llm_provider, llm_provider)
                orchestrator.update_context(session_id, "llm_provider", mapped_provider)
            
            # 2. Orchestrator 호출
            try:
                result = await orchestrator.process(session_id, message_content)
                
                # 3. 메시지 전송
                messages = result.get("messages", [])
                for msg in messages:
                    await websocket.send_json(msg)
                
                # 4. done 신호
                await websocket.send_json({"type": "done"})
                
            except Exception as e:
                print(f"❌ 처리 실패: {e}")
                import traceback
                traceback.print_exc()
                
                await websocket.send_json({
                    "type": "error",
                    "content": f"처리 중 오류가 발생했습니다: {str(e)}"
                })
                await websocket.send_json({"type": "done"})
    
    except WebSocketDisconnect:
        print(f"🔌 WebSocket 연결 종료: {session_id}")
    except Exception as e:
        print(f"❌ WebSocket 에러: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
