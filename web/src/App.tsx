import { useEffect, useState } from 'react'
import { ThreePanelLayout } from './components/layout/ThreePanelLayout'
import { useChatStore } from './stores/chatStore'
import { useWebSocket } from './hooks/useWebSocket'
import { getOrCreateSession, getCurrentSessionId } from './lib/api'

function App() {
  const { sessionId, setSessionId, addMessage, llmProvider } = useChatStore()
  const { sendMessage, connectionError } = useWebSocket(sessionId)
  const [isCreatingSession, setIsCreatingSession] = useState(false)

  useEffect(() => {
    setIsCreatingSession(true)

    getOrCreateSession(llmProvider)
      .then((session) => {
        console.log('세션 준비 완료:', session.session_id)
        setSessionId(session.session_id)
        setIsCreatingSession(false)
      })
      .catch((error) => {
        console.error('세션 생성 실패:', error)
        setIsCreatingSession(false)
        addMessage({
          role: 'error',
          content: '❌ 세션 생성에 실패했습니다. API 서버가 실행 중인지 확인하고 페이지를 새로고침해주세요.',
        })
      })

    return () => {
      console.log('App cleanup - WebSocket 정리')
      const currentId = getCurrentSessionId()
      if (currentId && !document.hidden) {
        console.log('개발 모드 재마운트 - 세션 유지')
      }
    }
  }, [setSessionId, addMessage, llmProvider])

  const handleSendMessage = (message: string, provider: string) => {
    sendMessage(message, provider)
  }

  return (
    <ThreePanelLayout
      onSendMessage={handleSendMessage}
      isCreatingSession={isCreatingSession}
      connectionError={connectionError}
    />
  )
}

export default App
