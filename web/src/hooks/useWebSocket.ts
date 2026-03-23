import { useEffect, useCallback, useState } from 'react'
import { useChatStore } from '../stores/chatStore'
import { useReportStore } from '../stores/reportStore'
import { connectWebSocket, disconnectWebSocket } from '../lib/api'

const MAX_RETRY = 3
const RETRY_DELAY = 2000 // 2초

// 모듈 레벨 변수 (싱글톤 관리)
let wsInstance: WebSocket | null = null
let retryCount = 0
let retryTimeout: NodeJS.Timeout | null = null
let isConnecting = false

export function useWebSocket(sessionId: string | null) {
  const [connectionError, setConnectionError] = useState<string | null>(null)
  
  const { 
    addMessage, 
    setIsConnected, 
    setIsTyping, 
    setIsLoading,
    updateLastMessage,
    setCurrentReportId,
    setCurrentFormat,
    setCurrentFilename
  } = useChatStore()
  
  useEffect(() => {
    if (!sessionId) return
    
    // 이미 연결 중이거나 연결되어 있으면 스킵 (StrictMode 대응)
    if (isConnecting) {
      console.log('이미 연결 중입니다. 중복 연결 방지.')
      return
    }
    
    if (wsInstance?.readyState === WebSocket.OPEN) {
      console.log('이미 연결되어 있습니다. 중복 연결 방지.')
      return
    }
    
    if (wsInstance?.readyState === WebSocket.CONNECTING) {
      console.log('연결 진행 중입니다. 중복 연결 방지.')
      return
    }
    
    const connect = () => {
      if (!sessionId) return
      
      isConnecting = true
      console.log(`WebSocket 연결 시도 (${retryCount + 1}/${MAX_RETRY})...`)
      
      try {
        const ws = connectWebSocket(sessionId)
        wsInstance = ws
        
        ws.onopen = () => {
          console.log('WebSocket 연결 성공')
          retryCount = 0  // 연결 성공 시 카운트 초기화
          isConnecting = false
          setIsConnected(true)
          setConnectionError(null)  // 에러 메시지 제거
        }
        
        ws.onmessage = (event) => {
          const data = JSON.parse(event.data)
          
          switch (data.type) {
            case 'message':
              addMessage({
                role: data.role || 'assistant',
                content: data.content
              })
              break
              
            case 'chunk':
              // 스트리밍 메시지 처리 - 마지막 assistant 메시지에 추가
              setIsTyping(true)
              updateLastMessage(data.content, data.llm_provider)
              break
              
            case 'report_generated':
              // 보고서 생성 완료 - report_id만 저장, UI에 표시하지 않음
              setCurrentReportId(data.report_id)
              console.log('보고서 생성 완료:', data.report_id)
              break
              
            case 'format_selection':
              // 확장자 선택 요청
              setIsTyping(false)
              addMessage({
                role: 'assistant',
                type: 'format_selection',
                content: data.content,
                formatOptions: data.options
              })
              break
              
            case 'template_selection':
              // 템플릿 선택 요청
              setIsTyping(false)
              addMessage({
                role: 'assistant',
                type: 'template_selection',
                content: data.content,
                templateOptions: data.templateOptions || data.options,  // templateOptions 우선, 없으면 options
                recommended: data.recommended,
                recommendedReason: data.recommendedReason || data.recommended_reason  // camelCase 우선
              })
              break
              
            case 'template_customize':
              // 템플릿 커스터마이징 요청
              setIsTyping(false)
              addMessage({
                role: 'assistant',
                type: 'template_customize',
                content: data.content,
                availableSections: data.available_sections
              })
              break
              
            case 'report_revised':
              // 보고서 수정 완료 - 채팅 메시지만 추가 (카드는 file_ready에서 처리)
              setIsTyping(false)
              setCurrentReportId(data.report_id)
              addMessage({
                role: 'assistant',
                type: 'report_revised',
                content: data.content,
                reportId: data.report_id
              })
              break
              
            case 'file_ready':
              // 파일 생성 완료 - 다운로드 준비
              setIsTyping(false)
              addMessage({
                role: 'assistant',
                type: 'file_ready',
                content: data.content || '보고서가 준비되었습니다.',
                reportId: data.report_id,
                suggestedFilename: data.suggested_filename,
                format: data.format,
                confirmedFilename: data.confirmed_filename  // 레거시 지원
              })
              // 오른쪽 패널 보고서 목록에 추가
              if (data.report_id) {
                const filenameBase = data.suggested_filename?.includes('.')
                  ? data.suggested_filename.split('.')[0]
                  : (data.suggested_filename || '보고서')
                useReportStore.getState().addReport({
                  reportId: data.report_id,
                  title: data.content || '보고서',
                  filename: filenameBase,
                  format: data.format || 'md',
                  version: data.version || 1,
                })
              }
              break
              
            case 'report_done':
              // 보고서 완성 - 다운로드 가능한 메시지로 추가 (구버전 호환)
              setIsTyping(false)
              addMessage({
                role: 'assistant',
                content: data.content,
                type: 'report',
                title: data.title,
                suggestedFilename: data.suggested_filename,
                llmProvider: data.llm_provider
              })
              break
              
            case 'status':
              // 상태 메시지 표시
              addMessage({
                role: 'system',
                content: data.content
              })
              break
              
            case 'done':
              // 처리 완료 - 전송 버튼 활성화
              setIsTyping(false)
              setIsLoading(false)
              break
              
            case 'error':
              // 에러 발생 - 에러 메시지 표시 및 전송 버튼 활성화
              setIsTyping(false)
              setIsLoading(false)
              addMessage({
                role: 'error',
                content: data.content
              })
              break
          }
        }
        
        ws.onerror = (error) => {
          console.error('WebSocket 오류:', error)
          isConnecting = false
          // onerror 후 onclose가 자동 호출되므로 여기서는 로그만
        }
        
        ws.onclose = (event) => {
          console.log('WebSocket 연결 종료:', event.code, event.reason)
          isConnecting = false
          setIsConnected(false)
          setIsTyping(false)
          setIsLoading(false)
          
          // 정상 종료가 아니고 재시도 가능한 경우
          if (event.code !== 1000 && retryCount < MAX_RETRY) {
            retryCount++
            console.log(`${RETRY_DELAY}ms 후 재연결 시도...`)
            
            retryTimeout = setTimeout(() => {
              connect()
            }, RETRY_DELAY)
          } else if (retryCount >= MAX_RETRY) {
            // 최대 재시도 횟수 초과
            const errorMsg = '서버에 연결할 수 없습니다. 페이지를 새로고침해주세요.'
            setConnectionError(errorMsg)
            addMessage({
              role: 'error',
              content: `❌ ${errorMsg}`
            })
          }
        }
      } catch (error) {
        console.error('WebSocket 생성 실패:', error)
        isConnecting = false
        
        // 재시도
        if (retryCount < MAX_RETRY) {
          retryCount++
          retryTimeout = setTimeout(() => {
            connect()
          }, RETRY_DELAY)
        } else {
          const errorMsg = '서버에 연결할 수 없습니다. 페이지를 새로고침해주세요.'
          setConnectionError(errorMsg)
          addMessage({
            role: 'error',
            content: `❌ ${errorMsg}`
          })
        }
      }
    }
    
    // 연결 시작
    connect()
    
    return () => {
      // 정리: 타이머만 정리, WebSocket은 유지 (싱글톤)
      console.log('useWebSocket cleanup - 타이머 정리')
      isConnecting = false
      
      if (retryTimeout) {
        clearTimeout(retryTimeout)
        retryTimeout = null
      }
      
      // WebSocket은 페이지 언마운트 시에만 정리
      // StrictMode 재마운트에서는 유지
    }
  }, [sessionId, addMessage, setIsConnected, setIsTyping, setIsLoading, updateLastMessage, setCurrentReportId, setCurrentFormat, setCurrentFilename])
  
  const sendMessage = useCallback((content: string, llmProvider?: string) => {
    if (wsInstance?.readyState === WebSocket.OPEN) {
      // 메시지 전송 시 로딩 상태 활성화
      useChatStore.getState().setIsLoading(true)
      
      wsInstance.send(JSON.stringify({
        content,
        llm_provider: llmProvider  // LLM Provider 포함
      }))
    } else {
      console.warn('WebSocket이 연결되지 않았습니다')
    }
  }, [])
  
  return { sendMessage, connectionError }
}
