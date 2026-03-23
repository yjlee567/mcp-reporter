import { useState, useCallback } from 'react'
import { SourcePanel } from '../panels/SourcePanel'
import { ChatPanel } from '../panels/ChatPanel'
import { ReportPanel } from '../panels/ReportPanel'

interface ThreePanelLayoutProps {
  onSendMessage: (message: string, llmProvider: string) => void
  isCreatingSession?: boolean
  connectionError?: string | null
}

export function ThreePanelLayout({
  onSendMessage,
  isCreatingSession,
  connectionError,
}: ThreePanelLayoutProps) {
  const [injectedInput, setInjectedInput] = useState<string | undefined>(undefined)

  const handleSourceClick = useCallback((toolName: string) => {
    // 소스 클릭 시 채팅 입력창에 Tool 이름 기반 텍스트 주입
    setInjectedInput(`${toolName} 데이터로 보고서 만들어줘`)
  }, [])

  const handleInjectedInputConsumed = useCallback(() => {
    setInjectedInput(undefined)
  }, [])

  return (
    <div className="flex h-screen bg-gray-100">
      {/* 왼쪽 패널 - 소스 */}
      <div className="w-[240px] shrink-0">
        <SourcePanel onSourceClick={handleSourceClick} />
      </div>

      {/* 가운데 패널 - 채팅 */}
      <div className="flex-1 min-w-0">
        <ChatPanel
          onSendMessage={onSendMessage}
          isCreatingSession={isCreatingSession}
          connectionError={connectionError}
          injectedInput={injectedInput}
          onInjectedInputConsumed={handleInjectedInputConsumed}
        />
      </div>

      {/* 오른쪽 패널 - 보고서 */}
      <div className="w-[280px] shrink-0">
        <ReportPanel />
      </div>
    </div>
  )
}
