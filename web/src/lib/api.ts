/**
 * API 통신 유틸리티
 * MCP 서버와 통신하기 위한 API 클라이언트
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const WS_BASE_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000'

export interface Session {
  session_id: string
}

// 모듈 레벨 싱글톤: 세션 생성 Promise
let sessionPromise: Promise<Session> | null = null
let currentSessionId: string | null = null

/**
 * 세션을 싱글톤으로 관리 (StrictMode 대응)
 * 여러 번 호출해도 세션은 단 1개만 생성됨
 */
export async function getOrCreateSession(llmProvider: string = 'claude'): Promise<Session> {
  // 이미 생성된 세션이 있으면 재사용
  if (sessionPromise) {
    console.log('기존 세션 재사용')
    return sessionPromise
  }
  
  console.log('새 세션 생성 시작')
  sessionPromise = createSession(llmProvider)
    .then(session => {
      currentSessionId = session.session_id
      console.log('세션 생성 완료:', session.session_id)
      return session
    })
    .catch(err => {
      // 실패 시 초기화하여 재시도 가능하게
      console.error('세션 생성 실패:', err)
      sessionPromise = null
      currentSessionId = null
      throw err
    })
  
  return sessionPromise
}

/**
 * 현재 세션 ID 가져오기
 */
export function getCurrentSessionId(): string | null {
  return currentSessionId
}

/**
 * 세션 초기화 (테스트용)
 */
export function resetSession(): void {
  sessionPromise = null
  currentSessionId = null
}

/**
 * 세션 생성
 */
export async function createSession(llmProvider: string = 'claude'): Promise<Session> {
  // Provider 이름 매핑 (claude → anthropic)
  const providerMap: Record<string, string> = {
    'claude': 'anthropic',
    'gpt': 'openai',
    'gemini': 'gemini'
  }
  
  const response = await fetch(`${API_BASE_URL}/api/sessions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      llm_provider: providerMap[llmProvider] || 'anthropic'
    })
  })
  
  if (!response.ok) {
    throw new Error('세션 생성 실패')
  }
  
  return response.json()
}

/**
 * 세션 삭제
 */
export async function deleteSession(sessionId: string): Promise<void> {
  await fetch(`${API_BASE_URL}/api/sessions/${sessionId}`, {
    method: 'DELETE',
  })
}

/**
 * WebSocket 연결 (모듈 레벨 싱글톤)
 */
let wsInstance: WebSocket | null = null

export function connectWebSocket(sessionId: string): WebSocket {
  // 이미 연결되어 있거나 연결 중이면 기존 인스턴스 반환
  if (wsInstance) {
    const state = wsInstance.readyState
    if (state === WebSocket.OPEN || state === WebSocket.CONNECTING) {
      console.log('기존 WebSocket 연결 재사용')
      return wsInstance
    }
  }
  
  console.log('새 WebSocket 연결 생성:', sessionId)
  wsInstance = new WebSocket(`${WS_BASE_URL}/ws/chat/${sessionId}`)
  
  // 연결 종료 시 인스턴스 초기화
  const originalOnClose = wsInstance.onclose
  wsInstance.onclose = (event) => {
    console.log('WebSocket 연결 종료')
    wsInstance = null
    if (originalOnClose) {
      originalOnClose.call(wsInstance, event)
    }
  }
  
  return wsInstance
}

/**
 * WebSocket 연결 해제
 */
export function disconnectWebSocket(): void {
  if (wsInstance) {
    console.log('WebSocket 연결 해제')
    wsInstance.close(1000, 'Client disconnect')
    wsInstance = null
  }
}
