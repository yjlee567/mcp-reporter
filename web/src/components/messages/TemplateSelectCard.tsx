import { useState } from 'react'
import type { SectionOption } from '../../types/messages'

interface TemplateCustomizeProps {
  content: string
  sections: SectionOption[]
  onSubmit: (selectedSections: string[]) => void
  isDisabled?: boolean
}

export function TemplateSelectCard({ content, sections, onSubmit, isDisabled = false }: TemplateCustomizeProps) {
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
                  isSelected ? 'bg-blue-500 border-blue-500' : 'bg-white border-gray-300'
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
        <div className="text-xs text-gray-500 mb-3">선택된 섹션: {selectedSections.length}개</div>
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
