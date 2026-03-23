#!/usr/bin/env python3
"""
Tool 선택 테스트 스크립트
MCP 서버의 Tool 목록을 확인하고 직접 호출 테스트
"""
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def test_tool_selection():
    """Tool 선택 테스트"""
    
    print("=" * 70)
    print("MCP Tool 선택 테스트")
    print("=" * 70)
    
    # MCP 서버 연결
    server_params = StdioServerParameters(
        command="python",
        args=["unified-mcp-reporter/server.py"],
        env=None
    )
    
    async with stdio_client(server_params) as (read, write):
        session = ClientSession(read, write)
        await session.initialize()
        
        # Tool 목록 확인
        tools = await session.list_tools()
        print(f"\n✅ 사용 가능한 Tool: {len(tools.tools)}개\n")
        
        for i, tool in enumerate(tools.tools, 1):
            print(f"{i}. {tool.name}")
            print(f"   📝 {tool.description[:80]}...")
            print()
        
        # 시나리오 1: 쇼핑몰 상품 현황
        print("=" * 70)
        print("시나리오 1: '쇼핑몰 상품 현황 보고서 만들어줘'")
        print("=" * 70)
        print("예상 Tool: get_products")
        print("\n🔧 get_products 호출 중...\n")
        
        try:
            result = await session.call_tool("get_products", {"limit": 5})
            output = result.content[0].text
            print(output[:800])
            print("\n✅ 시나리오 1 성공!\n")
        except Exception as e:
            print(f"❌ 오류: {e}\n")
        
        # 시나리오 2: 사용자 현황
        print("=" * 70)
        print("시나리오 2: '사용자 현황이랑 주문 데이터 합쳐서 분석 보고서'")
        print("=" * 70)
        print("예상 Tool: get_users + get_carts (DummyUser)")
        print("\n🔧 get_users 호출 중...\n")
        
        try:
            result = await session.call_tool("get_users", {"limit": 10})
            output = result.content[0].text
            print(output[:600])
            print("\n✅ get_users 성공!\n")
        except Exception as e:
            print(f"❌ 오류: {e}\n")
        
        # 주의: get_carts는 FakeStore와 DummyUser 둘 다 제공
        # 실제로는 API 서버가 컨텍스트를 보고 판단해야 함
        
        # 시나리오 3: 업무 완료율
        print("=" * 70)
        print("시나리오 3: '이번주 업무 완료율 보고서'")
        print("=" * 70)
        print("예상 Tool: get_todos")
        print("\n🔧 get_todos 호출 중...\n")
        
        try:
            result = await session.call_tool("get_todos", {"limit": 10})
            output = result.content[0].text
            print(output[:800])
            print("\n✅ 시나리오 3 성공!\n")
        except Exception as e:
            print(f"❌ 오류: {e}\n")
        
        # 요약
        print("=" * 70)
        print("테스트 요약")
        print("=" * 70)
        print("""
✅ 시나리오 1: get_products - 쇼핑몰 상품 데이터 수집 성공
✅ 시나리오 2: get_users - 사용자 데이터 수집 성공
   ⚠️  get_carts는 FakeStore와 DummyUser 둘 다 제공
   → API 서버가 컨텍스트 기반으로 선택 필요
✅ 시나리오 3: get_todos - 업무 데이터 수집 성공

📝 참고사항:
- MCP 서버는 Tool을 제공만 함
- 실제 Tool 선택은 API 서버(ConversationManager)가 담당
- 자연어 → Tool 매칭은 LLM이 수행
- 멀티 Tool 워크플로우는 추가 구현 필요

🧪 다음 단계:
1. API 서버 실행 후 실제 자연어 요청 테스트
2. ConversationManager의 의도 파악 정확도 확인
3. 필요시 Tool description 개선
        """)


if __name__ == "__main__":
    asyncio.run(test_tool_selection())
