import ReactMarkdown from 'react-markdown'
import { TemplateSelectCard } from './TemplateSelectCard'
import type { Message } from '../../types'

interface MessageRendererProps {
  message: Message
  onOptionClick: (option: string, messageId: string) => void
  onDownload: (reportId: string, filename: string, format?: string) => void
  onSendMessage?: (message: string) => void
}

/**
 * 메시지 타입별 렌더링 분기
 * file_ready는 3패널 구조에서 오른쪽 패널로 이동했으므로
 * 채팅에서는 간단한 알림만 표시
 */
export function MessageRenderer({ message, onOptionClick, onDownload, onSendMessage }: MessageRendererProps) {
  const isReport = message.type === 'report'
  const isFormatSelection = message.type === 'format_selection'
  const isFileReady = message.type === 'file_ready'
  const isTemplateSelection = message.type === 'template_selection'
  const isTemplateCustomize = message.type === 'template_customize'
  const isReportRevised = message.type === 'report_revised'

  // 선택지 파싱 ("1. 요약본" → "1")
  const parseOptions = (content: string): string[] | null => {
    const lines = content.split('\n')
    const options: string[] = []
    for (const line of lines) {
      const match = line.match(/^(\d+)\.\s+(.+)/)
      if (match) options.push(match[1])
    }
    return options.length > 0 ? options : null
  }

  const options = message.role === 'assistant' ? parseOptions(message.content) : null

  // 메시지 버블 스타일
  const getBubbleClass = () => {
    if (message.role === 'user') return 'bg-blue-500 text-white'
    if (message.role === 'system') return 'bg-yellow-50 text-yellow-800 border border-yellow-200'
    if (message.role === 'error') return 'bg-red-50 text-red-800 border-2 border-red-300'
    if (isReport || isReportRevised) return 'bg-gradient-to-br from-blue-50 to-purple-50 border-2 border-blue-200 shadow-md'
    if (isFormatSelection || isTemplateSelection || isTemplateCustomize) return 'bg-white border-2 border-blue-300 shadow-md'
    if (isFileReady) return 'bg-gradient-to-br from-green-50 to-blue-50 border-2 border-green-200 shadow-md'
    return 'bg-white border shadow-sm'
  }

  return (
    <div>
      <div className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
        <div className={`max-w-2xl rounded-lg px-4 py-3 ${getBubbleClass()}`}>
          {/* 템플릿 선택 */}
          {isTemplateSelection && message.templateOptions ? (
            <TemplateSelectionUI
              message={message}
              onOptionClick={onOptionClick}
            />
          ) : isTemplateCustomize && message.availableSections ? (
            <TemplateSelectCard
              content={message.content}
              sections={message.availableSections}
              isDisabled={!!message.selectedOption}
              onSubmit={(selectedSections) => {
                const sectionNumbers = selectedSections.map(s =>
                  message.availableSections?.find((sec: any) => sec.id === s)?.number
                ).filter(Boolean).join(', ')
                onOptionClick(sectionNumbers, message.id)
              }}
            />
          ) : isReportRevised ? (
            <div>
              <div className="text-center mb-3">
                <div className="text-4xl mb-2">✅</div>
                <p className="text-sm text-gray-700">{message.content}</p>
              </div>
              {message.reportId && (
                <button
                  onClick={() => onDownload(message.reportId!, '수정된_보고서', 'md')}
                  className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
                >
                  <span>⬇️</span><span>수정된 보고서 다운로드</span>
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
                      onClick={() => onOptionClick(option.value, message.id)}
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
          ) : isFileReady ? (
            /* file_ready는 오른쪽 패널에서 처리 — 채팅에는 알림만 */
            <div className="text-center py-2">
              <div className="text-3xl mb-2">📄</div>
              <p className="text-sm text-gray-700 font-medium">
                보고서가 생성되었습니다
              </p>
              <p className="text-xs text-gray-500 mt-1">
                오른쪽 패널에서 다운로드할 수 있습니다
              </p>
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
              {isReport && message.suggestedFilename && !message.isStreaming && (
                <div className="mt-4 pt-3 border-t border-blue-200">
                  <button
                    onClick={() => onDownload(message.content, message.suggestedFilename!)}
                    className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
                  >
                    <span>⬇️</span>
                    <span>보고서 다운로드</span>
                    <span className="text-sm opacity-90">({message.suggestedFilename})</span>
                  </button>
                </div>
              )}
              {message.llmProvider && !message.isStreaming && (
                <div className="mt-2 pt-2 border-t border-gray-200">
                  <p className="text-xs text-gray-500">{message.llmProvider}로 생성됨</p>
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
                  onClick={() => onOptionClick(option, message.id)}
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
}

// 템플릿 선택 UI (인라인 서브 컴포넌트)
function TemplateSelectionUI({ message, onOptionClick }: {
  message: Message
  onOptionClick: (option: string, messageId: string) => void
}) {
  return (
    <div className="space-y-3">
      <div className="text-center pb-3 border-b border-blue-200">
        <div className="text-2xl mb-2">📊</div>
        <p className="text-sm text-gray-700 font-medium whitespace-pre-wrap">{message.content}</p>
        {message.recommendedReason && (
          <p className="text-xs text-blue-600 mt-2">💡 {message.recommendedReason}</p>
        )}
      </div>
      <div className="space-y-2">
        {message.templateOptions?.map((option: any, index: number) => {
          const isRecommended = option.id === message.recommended
          const isSelected = message.selectedOption === option.id
          const isDisabled = message.selectedOption && !isSelected
          const sectionsText = option.sections?.length > 0
            ? ` (${option.sections.join(', ')})`
            : ''

          return (
            <button
              key={option.id}
              onClick={() => onOptionClick(option.id, message.id)}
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
                  <div className={`text-xs mt-1 ${isSelected ? 'text-blue-100' : 'text-gray-600'}`}>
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
  )
}
