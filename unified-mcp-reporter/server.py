#!/usr/bin/env python3
"""
Unified MCP Reporter Server
플러그인 기반 통합 MCP 서버 + 멀티 AI 모델 지원
stdio 및 SSE(HTTP) 전송 방식 모두 지원
"""
import asyncio
import anyio
import sys
import os
from mcp.server import Server
from mcp.types import Tool, TextContent
from mcp.server.stdio import stdio_server

from core.loader import PluginLoader
from core.registry import registry
from core.llm_loader import LLMLoader


# MCP 서버 생성
app = Server("unified-mcp-reporter")

# 내장 Tool 레지스트리 (플러그인 시스템 외부)
builtin_tools = {}
reporter_instance = None


def log(msg: str, transport: str = "stdio"):
    """
    전송 방식에 따라 적절한 로그 출력
    
    Args:
        msg: 로그 메시지
        transport: 전송 방식 (stdio, sse)
    """
    if transport == "stdio":
        # stdio: stdout은 MCP 프로토콜 전용이므로 stderr로 출력
        print(msg, file=sys.stderr, flush=True)
    else:
        # sse/http: 일반 stdout 사용 가능
        print(msg, flush=True)


async def initialize_server(transport: str = "stdio"):
    """
    서버 초기화 (플러그인 및 LLM Provider 로드)
    
    Args:
        transport: 전송 방식 (stdio, sse)
    """
    # 전송 방식을 core 모듈에 전파
    import core.loader
    import core.registry
    import core.llm_loader
    import core.llm_registry
    
    core.loader._transport = transport
    core.registry._transport = transport
    core.llm_loader._transport = transport
    core.llm_registry._transport = transport
    
    log("=" * 60, transport)
    log("🚀 Unified MCP Reporter 서버 시작", transport)
    log(f"📡 전송 방식: {transport.upper()}", transport)
    log("=" * 60, transport)
    log("", transport)
    
    try:
        # LLM Provider 자동 로드
        log("🔍 LLM Provider 로드 중...", transport)
        LLMLoader.load_providers()
        log("✅ LLM Provider 로드 완료", transport)
        log("", transport)
        
        # 핵심 Reporter 로드 (core에서)
        log("🔍 핵심 Reporter 로드 중...", transport)
        try:
            from core.reporter import Reporter, REPORTER_TOOLS
            global reporter_instance, builtin_tools
            
            reporter_instance = Reporter()
            
            # builtin_tools에 등록
            builtin_tools["list_templates"] = {
                "handler": reporter_instance.list_templates_handler,
                "schema": REPORTER_TOOLS["list_templates"]
            }
            builtin_tools["generate_report"] = {
                "handler": reporter_instance.generate_report_handler,
                "schema": REPORTER_TOOLS["generate_report"]
            }
            
            log("✅ 핵심 Reporter 로드 완료", transport)
        except Exception as e:
            log(f"❌ 핵심 Reporter 로드 실패: {e}", transport)
            import traceback
            log(traceback.format_exc(), transport)
        log("", transport)
        
        # Export Tool 로드
        log("🔍 Export Tool 로드 중...", transport)
        try:
            from exporters.export_tool import export_report, EXPORT_TOOL_SCHEMA
            
            # builtin_tools에 등록
            builtin_tools["export_report"] = {
                "handler": export_report,
                "schema": EXPORT_TOOL_SCHEMA
            }
            
            log("✅ Export Tool 로드 완료", transport)
        except Exception as e:
            log(f"❌ Export Tool 로드 실패: {e}", transport)
            import traceback
            log(traceback.format_exc(), transport)
        log("", transport)
        
        # 플러그인 자동 로드
        log("🔍 플러그인 로드 중...", transport)
        PluginLoader.load_plugins_from_directory("plugins")
        log("✅ 플러그인 로드 완료", transport)
        log("", transport)
        
        # 플러그인 초기화
        log("🔄 플러그인 초기화 중...", transport)
        await registry.initialize_all()
        log("✅ 플러그인 초기화 완료", transport)
        log("", transport)
        
        # generate_image 내장 Tool 등록
        log("🔍 generate_image Tool 로드 중...", transport)
        try:
            from core.image_manager import ImageManager
            
            image_manager_instance = ImageManager()
            
            async def generate_image_handler(arguments: dict) -> str:
                """이미지 프롬프트를 받아 DALL-E로 이미지 생성 후 URL 반환"""
                import json
                
                prompt = arguments.get("prompt")
                if not prompt:
                    return json.dumps({"error": "prompt는 필수 파라미터입니다", "url": None}, ensure_ascii=False)
                
                section = arguments.get("section")
                result = await image_manager_instance.generate_image_for_tool(prompt=prompt, section=section)
                return json.dumps(result, ensure_ascii=False)
            
            builtin_tools["generate_image"] = {
                "handler": generate_image_handler,
                "schema": {
                    "name": "generate_image",
                    "description": "이미지 프롬프트를 받아 DALL-E로 이미지를 생성하고 URL을 반환합니다.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "prompt": {
                                "type": "string",
                                "description": "이미지 생성 프롬프트 (영어)"
                            },
                            "section": {
                                "type": "string",
                                "description": "대상 섹션명 (선택)"
                            }
                        },
                        "required": ["prompt"]
                    }
                }
            }
            
            log("✅ generate_image Tool 로드 완료", transport)
        except Exception as e:
            log(f"❌ generate_image Tool 로드 실패: {e}", transport)
            import traceback
            log(traceback.format_exc(), transport)
        log("", transport)
        
        # get_tool_registry 내장 Tool 등록 (API 서버의 Tool Registry 자동 등록용)
        async def get_tool_registry_handler(arguments: dict) -> str:
            """플러그인 Tool 메타데이터 반환"""
            import json
            result = {
                "tools": registry.get_tool_metadata(),
            }
            return json.dumps(result, ensure_ascii=False)

        builtin_tools["get_tool_registry"] = {
            "handler": get_tool_registry_handler,
            "schema": {
                "name": "get_tool_registry",
                "description": "등록된 플러그인 Tool의 메타데이터(이름, 설명) 목록을 반환합니다.",
                "inputSchema": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        }
        log("✅ get_tool_registry 내장 Tool 등록 완료", transport)
        log("", transport)
        
        # 등록된 플러그인 정보 출력
        log("📋 등록된 플러그인:", transport)
        for plugin_info in registry.list_plugins():
            log(f"  • {plugin_info['name']}", transport)
            for tool_name in plugin_info['tools']:
                log(f"    - {tool_name}", transport)
        log("", transport)
        
        log(f"✅ 총 {len(registry.get_all_tools())}개 Tool 사용 가능", transport)
        log("=" * 60, transport)
        log("🎉 서버 초기화 완료 - 준비됨", transport)
        log("=" * 60, transport)
        log("", transport)
        
    except Exception as e:
        log(f"❌ 서버 초기화 중 치명적 오류: {e}", transport)
        import traceback
        log(traceback.format_exc(), transport)
        raise


@app.list_tools()
async def list_tools() -> list[Tool]:
    """
    사용 가능한 도구 목록 반환
    내장 Tool + 플러그인 Tool
    """
    tools = []
    
    # 디버깅: builtin_tools 상태 확인
    print(f"[DEBUG] list_tools() 호출됨", file=sys.stderr, flush=True)
    print(f"[DEBUG] builtin_tools 개수: {len(builtin_tools)}", file=sys.stderr, flush=True)
    print(f"[DEBUG] builtin_tools 키: {list(builtin_tools.keys())}", file=sys.stderr, flush=True)
    
    # 내장 Tool 추가
    for tool_name, tool_info in builtin_tools.items():
        schema = tool_info["schema"]
        tool = Tool(
            name=schema["name"],
            description=schema["description"],
            inputSchema=schema["inputSchema"]
        )
        tools.append(tool)
        print(f"[DEBUG] 내장 Tool 추가: {tool.name}", file=sys.stderr, flush=True)
    
    # 플러그인 Tool 추가
    for tool_def in registry.get_all_tools():
        tool = Tool(
            name=tool_def.name,
            description=tool_def.description,
            inputSchema=tool_def.input_schema
        )
        tools.append(tool)
        print(f"[DEBUG] 플러그인 Tool 추가: {tool.name}", file=sys.stderr, flush=True)
    
    print(f"[DEBUG] 총 반환 Tool 개수: {len(tools)}", file=sys.stderr, flush=True)
    
    return tools


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """
    도구 실행
    내장 Tool 우선 조회 → 플러그인 Tool 조회
    """
    print(f"[DEBUG] call_tool() 호출: name={name}", file=sys.stderr, flush=True)
    
    # 1. 내장 Tool 처리
    if name in builtin_tools:
        print(f"[DEBUG] 내장 Tool '{name}' 실행", file=sys.stderr, flush=True)
        try:
            handler = builtin_tools[name]["handler"]
            result = await handler(arguments)
            
            print(f"[DEBUG] Tool '{name}' 실행 성공, 결과 길이: {len(result)}", file=sys.stderr, flush=True)
            
            return [
                TextContent(
                    type="text",
                    text=result
                )
            ]
        except Exception as e:
            print(f"[DEBUG] Tool '{name}' 실행 실패: {e}", file=sys.stderr, flush=True)
            import traceback
            traceback.print_exc(file=sys.stderr)
            
            return [
                TextContent(
                    type="text",
                    text=f"❌ {name} 실행 중 오류 발생: {str(e)}"
                )
            ]
    
    # 2. 플러그인 Tool 처리
    tool_def = registry.get_tool(name)
    
    if not tool_def:
        print(f"[DEBUG] Tool '{name}' 찾을 수 없음", file=sys.stderr, flush=True)
        return [
            TextContent(
                type="text",
                text=f"❌ 알 수 없는 도구: {name}"
            )
        ]
    
    try:
        # Tool의 handler 실행
        result = await tool_def.handler(arguments)
        
        return [
            TextContent(
                type="text",
                text=result
            )
        ]
    
    except Exception as e:
        print(f"[DEBUG] Tool '{name}' 실행 실패: {e}", file=sys.stderr, flush=True)
        import traceback
        traceback.print_exc(file=sys.stderr)
        
        return [
            TextContent(
                type="text",
                text=f"❌ 도구 실행 중 오류 발생: {str(e)}"
            )
        ]


async def run_stdio():
    """stdio 전송 방식으로 서버 실행"""
    try:
        async with stdio_server() as (read_stream, write_stream):
            await initialize_server(transport="stdio")
            
            await app.run(
                read_stream,
                write_stream,
                app.create_initialization_options()
            )
    except anyio.ClosedResourceError:
        print("⚠️  stdio 스트림이 닫혔습니다 (정상 종료)", file=sys.stderr, flush=True)
    except anyio.BrokenResourceError:
        print("⚠️  stdio 스트림이 끊어졌습니다 (정상 종료)", file=sys.stderr, flush=True)
    finally:
        await registry.cleanup_all()


async def run_sse(host: str = "0.0.0.0", port: int = 8080):
    """
    SSE(Server-Sent Events) 전송 방식으로 서버 실행
    
    Args:
        host: 호스트 주소
        port: 포트 번호
    """
    from mcp.server.sse import SseServerTransport
    from starlette.applications import Starlette
    from starlette.routing import Route
    
    await initialize_server(transport="sse")
    
    # SSE 엔드포인트 생성
    sse = SseServerTransport("/messages")
    
    async def handle_sse(request):
        async with sse.connect_sse(
            request.scope,
            request.receive,
            request._send,
        ) as streams:
            await app.run(
                streams[0],
                streams[1],
                app.create_initialization_options(),
            )
    
    async def handle_messages(request):
        await sse.handle_post_message(request.scope, request.receive, request._send)
    
    # Starlette 앱 생성
    starlette_app = Starlette(
        routes=[
            Route("/sse", endpoint=handle_sse),
            Route("/messages", endpoint=handle_messages, methods=["POST"]),
        ]
    )
    
    # Uvicorn으로 실행
    import uvicorn
    
    log(f"🌐 SSE 서버 시작: http://{host}:{port}", "sse")
    log(f"   SSE 엔드포인트: http://{host}:{port}/sse", "sse")
    log(f"   메시지 엔드포인트: http://{host}:{port}/messages", "sse")
    
    try:
        config = uvicorn.Config(
            starlette_app,
            host=host,
            port=port,
            log_level="info"
        )
        server = uvicorn.Server(config)
        await server.serve()
    finally:
        await registry.cleanup_all()


async def main():
    """
    서버 실행 (환경변수로 전송 방식 선택)
    
    환경변수:
        MCP_TRANSPORT: stdio (기본값) 또는 sse
        MCP_HOST: SSE 모드일 때 호스트 (기본값: 0.0.0.0)
        MCP_PORT: SSE 모드일 때 포트 (기본값: 8080)
    """
    transport = os.getenv("MCP_TRANSPORT", "stdio").lower()
    
    if transport == "sse":
        host = os.getenv("MCP_HOST", "0.0.0.0")
        port = int(os.getenv("MCP_PORT", "8080"))
        await run_sse(host, port)
    else:
        await run_stdio()


if __name__ == "__main__":
    asyncio.run(main())
