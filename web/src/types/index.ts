export interface Message {
  id: string
  role: 'user' | 'assistant' | 'system' | 'error'
  content: string
  timestamp: number
  isStreaming?: boolean
  options?: string[]  // 선택지 (예: ["1. 요약본", "2. 상세본", "3. 경영진 보고서"])
  llmProvider?: string  // 사용된 LLM Provider
  type?: 'text' | 'report' | 'format_selection' | 'filename_confirm' | 'file_ready' | 'template_selection' | 'template_customize' | 'report_revised'  // 메시지 타입 (filename_confirm은 레거시)
  title?: string  // 보고서 제목 (type이 report일 때)
  suggestedFilename?: string  // 제안 파일명 (type이 report, file_ready일 때)
  format?: string  // 파일 형식 (type이 file_ready일 때)
  formatOptions?: FormatOption[]  // 형식 선택 옵션 (type이 format_selection일 때)
  reportId?: string  // 보고서 ID (type이 file_ready 또는 report_revised일 때)
  confirmedFilename?: string  // 확정된 파일명 (type이 file_ready일 때 - 레거시)
  templateOptions?: TemplateOption[]  // 템플릿 선택 옵션 (type이 template_selection일 때)
  recommended?: string  // 추천 템플릿 ID (type이 template_selection일 때)
  recommendedReason?: string  // 추천 이유 (type이 template_selection일 때)
  availableSections?: SectionOption[]  // 사용 가능한 섹션 (type이 template_customize일 때)
  selectedOption?: string  // 선택된 옵션 (한 번 선택 후 재선택 방지용)
}

export interface FormatOption {
  label: string
  value: string
}

export interface TemplateOption {
  id: string
  name: string
  description: string
}

export interface SectionOption {
  id: string
  name: string
  number: string
}

export interface ReportConfig {
  source: string
  config: Record<string, any>
  report_type?: 'summary' | 'detailed' | 'executive'
  export_format?: 'markdown' | 'docx'
  llm_provider?: 'anthropic' | 'openai' | 'gemini'  // provider만 전달
  enable_ai_insights?: boolean
  enable_visualizations?: boolean
  suggested_filename?: string
}

export interface ChatState {
  messages: Message[]
  sessionId: string | null
  isConnected: boolean
  isTyping: boolean
  isLoading: boolean
  llmProvider: 'claude' | 'gpt' | 'gemini'  // 선택된 LLM Provider
  currentReportId: string | null  // 현재 생성 중인 보고서 ID
  currentFormat: string | null  // 선택된 형식
  currentFilename: string | null  // 확정된 파일명
  addMessage: (message: Omit<Message, 'id' | 'timestamp'>) => void
  updateLastMessage: (content: string, llmProvider?: string) => void
  setSessionId: (id: string) => void
  setIsConnected: (connected: boolean) => void
  setIsTyping: (typing: boolean) => void
  setIsLoading: (loading: boolean) => void
  setLlmProvider: (provider: 'claude' | 'gpt' | 'gemini') => void
  setCurrentReportId: (id: string | null) => void
  setCurrentFormat: (format: string | null) => void
  setCurrentFilename: (filename: string | null) => void
  clearMessages: () => void
  markMessageAsSelected: (messageId: string, selectedOption: string) => void  // 메시지 선택 완료 표시
}
