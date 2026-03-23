/**
 * 메시지 타입별 union type 정의
 * 기존 단일 Message 인터페이스의 optional 필드 혼재 문제를 해결
 */

// 공통 필드
interface BaseMessage {
  id: string
  timestamp: number
  isStreaming?: boolean
  selectedOption?: string
  llmProvider?: string
}

// 사용자 메시지
export interface UserMessage extends BaseMessage {
  role: 'user'
  content: string
}

// 일반 어시스턴트 메시지
export interface AssistantMessage extends BaseMessage {
  role: 'assistant'
  type?: 'text'
  content: string
}

// 보고서 생성 완료 메시지
export interface ReportMessage extends BaseMessage {
  role: 'assistant'
  type: 'report'
  content: string
  title?: string
  suggestedFilename?: string
}

// 형식 선택 메시지
export interface FormatSelectionMessage extends BaseMessage {
  role: 'assistant'
  type: 'format_selection'
  content: string
  formatOptions: FormatOption[]
}

// 템플릿 선택 메시지
export interface TemplateSelectionMessage extends BaseMessage {
  role: 'assistant'
  type: 'template_selection'
  content: string
  templateOptions: TemplateOption[]
  recommended?: string
  recommendedReason?: string
}

// 템플릿 커스터마이징 메시지
export interface TemplateCustomizeMessage extends BaseMessage {
  role: 'assistant'
  type: 'template_customize'
  content: string
  availableSections: SectionOption[]
}

// 파일 준비 완료 메시지
export interface FileReadyMessage extends BaseMessage {
  role: 'assistant'
  type: 'file_ready'
  content: string
  reportId: string
  suggestedFilename: string
  format: string
  confirmedFilename?: string
}

// 보고서 수정 완료 메시지
export interface ReportRevisedMessage extends BaseMessage {
  role: 'assistant'
  type: 'report_revised'
  content: string
  reportId: string
}

// 시스템 메시지
export interface SystemMessage extends BaseMessage {
  role: 'system'
  content: string
}

// 에러 메시지
export interface ErrorMessage extends BaseMessage {
  role: 'error'
  content: string
}

// Union type
export type ChatMessage =
  | UserMessage
  | AssistantMessage
  | ReportMessage
  | FormatSelectionMessage
  | TemplateSelectionMessage
  | TemplateCustomizeMessage
  | FileReadyMessage
  | ReportRevisedMessage
  | SystemMessage
  | ErrorMessage

// 타입 가드
export function isFileReadyMessage(msg: ChatMessage): msg is FileReadyMessage {
  return msg.role === 'assistant' && 'type' in msg && msg.type === 'file_ready'
}

export function isFormatSelectionMessage(msg: ChatMessage): msg is FormatSelectionMessage {
  return msg.role === 'assistant' && 'type' in msg && msg.type === 'format_selection'
}

export function isTemplateSelectionMessage(msg: ChatMessage): msg is TemplateSelectionMessage {
  return msg.role === 'assistant' && 'type' in msg && msg.type === 'template_selection'
}

export function isTemplateCustomizeMessage(msg: ChatMessage): msg is TemplateCustomizeMessage {
  return msg.role === 'assistant' && 'type' in msg && msg.type === 'template_customize'
}

export function isReportRevisedMessage(msg: ChatMessage): msg is ReportRevisedMessage {
  return msg.role === 'assistant' && 'type' in msg && msg.type === 'report_revised'
}

export function isReportMessage(msg: ChatMessage): msg is ReportMessage {
  return msg.role === 'assistant' && 'type' in msg && msg.type === 'report'
}

// 공유 타입
export interface FormatOption {
  label: string
  value: string
}

export interface TemplateOption {
  id: string
  name: string
  description: string
  sections?: string[]
}

export interface SectionOption {
  id: string
  name: string
  number: string
}
