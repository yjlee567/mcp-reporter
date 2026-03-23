import { useState, useRef, useEffect } from 'react'

interface ModelSelectorProps {
  value: string
  onChange: (value: string) => void
}

const MODELS = [
  { id: 'claude', name: 'Claude', provider: 'anthropic' },
  { id: 'gpt', name: 'GPT', provider: 'openai' },
  { id: 'gemini', name: 'Gemini', provider: 'gemini' },
]

export function ModelSelector({ value, onChange }: ModelSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  const selectedModel = MODELS.find(m => m.id === value) || MODELS[0]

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
      {isOpen && (
        <div className="absolute bottom-full mb-1 right-0 bg-white border border-gray-300 rounded-lg shadow-lg py-1 min-w-[140px] z-10">
          {MODELS.map((model) => (
            <button
              key={model.id}
              onClick={() => { onChange(model.id); setIsOpen(false) }}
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
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center space-x-1 px-3 py-1.5 text-sm text-gray-700 bg-transparent border border-gray-300 rounded-md hover:bg-gray-50 transition"
      >
        <span>{selectedModel.name}</span>
        <svg
          className={`w-4 h-4 transition-transform ${isOpen ? 'rotate-180' : ''}`}
          fill="none" stroke="currentColor" viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>
    </div>
  )
}
