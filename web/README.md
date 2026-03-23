# Web 프론트엔드

React 기반 대화형 보고서 생성 UI

## 역할

- 사용자 인터페이스 제공
- WebSocket을 통한 실시간 대화
- 보고서 다운로드 기능
- LLM Provider 선택
- 상태 관리 (Zustand)

## 폴더 구조

```
web/src/
├── App.tsx                      # 메인 앱 컴포넌트
├── main.tsx                     # 앱 진입점
├── index.css                    # 전역 스타일
├── components/                  # UI 컴포넌트
│   ├── ChatWindow.tsx           # 채팅 창 메인 컴포넌트
│   ├── ChatMessage.tsx          # 채팅 메시지 컴포넌트
│   ├── ChatInput.tsx            # 메시지 입력 컴포넌트
│   ├── LLMSelector.tsx          # LLM Provider 선택기
│   └── DownloadButton.tsx       # 다운로드 버튼
├── hooks/                       # Custom Hooks
│   └── useWebSocket.ts          # WebSocket 통신 Hook
├── stores/                      # 상태 관리
│   └── chatStore.ts             # 채팅 상태 (Zustand)
├── lib/                         # 유틸리티
│   └── api.ts                   # API 통신 함수
└── types/                       # TypeScript 타입
    └── chat.ts                  # 채팅 관련 타입
```

## 주요 컴포넌트

### App.tsx

메인 앱 컴포넌트

- 세션 생성 및 관리
- WebSocket 연결 초기화
- ChatWindow 렌더링

### components/ChatWindow.tsx

채팅 창 메인 컴포넌트

- 메시지 목록 표시
- 자동 스크롤
- 로딩 상태 표시
- LLM Provider 선택기
- 메시지 입력창

### components/ChatMessage.tsx

개별 채팅 메시지 컴포넌트

- 사용자/AI 메시지 구분
- Markdown 렌더링
- 다운로드 버튼 표시 (보고서 준비 완료 시)

### components/ChatInput.tsx

메시지 입력 컴포넌트

- 텍스트 입력
- 전송 버튼
- Enter 키 전송

### components/LLMSelector.tsx

LLM Provider 선택 컴포넌트

- Claude, GPT, Gemini 선택
- 현재 선택된 Provider 표시

### components/DownloadButton.tsx

보고서 다운로드 버튼

- 다운로드 API 호출
- 파일 다운로드 처리

## Custom Hooks

### hooks/useWebSocket.ts

WebSocket 통신 Hook

```typescript
const { sendMessage, connectionError } = useWebSocket(sessionId)

// 메시지 전송
sendMessage("보고서 생성해줘", "claude")
```

**기능**:
- WebSocket 연결 관리
- 메시지 전송
- 메시지 수신 및 상태 업데이트
- 자동 재연결
- 에러 처리

## 상태 관리 (Zustand)

### stores/chatStore.ts

채팅 상태 관리

```typescript
interface ChatStore {
  sessionId: string | null
  messages: Message[]
  llmProvider: string
  isLoading: boolean
  
  setSessionId: (id: string) => void
  addMessage: (message: Message) => void
  setLLMProvider: (provider: string) => void
  setLoading: (loading: boolean) => void
  clearMessages: () => void
}
```

## API 통신

### lib/api.ts

API 통신 함수

```typescript
// 세션 생성 또는 기존 세션 가져오기
const session = await getOrCreateSession(llmProvider)

// 보고서 다운로드
await downloadReport(reportId, format, filename)
```

## 타입 정의

### types/chat.ts

```typescript
interface Message {
  role: 'user' | 'assistant' | 'error'
  content: string
  report_id?: string
  filename?: string
  format?: string
}

interface WebSocketMessage {
  type: 'message' | 'loading' | 'report_ready' | 'done' | 'error'
  role?: string
  content?: string
  report_id?: string
  filename?: string
  format?: string
}
```

## 환경변수

```env
# API 서버 URL
VITE_API_URL=http://localhost:8000
VITE_WS_URL=ws://localhost:8000

# 기본 LLM Provider
VITE_LLM_PROVIDER=claude  # claude, gpt, gemini 중 선택
```

## 실행 방법

```bash
# 의존성 설치
npm install

# 개발 서버 실행
npm run dev

# 프로덕션 빌드
npm run build

# 빌드 미리보기
npm run preview
```

개발 서버는 http://localhost:5173 에서 실행됩니다.

## 주요 기능

### 1. 실시간 대화

- WebSocket을 통한 실시간 메시지 송수신
- 스트리밍 응답 표시
- 로딩 상태 표시

### 2. LLM Provider 선택

- Claude (Anthropic)
- GPT (OpenAI)
- Gemini (Google)

### 3. 보고서 다운로드

- 보고서 준비 완료 시 다운로드 버튼 표시
- 다양한 형식 지원 (PDF, DOCX, XLSX, Markdown)
- 브라우저 다운로드 처리

### 4. Markdown 렌더링

- AI 응답을 Markdown으로 렌더링
- 코드 블록, 리스트, 링크 등 지원

### 5. 자동 스크롤

- 새 메시지 수신 시 자동으로 하단 스크롤
- 부드러운 스크롤 애니메이션

## 기술 스택

- **React 18** - UI 라이브러리
- **TypeScript** - 타입 안전성
- **Zustand** - 상태 관리
- **TailwindCSS** - 스타일링
- **Vite** - 빌드 도구
- **react-markdown** - Markdown 렌더링

## 개발 가이드

### 새 컴포넌트 추가

1. `src/components/` 폴더에 `.tsx` 파일 생성
2. 컴포넌트 작성
3. 필요한 경우 `chatStore`에서 상태 가져오기
4. 부모 컴포넌트에서 import 및 사용

### 새 API 함수 추가

1. `src/lib/api.ts`에 함수 추가
2. 환경변수 `VITE_API_URL` 사용
3. 에러 처리 포함

### 새 타입 추가

1. `src/types/` 폴더에 `.ts` 파일 생성
2. 타입 정의
3. 필요한 곳에서 import

## 빌드 및 배포

```bash
# 프로덕션 빌드
npm run build

# dist/ 폴더가 생성됨
# 정적 파일 서버에 배포
```

빌드된 파일은 `dist/` 폴더에 생성되며, 정적 파일 서버(Nginx, Apache 등)에 배포할 수 있습니다.
