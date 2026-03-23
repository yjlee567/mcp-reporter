import { useState, useRef, useEffect } from 'react'
import { useChatStore } from '../stores/chatStore'
import ReactMarkdown from 'react-markdown'

// 모델 선택 드롭다운 컴포넌트
interface ModelSelectorProps {
  value: string
  onChange: (value: string) => void
}

function ModelSelector({ value, onChange }: ModelSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)
  
  const models = [
    { id: 'claude', name: 'Claude', provider: 'anthropic' },
    { id: 'gpt', name: 'GPT', provider: 'openai' },
    { id: 'gemini', name: 'Gemini', provider: 'gemini' },
  ]
  
  const selectedModel = models.find(m => m.id === value) || models[0]
  
  // 외부 클릭 감지
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside)
    }
    
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [isOpen])
  
  return (
    <div className="relative" ref={dropdownRef}>
      {/* 드롭다운 옵션 (위로 펼쳐짐) */}
      {isOpen && (
        <div className="absolute bottom-full mb-1 right-0 bg-white border border-gray-300 rounded-lg shadow-lg py-1 min-w-[140px] z-10">
          {models.map((model) => (
            <button
              key={model.id}
              onClick={() => {
                onChange(model.id)
                setIsOpen(false)
              }}
              className={`w-full px-3 py-2 text-left text-sm hover:bg-gray-100 transition ${
                value === model.id ? 'bg-blue-50 text-blue-700 font-medium' : 'text-gray-700'
              }`}
            >
              {model.name}
              {value === model.id && <span className="ml-2">✓</span>}
            </button>
          ))}
        </div>
      )}
      
      {/* 선택 버튼 */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center space-x-1 px-3 py-1.5 text-sm text-gray-700 bg-transparent border border-gray-300 rounded-md hover:bg-gray-50 transition"
      >
        <span>{selectedModel.name}</span>
        <svg 
          className={`w-4 h-4 transition-transform ${isOpen ? 'rotate-180' : ''}`}
          fill="none" 
          stroke="currentColor" 
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>
    </div>
  )
}

interface ChatWindowProps {
  onSendMessage: (message: string, llmProvider: string) => void
  isCreatingSession?: boolean
  connectionError?: string | null
}

// 파일 준비 완료 UI 컴포넌트
interface FileReadyUIProps {
  reportId: string
  suggestedFilename: string
  format: string
  content: string
  onDownload: (reportId: string, filename: string, format?: string) => void
  onRename: (newFilename: string) => void
}

function FileReadyUI({ reportId, suggestedFilename, format, content, onDownload, onRename }: FileReadyUIProps) {
  // 확장자 제거 (suggestedFilename에 확장자가 포함되어 있을 수 있음)
  const filenameWithoutExt = suggestedFilename.includes('.') 
    ? suggestedFilename.split('.')[0] 
    : suggestedFilename
  
  const [filename, setFilename] = useState(filenameWithoutExt)
  
  // suggestedFilename이 변경되면 입력창 값 자동 업데이트
  useEffect(() => {
    const newFilename = suggestedFilename.includes('.') 
      ? suggestedFilename.split('.')[0] 
      : suggestedFilename
    setFilename(newFilename)
  }, [suggestedFilename])
  
  const handleRename = () => {
    const trimmedFilename = filename.trim()
    if (trimmedFilename && trimmedFilename !== filenameWithoutExt) {
      onRename(trimmedFilename)
    }
  }
  
  const handleDownloadClick = () => {
    // 현재 입력창의 파일명으로 다운로드
    onDownload(reportId, filename.trim(), format)
  }
  
  return (
    <div className="space-y-4">
      {/* 헤더 */}
      <div className="text-center pb-3 border-b border-blue-200">
        <div className="text-4xl mb-2">📄</div>
        <p className="text-sm text-gray-700 font-medium">{content}</p>
      </div>
      
      {/* 파일명 입력창 */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          파일명:
        </label>
        <input
          type="text"
          value={filename}
          onChange={(e) => setFilename(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              handleRename()
            }
          }}
          className="w-full px-4 py-2 border-2 border-gray-300 rounded-lg focus:outline-none focus:border-blue-500 text-sm"
          placeholder="파일명을 입력하세요 (확장자 제외)"
        />
        <p className="text-xs text-gray-500 mt-1">
          다운로드 파일명: <span className="font-mono font-semibold">{filename}.{format}</span>
        </p>
      </div>
      
      {/* 버튼 */}
      <div className="flex gap-2">
        <button
          onClick={handleDownloadClick}
          className="flex-1 px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
        >
          <span>⬇️</span>
          <span>다운로드</span>
        </button>
        
        <button
          onClick={handleRename}
          disabled={!filename.trim() || filename.trim() === filenameWithoutExt}
          className="px-4 py-3 bg-green-600 text-white rounded-lg hover:bg-green-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm disabled:bg-gray-300 disabled:cursor-not-allowed"
        >
          <span>✏️</span>
          <span>파일명 변경</span>
        </button>
      </div>
    </div>
  )
}

// 템플릿 커스터마이징 UI 컴포넌트
interface TemplateCustomizeUIProps {
  content: string
  sections: Array<{ id: string; name: string; number: string }>
  onSubmit: (selectedSections: string[]) => void
  isDisabled?: boolean
}

function TemplateCustomizeUI({ content, sections, onSubmit, isDisabled = false }: TemplateCustomizeUIProps) {
  const [selectedSections, setSelectedSections] = useState<string[]>([])
  
  const toggleSection = (sectionId: string) => {
    if (isDisabled) return
    
    setSelectedSections(prev => 
      prev.includes(sectionId)
        ? prev.filter(id => id !== sectionId)
        : [...prev, sectionId]
    )
  }
  
  const handleSubmit = () => {
    if (isDisabled) return
    
    if (selectedSections.length === 0) {
      alert('최소 1개 이상의 섹션을 선택해주세요')
      return
    }
    onSubmit(selectedSections)
  }
  
  return (
    <div className="space-y-4">
      <div className="text-center pb-3 border-b border-blue-200">
        <div className="text-2xl mb-2">🎨</div>
        <p className="text-sm text-gray-700 font-medium">{content}</p>
      </div>
      
      <div className="grid grid-cols-2 gap-2">
        {sections.map((section) => {
          const isSelected = selectedSections.includes(section.id)
          return (
            <button
              key={section.id}
              onClick={() => toggleSection(section.id)}
              disabled={isDisabled}
              className={`px-4 py-3 rounded-lg border-2 transition text-left ${
                isDisabled
                  ? 'opacity-50 cursor-not-allowed'
                  : isSelected
                  ? 'bg-blue-100 border-blue-400 shadow-sm'
                  : 'bg-white border-gray-200 hover:border-blue-300'
              }`}
            >
              <div className="flex items-center gap-2">
                <div className={`w-5 h-5 rounded border-2 flex items-center justify-center ${
                  isSelected
                    ? 'bg-blue-500 border-blue-500'
                    : 'bg-white border-gray-300'
                }`}>
                  {isSelected && <span className="text-white text-xs">✓</span>}
                </div>
                <div className="flex-1">
                  <span className="font-medium text-gray-700 text-sm">{section.number}. </span>
                  <span className="text-gray-600 text-sm">{section.name}</span>
                </div>
              </div>
            </button>
          )
        })}
      </div>
      
      <div className="pt-3 border-t border-gray-200">
        <div className="text-xs text-gray-500 mb-3">
          선택된 섹션: {selectedSections.length}개
        </div>
        <button
          onClick={handleSubmit}
          disabled={selectedSections.length === 0 || isDisabled}
          className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition font-medium shadow-sm disabled:bg-gray-300 disabled:cursor-not-allowed"
        >
          선택 완료
        </button>
      </div>
    </div>
  )
}



export function ChatWindow({ onSendMessage, isCreatingSession, connectionError }: ChatWindowProps) {
  const [input, setInput] = useState('')
  const [isComposing, setIsComposing] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const { messages, isTyping, isLoading, isConnected, llmProvider, setLlmProvider } = useChatStore()
  
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])
  
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim()) return
    
    // 사용자 메시지 추가
    useChatStore.getState().addMessage({
      role: 'user',
      content: input
    })
    
    onSendMessage(input, llmProvider)
    setInput('')
  }
  
  const handleOptionClick = (option: string, messageId: string) => {
    // 이미 선택된 메시지는 무시
    const message = messages.find(m => m.id === messageId)
    if (message?.selectedOption) {
      return
    }
    
    // 선택 완료 표시
    useChatStore.getState().markMessageAsSelected(messageId, option)
    
    // 사용자 메시지 추가
    useChatStore.getState().addMessage({
      role: 'user',
      content: option
    })
    
    onSendMessage(option, llmProvider)
  }
  
  const handleDownload = async (reportId: string, filename: string, format?: string) => {
    // API를 통해 보고서 다운로드
    const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
    
    try {
      // filename에서 확장자 제거 (이미 제거되어 있을 수 있음)
      const filenameBase = filename.includes('.') ? filename.split('.')[0] : filename
      
      // URL 구성 (filename 파라미터 추가)
      let url = `${API_URL}/api/report/${reportId}/download?filename=${encodeURIComponent(filenameBase)}`
      if (format) {
        url += `&format=${format}`
      }
      
      const response = await fetch(url)
      
      if (!response.ok) {
        alert('다운로드에 실패했습니다')
        return
      }
      
      const blob = await response.blob()
      const downloadUrl = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = downloadUrl
      
      // Content-Disposition 헤더에서 파일명 추출 (서버가 제공하는 파일명 사용)
      const contentDisposition = response.headers.get('Content-Disposition')
      let downloadFilename = filename
      if (contentDisposition) {
        const filenameMatch = contentDisposition.match(/filename\*?=['"]?(?:UTF-\d['"]*)?([^;\r\n"']*)['"]?;?/)
        if (filenameMatch && filenameMatch[1]) {
          downloadFilename = decodeURIComponent(filenameMatch[1])
        }
      }
      
      a.download = downloadFilename
      a.click()
      URL.revokeObjectURL(downloadUrl)
      
      // 다운로드 완료 (상태 전환은 사용자가 명시적으로 요청할 때만)
      
    } catch (error) {
      console.error('다운로드 오류:', error)
      alert('다운로드 중 오류가 발생했습니다')
    }
  }
  
  // 선택지 파싱 (예: "1. 요약본" → "1")
  const parseOptions = (content: string): string[] | null => {
    const lines = content.split('\n')
    const options: string[] = []
    
    for (const line of lines) {
      // "1. ", "2. ", "3. " 형식 찾기
      const match = line.match(/^(\d+)\.\s+(.+)/)
      if (match) {
        options.push(match[1])  // 번호만 추출
      }
    }
    
    return options.length > 0 ? options : null
  }
  
  return (
    <div className="flex h-screen bg-gray-50">
      {/* 채팅 영역 (전체 너비) */}
      <div className="flex-1 flex flex-col">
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
              }`}></div>
              <span className="text-sm text-gray-600">
                {isCreatingSession 
                  ? '세션 생성 중...' 
                  : isConnected 
                  ? '연결됨' 
                  : '연결 끊김'}
              </span>
            </div>
          </div>
        </div>
        
        {/* 메시지 영역 */}
        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {messages.map((message) => {
            const options = message.role === 'assistant' ? parseOptions(message.content) : null
            const isReport = message.type === 'report'
            const isFormatSelection = message.type === 'format_selection'
            const isFileReady = message.type === 'file_ready'
            const isTemplateSelection = message.type === 'template_selection'
            const isTemplateCustomize = message.type === 'template_customize'
            const isReportRevised = message.type === 'report_revised'
            
            return (
              <div key={message.id}>
                <div
                  className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-2xl rounded-lg px-4 py-3 ${
                      message.role === 'user'
                        ? 'bg-blue-500 text-white'
                        : message.role === 'system'
                        ? 'bg-yellow-50 text-yellow-800 border border-yellow-200'
                        : message.role === 'error'
                        ? 'bg-red-50 text-red-800 border-2 border-red-300'
                        : isReport || isFileReady || isReportRevised
                        ? 'bg-gradient-to-br from-blue-50 to-purple-50 border-2 border-blue-200 shadow-md'
                        : isFormatSelection || isTemplateSelection || isTemplateCustomize
                        ? 'bg-white border-2 border-blue-300 shadow-md'
                        : 'bg-white border shadow-sm'
                    }`}
                  >
                    {/* 템플릿 선택 */}
                    {isTemplateSelection && message.templateOptions ? (
                      <div className="space-y-3">
                        <div className="text-center pb-3 border-b border-blue-200">
                          <div className="text-2xl mb-2">📊</div>
                          <p className="text-sm text-gray-700 font-medium whitespace-pre-wrap">{message.content}</p>
                          {message.recommendedReason && (
                            <p className="text-xs text-blue-600 mt-2">💡 {message.recommendedReason}</p>
                          )}
                        </div>
                        <div className="space-y-2">
                          {message.templateOptions.map((option: any, index: number) => {
                            const isRecommended = option.id === message.recommended
                            const optionValue = (index + 1).toString()
                            const isSelected = message.selectedOption === optionValue
                            const isDisabled = message.selectedOption && !isSelected
                            
                            // 섹션 목록 문자열 생성
                            const sectionsText = option.sections && option.sections.length > 0
                              ? ` (${option.sections.join(', ')})`
                              : ''
                            
                            return (
                              <button
                                key={option.id}
                                onClick={() => handleOptionClick(optionValue, message.id)}
                                disabled={!!message.selectedOption}
                                className={`w-full px-4 py-3 rounded-lg transition text-left border-2 ${
                                  isSelected
                                    ? 'bg-blue-600 border-blue-700 shadow-lg'
                                    : isDisabled
                                    ? 'bg-gray-100 border-gray-200 opacity-50 cursor-not-allowed'
                                    : isRecommended
                                    ? 'bg-gradient-to-r from-blue-50 to-purple-50 border-blue-400 shadow-md hover:shadow-lg'
                                    : 'bg-white border-gray-200 hover:border-blue-300 hover:bg-blue-50'
                                }`}
                              >
                                <div className="flex items-center justify-between">
                                  <div className="flex-1">
                                    <div className={`font-semibold flex items-center gap-2 ${
                                      isSelected ? 'text-white' : 'text-gray-800'
                                    }`}>
                                      {isRecommended && !isSelected && <span className="text-yellow-500">⭐</span>}
                                      {isSelected && <span className="text-white">✓</span>}
                                      <span>{index + 1}. {option.name}</span>
                                    </div>
                                    <div className={`text-xs mt-1 ${
                                      isSelected ? 'text-blue-100' : 'text-gray-600'
                                    }`}>
                                      {option.description}{sectionsText}
                                    </div>
                                  </div>
                                  <div className="text-2xl ml-3">
                                    {isSelected ? '✓' : isRecommended ? '👉' : '→'}
                                  </div>
                                </div>
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    ) : isTemplateCustomize && message.availableSections ? (
                      /* 템플릿 커스터마이징 */
                      <TemplateCustomizeUI
                        content={message.content}
                        sections={message.availableSections}
                        isDisabled={!!message.selectedOption}
                        onSubmit={(selectedSections) => {
                          const sectionNumbers = selectedSections.map(s => 
                            message.availableSections?.find((sec: any) => sec.id === s)?.number
                          ).filter(Boolean).join(', ')
                          handleOptionClick(sectionNumbers, message.id)
                        }}
                      />
                    ) : isReportRevised ? (
                      /* 보고서 수정 완료 */
                      <div>
                        <div className="text-center mb-3">
                          <div className="text-4xl mb-2">✅</div>
                          <p className="text-sm text-gray-700">{message.content}</p>
                        </div>
                        {message.reportId && (
                          <button
                            onClick={() => handleDownload(message.reportId!, '수정된_보고서.md')}
                            className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
                          >
                            <span>⬇️</span>
                            <span>수정된 보고서 다운로드</span>
                          </button>
                        )}
                      </div>
                    ) : isFormatSelection && message.formatOptions ? (
                      <div>
                        <p className="text-sm text-gray-700 mb-3">{message.content}</p>
                        <div className="space-y-2">
                          {message.formatOptions.map((option) => {
                            const isSelected = message.selectedOption === option.value
                            const isDisabled = message.selectedOption && !isSelected
                            
                            return (
                              <button
                                key={option.value}
                                onClick={() => handleOptionClick(option.value, message.id)}
                                disabled={!!message.selectedOption}
                                className={`w-full px-4 py-3 rounded-lg transition text-left font-medium border ${
                                  isSelected
                                    ? 'bg-blue-600 text-white border-blue-700 shadow-lg'
                                    : isDisabled
                                    ? 'bg-gray-100 text-gray-400 border-gray-200 opacity-50 cursor-not-allowed'
                                    : 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                                }`}
                              >
                                {isSelected && <span className="mr-2">✓</span>}
                                {option.label}
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    ) : isFileReady && message.reportId && message.suggestedFilename && message.format ? (
                      /* 파일 준비 완료 - 편집 가능한 파일명 */
                      <FileReadyUI
                        reportId={message.reportId}
                        suggestedFilename={message.suggestedFilename}
                        format={message.format}
                        content={message.content}
                        onDownload={handleDownload}
                        onRename={(newFilename) => {
                          // 파일명 변경 요청을 채팅으로 전송
                          useChatStore.getState().addMessage({
                            role: 'user',
                            content: `파일명 ${newFilename}로 변경해줘`
                          })
                          onSendMessage(`파일명 ${newFilename}로 변경해줘`, llmProvider)
                        }}
                      />
                    ) : isFileReady && message.reportId && message.confirmedFilename ? (
                      /* 다운로드 준비 완료 (레거시) */
                      <div className="text-center">
                        <div className="text-4xl mb-3">📄</div>
                        <h3 className="text-lg font-bold text-gray-800 mb-2">
                          보고서가 준비되었습니다
                        </h3>
                        <p className="text-sm text-gray-600 mb-4 font-mono">
                          {message.confirmedFilename}
                        </p>
                        <button
                          onClick={() => handleDownload(message.reportId!, message.confirmedFilename!)}
                          className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
                        >
                          <span>⬇️</span>
                          <span>다운로드</span>
                        </button>
                      </div>
                    ) : message.role === 'assistant' ? (
                      <>
                        {isReport && message.title && (
                          <div className="mb-3 pb-3 border-b border-blue-200">
                            <h3 className="text-lg font-bold text-blue-900 flex items-center">
                              📊 {message.title}
                            </h3>
                          </div>
                        )}
                        <ReactMarkdown className="prose prose-sm max-w-none">
                          {message.content}
                        </ReactMarkdown>
                        {/* 다운로드 버튼 (보고서일 때만) */}
                        {isReport && message.suggestedFilename && !message.isStreaming && (
                          <div className="mt-4 pt-3 border-t border-blue-200">
                            <button
                              onClick={() => handleDownload(message.content, message.suggestedFilename!)}
                              className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
                            >
                              <span>⬇️</span>
                              <span>보고서 다운로드</span>
                              <span className="text-sm opacity-90">({message.suggestedFilename})</span>
                            </button>
                          </div>
                        )}
                        {/* 사용된 모델 표시 */}
                        {message.llmProvider && !message.isStreaming && (
                          <div className="mt-2 pt-2 border-t border-gray-200">
                            <p className="text-xs text-gray-500">
                              {message.llmProvider}로 생성됨
                            </p>
                          </div>
                        )}
                      </>
                    ) : message.role === 'error' ? (
                      <div className="flex items-start space-x-2">
                        <span className="text-xl">⚠️</span>
                        <p className="text-sm whitespace-pre-wrap flex-1">{message.content}</p>
                      </div>
                    ) : (
                      <p className="text-sm whitespace-pre-wrap">{message.content}</p>
                    )}
                  </div>
                </div>
                
                {/* 선택지 버튼 */}
                {options && !message.isStreaming && !isFormatSelection && (
                  <div className="flex justify-start mt-2 ml-4">
                    <div className="flex flex-wrap gap-2">
                      {options.map((option) => {
                        const isSelected = message.selectedOption === option
                        const isDisabled = message.selectedOption && !isSelected
                        
                        return (
                          <button
                            key={option}
                            onClick={() => handleOptionClick(option, message.id)}
                            disabled={!!message.selectedOption}
                            className={`px-4 py-2 rounded-lg transition text-sm font-medium ${
                              isSelected
                                ? 'bg-blue-600 text-white shadow-lg'
                                : isDisabled
                                ? 'bg-gray-100 text-gray-400 opacity-50 cursor-not-allowed'
                                : 'bg-blue-100 text-blue-700 hover:bg-blue-200'
                            }`}
                          >
                            {isSelected && <span className="mr-1">✓</span>}
                            {option}번
                          </button>
                        )
                      })}
                    </div>
                  </div>
                )}
              </div>
            )
          })}
          
          {/* 로딩 애니메이션 (isLoading이 true일 때만 표시) */}
          {isLoading && (
            <div className="flex justify-start">
              <div className="bg-white border rounded-lg px-4 py-3 shadow-sm">
                <div className="flex space-x-2">
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"></div>
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }}></div>
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                </div>
              </div>
            </div>
          )}
          
          {isTyping && !isLoading && (
            <div className="flex justify-start">
              <div className="bg-white border rounded-lg px-4 py-3">
                <div className="flex space-x-2">
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"></div>
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }}></div>
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                </div>
              </div>
            </div>
          )}
          
          <div ref={messagesEndRef} />
        </div>
        
        {/* 입력 영역 */}
        <div className="bg-white border-t px-6 py-4">
          <form onSubmit={handleSubmit} className="space-y-3">
            {/* 입력창 */}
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
              disabled={!isConnected || isLoading}
            />
            
            {/* 하단: 모델 선택 + 전송 버튼 */}
            <div className="flex items-center justify-end space-x-2">
              <ModelSelector 
                value={llmProvider} 
                onChange={setLlmProvider}
              />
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
            <p className="text-sm text-yellow-600 mt-2">
              ⏳ 서버에 연결 중입니다...
            </p>
          )}
          
          {connectionError && (
            <p className="text-sm text-red-600 mt-2">
              ❌ {connectionError}
            </p>
          )}
          
          {!isConnected && !isCreatingSession && !connectionError && (
            <p className="text-sm text-red-600 mt-2">
              ❌ 서버에 연결되지 않았습니다. API 서버를 확인해주세요.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
