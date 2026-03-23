"""
MCP 클라이언트 - unified-mcp-reporter 서버와 통신
stdio 및 SSE(HTTP) 전송 방식 모두 지원
"""
import asyncio
import json
import re
import os
import sys
from pathlib import Path
from typing import AsyncIterator, Optional, Dict, Any, List
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import Tool
from dotenv import load_dotenv

# 환경변수 로드 - api/.env 파일 명시적으로 로드
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path, override=True)
print(f"🔍 DEBUG: Loading .env from {env_path}", file=sys.stderr, flush=True)
print(f"🔍 DEBUG: .env exists = {env_path.exists()}", file=sys.stderr, flush=True)


class MCPClient:
    """
    MCP 서버와 통신하는 클라이언트
    
    전송 방식:
    - stdio: unified-mcp-reporter 서버를 프로세스로 실행하고 stdin/stdout으로 통신
    - sse: HTTP SSE 엔드포인트로 통신
    
    중요: anyio 기반 MCP SDK와 asyncio.wait_for() 충돌 방지를 위해
    context manager를 수동으로 관리합니다.
    """
    
    def __init__(
        self,
        transport: Optional[str] = None,
        python_path: Optional[str] = None,
        server_script_path: Optional[str] = None,
        sse_url: Optional[str] = None
    ):
        # .env에서 전송 방식 읽기
        if transport is None:
            transport = os.getenv("MCP_TRANSPORT", "stdio").lower()
        
        self.transport = transport
        
        # stdio 설정
        if self.transport == "stdio":
            # .env에서 Python 경로 읽기
            if python_path is None:
                python_path = os.getenv("MCP_PYTHON_PATH", "python3")
                print(f"🔍 DEBUG: MCP_PYTHON_PATH from env = '{python_path}'", file=sys.stderr, flush=True)
            
            # .env에서 서버 경로 읽기
            if server_script_path is None:
                server_script_path = os.getenv("MCP_SERVER_PATH", "../unified-mcp-reporter/server.py")
                print(f"🔍 DEBUG: MCP_SERVER_PATH from env = '{server_script_path}'", file=sys.stderr, flush=True)
            
            # 상대 경로를 절대 경로로 변환
            api_dir = Path(__file__).parent
            print(f"🔍 DEBUG: API directory = {api_dir}", file=sys.stderr, flush=True)
            
            # Python 경로 처리 - resolve() 대신 absolute() 사용 (심볼릭 링크 유지)
            if not os.path.isabs(python_path):
                python_path_obj = (api_dir / python_path).absolute()
                print(f"🔍 DEBUG: Python path before = '{python_path}'", file=sys.stderr, flush=True)
                print(f"🔍 DEBUG: Python path after = '{python_path_obj}'", file=sys.stderr, flush=True)
                python_path = str(python_path_obj)
            
            # 서버 경로 처리
            if not os.path.isabs(server_script_path):
                server_script_path = str((api_dir / server_script_path).absolute())
            
            self.python_path = python_path
            self.server_script_path = server_script_path
        
        # SSE 설정
        else:
            if sse_url is None:
                sse_url = os.getenv("MCP_SSE_URL", "http://localhost:8080/sse")
            self.sse_url = sse_url
        
        # Context manager 수동 관리
        self.session: Optional[ClientSession] = None
        self._client_cm = None
        self._session_cm = None
        self._read_stream = None
        self._write_stream = None
        self._connected = False
        self._tools: List[Tool] = []
    
    async def connect(self):
        """MCP 서버 연결"""
        if self._connected:
            return
        
        if self.transport == "stdio":
            await self._connect_stdio()
        else:
            await self._connect_sse()
    
    async def _connect_stdio(self):
        """stdio 전송 방식으로 연결 (anyio 호환)"""
        try:
            print(f"🔌 MCP 서버 연결 시도 (stdio)", file=sys.stderr, flush=True)
            print(f"   Python: {self.python_path}", file=sys.stderr, flush=True)
            print(f"   서버: {self.server_script_path}", file=sys.stderr, flush=True)
            
            # 파일 존재 확인
            if not os.path.exists(self.python_path):
                raise FileNotFoundError(f"Python 실행 파일을 찾을 수 없습니다: {self.python_path}")
            
            if not os.path.exists(self.server_script_path):
                raise FileNotFoundError(f"MCP 서버 파일을 찾을 수 없습니다: {self.server_script_path}")
            
            # 가상환경 경로 설정
            venv_dir = Path(self.python_path).parent.parent  # .venv/bin/python -> .venv
            
            # 환경변수 설정 (가상환경 활성화 효과)
            env = os.environ.copy()
            env["VIRTUAL_ENV"] = str(venv_dir)
            env["PATH"] = f"{venv_dir / 'bin'}:{env.get('PATH', '')}"
            
            # PYTHONPATH에 MCP 서버 디렉토리 추가
            server_dir = Path(self.server_script_path).parent
            if "PYTHONPATH" in env:
                env["PYTHONPATH"] = f"{server_dir}:{env['PYTHONPATH']}"
            else:
                env["PYTHONPATH"] = str(server_dir)
            
            print(f"🔧 가상환경: {venv_dir}", file=sys.stderr, flush=True)
            print(f"🔧 PYTHONPATH: {server_dir}", file=sys.stderr, flush=True)
            
            # stdio로 MCP 서버 실행 (가상환경의 Python + 환경변수)
            server_params = StdioServerParameters(
                command=self.python_path,
                args=[self.server_script_path],
                env=env
            )
            
            print(f"📡 서버 실행 명령: {self.python_path} {self.server_script_path}", file=sys.stderr, flush=True)
            
            # stdio_client context manager 수동 진입
            # asyncio.wait_for()로 감싸면 anyio cancel scope와 충돌!
            self._client_cm = stdio_client(server_params)
            self._read_stream, self._write_stream = await self._client_cm.__aenter__()
            
            # ClientSession context manager 수동 진입
            self._session_cm = ClientSession(self._read_stream, self._write_stream)
            self.session = await self._session_cm.__aenter__()
            
            # 초기화 (timeout 없이 직접 호출)
            print("🔄 MCP 세션 초기화 중...", file=sys.stderr, flush=True)
            await self.session.initialize()
            
            self._connected = True
            print("✅ MCP 서버 연결 성공 (stdio)", file=sys.stderr, flush=True)
            
            # 사용 가능한 Tool 목록 가져오기
            response = await self.session.list_tools()
            self._tools = response.tools
            print(f"📋 사용 가능한 Tool: {len(self._tools)}개", file=sys.stderr, flush=True)
            for tool in self._tools:
                print(f"  - {tool.name}: {tool.description[:50]}...", file=sys.stderr, flush=True)

            # Tool Registry 자동 등록 (플러그인 메타데이터 조회)
            await self._sync_tool_registry()

        except FileNotFoundError as e:
            print(f"❌ 파일을 찾을 수 없음", file=sys.stderr, flush=True)
            print(f"   에러: {e}", file=sys.stderr, flush=True)
            self._connected = False
            # 정리
            await self._cleanup()
            raise
        except Exception as e:
            print(f"❌ MCP 서버 연결 실패: {e}", file=sys.stderr, flush=True)
            print(f"   타입: {type(e).__name__}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc()
            self._connected = False
            # 정리
            await self._cleanup()
            raise
    
    async def _connect_sse(self):
        """SSE 전송 방식으로 연결"""
        try:
            from mcp.client.sse import sse_client
            
            print(f"🔌 MCP 서버 연결 시도 (SSE)", file=sys.stderr, flush=True)
            print(f"   URL: {self.sse_url}", file=sys.stderr, flush=True)
            
            # SSE 클라이언트 context manager 수동 진입
            self._client_cm = sse_client(self.sse_url)
            self._read_stream, self._write_stream = await self._client_cm.__aenter__()
            
            # ClientSession context manager 수동 진입
            self._session_cm = ClientSession(self._read_stream, self._write_stream)
            self.session = await self._session_cm.__aenter__()
            
            # 초기화
            print("🔄 MCP 세션 초기화 중...", file=sys.stderr, flush=True)
            await self.session.initialize()
            
            self._connected = True
            print("✅ MCP 서버 연결 성공 (SSE)", file=sys.stderr, flush=True)
            
            # 사용 가능한 Tool 목록 가져오기
            response = await self.session.list_tools()
            self._tools = response.tools
            print(f"📋 사용 가능한 Tool: {len(self._tools)}개", file=sys.stderr, flush=True)
            for tool in self._tools:
                print(f"  - {tool.name}: {tool.description[:50]}...", file=sys.stderr, flush=True)

            # Tool Registry 자동 등록 (플러그인 메타데이터 조회)
            await self._sync_tool_registry()

        except Exception as e:
            print(f"❌ MCP 서버 연결 실패 (SSE): {e}", file=sys.stderr, flush=True)
            print(f"   타입: {type(e).__name__}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc()
            self._connected = False
            # 정리
            await self._cleanup()
            raise
    
    async def _cleanup(self):
        """연결 정리 (내부용)"""
        try:
            if self._session_cm:
                await self._session_cm.__aexit__(None, None, None)
                self._session_cm = None
        except Exception as e:
            print(f"⚠️  세션 정리 중 에러: {e}", file=sys.stderr, flush=True)
        
        try:
            if self._client_cm:
                await self._client_cm.__aexit__(None, None, None)
                self._client_cm = None
        except Exception as e:
            print(f"⚠️  클라이언트 정리 중 에러: {e}", file=sys.stderr, flush=True)
        
        self.session = None
        self._read_stream = None
        self._write_stream = None
        self._connected = False
    
    async def _sync_tool_registry(self):
        """
        MCP 서버의 get_tool_registry Tool을 호출하여
        api/core/tool_registry에 플러그인 Tool을 자동 등록합니다.
        """
        from core.tool_registry import register_from_mcp_metadata

        try:
            result = await self.session.call_tool("get_tool_registry", {})
            import json
            text = ""
            for content in result.content:
                if hasattr(content, "text"):
                    text = content.text
                    break
            if not text:
                print("⚠️  get_tool_registry 응답이 비어있습니다", file=sys.stderr, flush=True)
                return

            payload = json.loads(text)

            # {"tools": [...]} 형식
            if isinstance(payload, dict) and "tools" in payload:
                tools_meta = payload["tools"]
            else:
                # 하위 호환성: 리스트 형식
                tools_meta = payload if isinstance(payload, list) else []

            register_from_mcp_metadata(tools_meta)
            print(f"✅ Tool Registry 자동 동기화 완료 ({len(tools_meta)}개)", file=sys.stderr, flush=True)

        except Exception as e:
            print(f"⚠️  Tool Registry 동기화 실패: {e}", file=sys.stderr, flush=True)
            print("   정적 폴백 없이 동적 등록만 사용합니다", file=sys.stderr, flush=True)

    async def disconnect(self):
        """MCP 서버 연결 종료"""
        print(f"🔌 MCP 서버 연결 종료 시작 ({self.transport})", file=sys.stderr, flush=True)
        await self._cleanup()
        print(f"✅ MCP 서버 연결 종료 완료 ({self.transport})", file=sys.stderr, flush=True)
    
    def is_connected(self) -> bool:
        """연결 상태 확인"""
        return self._connected
    
    async def call_tool(self, tool_name: str, arguments: dict) -> str:
        """
        MCP Tool 호출
        
        Args:
            tool_name: Tool 이름
            arguments: Tool 인자
        
        Returns:
            Tool 실행 결과
        """
        if not self._connected or not self.session:
            raise RuntimeError("MCP 서버에 연결되지 않았습니다")
        
        try:
            result = await self.session.call_tool(tool_name, arguments)
            
            # 결과 추출
            if result.content:
                text = result.content[0].text
                if text and text.strip():
                    print(f"[MCPClient] Tool '{tool_name}' 실행 성공, 결과 길이: {len(text)}", file=sys.stderr, flush=True)
                    return text
                else:
                    error_msg = f"Tool '{tool_name}'이 빈 응답을 반환했습니다"
                    print(f"[MCPClient] ERROR: {error_msg}", file=sys.stderr, flush=True)
                    raise RuntimeError(error_msg)
            
            error_msg = f"Tool '{tool_name}'의 응답에 content가 없습니다"
            print(f"[MCPClient] ERROR: {error_msg}", file=sys.stderr, flush=True)
            raise RuntimeError(error_msg)
        
        except RuntimeError:
            raise
        except Exception as e:
            print(f"[MCPClient] ERROR: Tool '{tool_name}' 호출 실패: {e}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc(file=sys.stderr)
            raise RuntimeError(f"Tool 호출 실패: {str(e)}")
    
    async def process_message(
        self,
        message: str,
        llm_provider: str,
        session_id: str
    ) -> AsyncIterator[str]:
        """
        사용자 메시지 처리 (스트리밍)
        
        흐름:
        1. 메시지 분석 (어떤 Tool을 사용할지 판단)
        2. 적절한 Tool 호출
        3. 결과를 스트리밍으로 반환
        
        Args:
            message: 사용자 메시지
            llm_provider: LLM Provider
            session_id: 세션 ID
        
        Yields:
            응답 청크
        """
        # TODO: 실제로는 LLM이 메시지를 분석하여 Tool을 선택
        # 지금은 간단한 키워드 매칭으로 구현
        
        message_lower = message.lower()
        
        # 키워드 기반 Tool 선택
        if "cpu" in message_lower or "사용량" in message_lower:
            # CPU 사용량 관련 Tool 호출 (예시)
            yield "📊 CPU 사용량 데이터를 수집하고 있습니다...\n\n"
            
            # 실제로는 등록된 Tool 호출
            # result = await self.call_tool("get_cpu_usage", {...})
            
            # 임시 응답
            yield "## CPU 사용량 분석 보고서\n\n"
            yield "### 주요 지표\n"
            yield "- 평균 사용률: 45%\n"
            yield "- 최대 사용률: 78%\n"
            yield "- 최소 사용률: 12%\n\n"
            
        elif "보고서" in message_lower or "레포트" in message_lower or "리포트" in message_lower:
            # 보고서 생성 Tool 호출
            yield "📝 보고서를 생성하고 있습니다...\n\n"
            
            # 파일 경로 추출 (간단한 예시)
            # 실제로는 LLM이 대화를 통해 필요한 정보 수집
            
            try:
                # generate_report Tool 호출
                result = await self.call_tool("generate_report", {
                    "source": "file",
                    "config": {"path": "data.csv"},  # 실제로는 동적으로 결정
                    "report_type": "detailed",
                    "llm_provider": llm_provider,
                    "enable_ai_insights": True,
                    "enable_visualizations": True
                })
                
                # 결과를 청크로 나눠서 반환
                for line in result.split('\n'):
                    yield line + '\n'
                    await asyncio.sleep(0.05)  # 스트리밍 효과
            
            except Exception as e:
                yield f"\n❌ 오류: {str(e)}\n"
        
        else:
            # 일반 대화
            yield f"'{message}'에 대한 응답입니다.\n\n"
            yield "다음과 같은 요청을 처리할 수 있습니다:\n"
            yield "- CPU 사용량 레포트\n"
            yield "- 데이터 분석 보고서\n"
            yield "- 매출/고객/마케팅 데이터 조회\n"
    
    async def process_intent(
        self,
        intent: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any],
        session_id: str
    ) -> AsyncIterator[str]:
        """
        의도 기반 처리 (스트리밍)
        
        Args:
            intent: 의도 (generate_report, ask_for_info 등)
            parameters: 파라미터
            context: 세션 컨텍스트
            session_id: 세션 ID
        
        Yields:
            응답 청크
        """
        try:
            # ask_for_info - 추가 정보 요청
            if intent == "ask_for_info":
                yield "추가 정보가 필요합니다.\n"
                return
            
            # confirm_filename - 파일명 확정
            elif intent == "confirm_filename":
                confirmed = parameters.get("confirmed", True)
                new_filename = parameters.get("filename")
                
                if new_filename:
                    yield f"✅ 파일명을 '{new_filename}'으로 설정했습니다.\n"
                elif confirmed:
                    suggested = context.get("suggested_filename", "report.md")
                    yield f"✅ 제안된 파일명 '{suggested}'을 사용합니다.\n"
                else:
                    yield "새로운 파일명을 입력해주세요.\n"
                return
            
            # generate_report - 보고서 생성
            elif intent == "generate_report":
                # 컨텍스트에서 llm_provider 가져오기
                llm_provider = context.get("llm_provider", "anthropic")
                
                yield f"📝 보고서를 생성하고 있습니다... (사용 모델: {llm_provider})\n\n"
                
                # 파라미터 준비 (파일 경로 로직 제거, 데이터 기반으로만 처리)
                # 기타 파라미터 (llm_provider는 컨텍스트에서 가져온 값 사용)
                report_type = parameters.get("report_type", context.get("report_type", "detailed"))
                template_id = parameters.get("template_id", context.get("template_id", "default"))
                
                # MCP Tool 호출 - llm_provider 전달
                # 데이터는 parameters에 이미 포함되어 있어야 함
                tool_args = {
                    "data": parameters.get("data", ""),
                    "title": parameters.get("title", context.get("topic", "데이터 분석")),
                    "report_type": report_type,
                    "llm_provider": llm_provider,  # 컨텍스트에서 가져온 provider 사용
                    "template_id": template_id
                }
                
                result = await self.call_tool("generate_report", tool_args)
                
                # 결과를 청크로 나눠서 반환
                for line in result.split('\n'):
                    yield line + '\n'
                    await asyncio.sleep(0.02)
                
                return
            
            # 기타 Tool 직접 호출
            else:
                # 컨텍스트에서 llm_provider 가져오기
                llm_provider = context.get("llm_provider", "anthropic")
                
                yield f"🔧 {intent} 실행 중... (사용 모델: {llm_provider})\n\n"
                
                # 컨텍스트에서 추가 파라미터 병합 (llm_provider 포함)
                merged_params = {**context, **parameters}
                
                try:
                    result = await self.call_tool(intent, merged_params)
                    
                    # 결과를 청크로 나눠서 반환
                    for line in result.split('\n'):
                        yield line + '\n'
                        await asyncio.sleep(0.02)
                
                except Exception as e:
                    yield f"❌ Tool 호출 실패: {str(e)}\n"
                    yield f"사용 가능한 Tool 목록을 확인하세요.\n"
        
        except Exception as e:
            yield f"\n❌ 오류: {str(e)}\n"
    
    async def process_intent_sync(
        self,
        intent: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any],
        session_id: str
    ) -> str:
        """
        의도 기반 처리 (동기)
        
        Args:
            intent: 의도
            parameters: 파라미터
            context: 세션 컨텍스트
            session_id: 세션 ID
        
        Returns:
            전체 응답
        """
        result = []
        async for chunk in self.process_intent(intent, parameters, context, session_id):
            result.append(chunk)
        return ''.join(result)
