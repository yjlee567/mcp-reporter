import { useState, useRef, useEffect } from 'react'
import { useChatStore } from '../../stores/chatStore'
import { ModelSelector } from '../common/ModelSelector'
import { MessageRenderer } from '../messages/MessageRenderer'

interface ChatPanelProps {
  onSendMessage: (message: string, llmProvider: string) => void
  isCreatingSession?: boolean
  connectionError?: string | null
  /** 외부에서 입력창에 텍스트를 주입할 때 사용 */
  injectedInput?: string
  onInjectedInputConsumed?: () => void
}

export function ChatPanel({
  onSendMessage,
  isCreatingSession,
  connectionError,
  injectedInput,
  onInjectedInputConsumed,
}: ChatPanelProps) {
  const [input, setInput] = useState('')
  const [isComposing, setIsComposing] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const { messages, isTyping, isLoading, isConnected, llmProvider, setLlmProvider } = useChatStore()

  // 메시지 추가 시 스크롤
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // 외부 입력 주입 처리
  useEffect(() => {
    if (injectedInput) {
      setInput(injectedInput)
      onInjectedInputConsumed?.()
    }
  }, [injectedInput, onInjectedInputConsumed])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || isLoading) return

    useChatStore.getState().addMessage({
      role: 'user',
      content: input,
    })
    onSendMessage(input, llmProvider)
    setInput('')
  }

  const handleOptionClick = (option: string, messageId: string) => {
    const message = messages.find(m => m.id === messageId)
    if (message?.selectedOption) return

    useChatStore.getState().markMessageAsSelected(messageId, option)
    useChatStore.getState().addMessage({ role: 'user', content: option })
    onSendMessage(option, llmProvider)
  }

  const handleDownload = async (reportId: string, filename: string, format?: string) => {
    const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
    try {
      const filenameBase = filename.includes('.') ? filename.split('.')[0] : filename
      let url = `${API_URL}/api/report/${reportId}/download?filename=${encodeURIComponent(filenameBase)}`
      if (format) url += `&format=${format}`

      const response = await fetch(url)
      if (!response.ok) { alert('다운로드에 실패했습니다'); return }

      const blob = await response.blob()
      const downloadUrl = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = downloadUrl

      const contentDisposition = response.headers.get('Content-Disposition')
      let downloadFilename = filename
      if (contentDisposition) {
        const match = contentDisposition.match(/filename\*?=['"]?(?:UTF-\d['"]*)?([^;\r\n"']*)['"]?;?/)
        if (match?.[1]) downloadFilename = decodeURIComponent(match[1])
      }

      a.download = downloadFilename
      a.click()
      URL.revokeObjectURL(downloadUrl)
    } catch (error) {
      console.error('다운로드 오류:', error)
      alert('다운로드 중 오류가 발생했습니다')
    }
  }

  const handleSendFromChild = (message: string) => {
    useChatStore.getState().addMessage({ role: 'user', content: message })
    onSendMessage(message, llmProvider)
  }

  return (
    <div className="flex flex-col h-full bg-gray-50">
      {/* 헤더 */}
      <div className="bg-white border-b px-6 py-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-800">MCP Reporter</h1>
            <p className="text-sm text-gray-600">AI 기반 데이터 분석 보고서 생성</p>
          </div>
          <div className="flex items-center space-x-2">
            <div className={`w-2 h-2 rounded-full ${
              isCreatingSession
                ? 'bg-yellow-500 animate-pulse'
                : isConnected
                ? 'bg-green-500'
                : 'bg-red-500'
            }`} />
            <span className="text-sm text-gray-600">
              {isCreatingSession ? '세션 생성 중...' : isConnected ? '연결됨' : '연결 끊김'}
            </span>
          </div>
        </div>
      </div>

      {/* 메시지 영역 */}
      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        {messages.map((message) => (
          <MessageRenderer
            key={message.id}
            message={message}
            onOptionClick={handleOptionClick}
            onDownload={handleDownload}
            onSendMessage={handleSendFromChild}
          />
        ))}

        {/* 로딩 애니메이션 */}
        {isLoading && (
          <div className="flex justify-start">
            <div className="bg-white border rounded-lg px-4 py-3 shadow-sm">
              <div className="flex space-x-2">
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }} />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }} />
              </div>
            </div>
          </div>
        )}

        {isTyping && !isLoading && (
          <div className="flex justify-start">
            <div className="bg-white border rounded-lg px-4 py-3">
              <div className="flex space-x-2">
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }} />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }} />
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* 입력 영역 */}
      <div className="bg-white border-t px-6 py-4">
        <form onSubmit={handleSubmit} className="space-y-3">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onCompositionStart={() => setIsComposing(true)}
            onCompositionEnd={() => setIsComposing(false)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !isComposing) {
                e.preventDefault()
                handleSubmit(e)
              }
            }}
            placeholder="메시지를 입력하세요... (예: 쇼핑몰 상품 현황 보고서 만들어줘)"
            className="w-full px-4 py-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none disabled:bg-gray-100 disabled:cursor-not-allowed"
            rows={3}
            disabled={!isConnected}
          />
          <div className="flex items-center justify-end space-x-2">
            <ModelSelector value={llmProvider} onChange={(v) => setLlmProvider(v as typeof llmProvider)} />
            <button
              type="submit"
              disabled={!isConnected || !input.trim() || isCreatingSession || isLoading}
              className="px-5 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition disabled:bg-gray-300 disabled:cursor-not-allowed flex items-center space-x-1"
            >
              <span>{isLoading ? '전송 중...' : '전송'}</span>
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 10l7-7m0 0l7 7m-7-7v18" />
              </svg>
            </button>
          </div>
        </form>

        {isCreatingSession && (
          <p className="text-sm text-yellow-600 mt-2">⏳ 서버에 연결 중입니다...</p>
        )}
        {connectionError && (
          <p className="text-sm text-red-600 mt-2">❌ {connectionError}</p>
        )}
        {!isConnected && !isCreatingSession && !connectionError && (
          <p className="text-sm text-red-600 mt-2">❌ 서버에 연결되지 않았습니다. API 서버를 확인해주세요.</p>
        )}
      </div>
    </div>
  )
}
