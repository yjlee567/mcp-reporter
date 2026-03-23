import { useState } from 'react'
import { useTools, type ToolInfo } from '../../hooks/useTools'

interface SourcePanelProps {
  onSourceClick: (toolName: string) => void
}

export function SourcePanel({ onSourceClick }: SourcePanelProps) {
  const { tools, isLoading, error } = useTools()
  const [selectedTool, setSelectedTool] = useState<string | null>(null)

  const handleClick = (tool: ToolInfo) => {
    setSelectedTool(tool.name)
    onSourceClick(tool.name)
  }

  return (
    <div className="flex flex-col h-full bg-white border-r">
      {/* 헤더 */}
      <div className="px-4 py-3 border-b bg-gray-50">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
          <span>📂</span> 소스
        </h2>
        <p className="text-xs text-gray-500 mt-1">
          사용 가능한 데이터 소스
        </p>
      </div>

      {/* 소스 목록 */}
      <div className="flex-1 overflow-y-auto p-2">
        {isLoading && (
          <div className="flex items-center justify-center py-8">
            <div className="flex space-x-1">
              <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
              <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }} />
              <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }} />
            </div>
          </div>
        )}

        {error && (
          <div className="px-3 py-4 text-center">
            <p className="text-xs text-red-500">⚠️ {error}</p>
          </div>
        )}

        {!isLoading && !error && tools.length === 0 && (
          <div className="px-3 py-4 text-center">
            <p className="text-xs text-gray-400">등록된 소스가 없습니다</p>
          </div>
        )}

        {tools.map((tool) => {
          const isSelected = selectedTool === tool.name
          return (
            <button
              key={tool.name}
              onClick={() => handleClick(tool)}
              className={`w-full text-left px-3 py-2.5 rounded-lg mb-1 transition group ${
                isSelected
                  ? 'bg-blue-50 border border-blue-200'
                  : 'hover:bg-gray-50 border border-transparent'
              }`}
            >
              <div className="flex items-center gap-2">
                <span className="text-base">🔌</span>
                <div className="flex-1 min-w-0">
                  <p className={`text-sm font-medium truncate ${
                    isSelected ? 'text-blue-700' : 'text-gray-700'
                  }`}>
                    {tool.name}
                  </p>
                  <p className="text-xs text-gray-500 truncate mt-0.5">
                    {tool.description}
                  </p>
                </div>
              </div>
            </button>
          )
        })}
      </div>

      {/* 하단 정보 */}
      <div className="px-4 py-2 border-t bg-gray-50">
        <p className="text-xs text-gray-400">
          {tools.length}개 소스 사용 가능
        </p>
      </div>
    </div>
  )
}
