import { create } from 'zustand'
import type { ChatState, Message } from '../types'

// 환경변수에서 기본 LLM Provider 가져오기
const DEFAULT_LLM_PROVIDER = (import.meta.env.VITE_LLM_PROVIDER || 'claude') as 'claude' | 'gpt' | 'gemini'

export const useChatStore = create<ChatState>((set) => ({
  messages: [],
  sessionId: null,
  isConnected: false,
  isTyping: false,
  isLoading: false,
  llmProvider: DEFAULT_LLM_PROVIDER,
  currentReportId: null,
  currentFormat: null,
  currentFilename: null,
  
  addMessage: (message) => set((state) => ({
    messages: [...state.messages, {
      ...message,
      id: crypto.randomUUID(),
      timestamp: Date.now(),
    }]
  })),
  
  updateLastMessage: (content, llmProvider) => set((state) => {
    const messages = [...state.messages]
    const lastMessage = messages[messages.length - 1]
    
    // 마지막 메시지가 assistant이고 isStreaming이면 추가, 아니면 새 메시지
    if (lastMessage && lastMessage.role === 'assistant' && lastMessage.isStreaming) {
      lastMessage.content += content
      if (llmProvider) {
        lastMessage.llmProvider = llmProvider
      }
    } else {
      messages.push({
        id: crypto.randomUUID(),
        role: 'assistant',
        content,
        timestamp: Date.now(),
        isStreaming: true,
        llmProvider
      })
    }
    
    return { messages }
  }),
  
  setSessionId: (id) => set({ sessionId: id }),
  
  setIsConnected: (connected) => set({ isConnected: connected }),
  
  setIsTyping: (typing) => set((state) => {
    // typing이 false가 되면 마지막 메시지의 isStreaming도 false로
    if (!typing) {
      const messages = [...state.messages]
      const lastMessage = messages[messages.length - 1]
      if (lastMessage && lastMessage.isStreaming) {
        lastMessage.isStreaming = false
      }
      return { isTyping: typing, messages }
    }
    return { isTyping: typing }
  }),
  
  setIsLoading: (loading) => set({ isLoading: loading }),
  
  setLlmProvider: (provider) => set({ llmProvider: provider }),
  
  setCurrentReportId: (id) => set({ currentReportId: id }),
  
  setCurrentFormat: (format) => set({ currentFormat: format }),
  
  setCurrentFilename: (filename) => set({ currentFilename: filename }),
  
  markMessageAsSelected: (messageId, selectedOption) => set((state) => ({
    messages: state.messages.map(msg =>
      msg.id === messageId ? { ...msg, selectedOption } : msg
    )
  })),
  
  clearMessages: () => set({ messages: [], currentReportId: null, currentFormat: null, currentFilename: null }),
}))
