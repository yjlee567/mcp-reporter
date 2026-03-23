import { useState, useEffect } from 'react'

interface FileReadyCardProps {
  reportId: string
  suggestedFilename: string
  format: string
  content: string
  onDownload: (reportId: string, filename: string, format?: string) => void
  onRename: (newFilename: string) => void
}

export function FileReadyCard({ reportId, suggestedFilename, format, content, onDownload, onRename }: FileReadyCardProps) {
  const filenameWithoutExt = suggestedFilename.includes('.')
    ? suggestedFilename.split('.')[0]
    : suggestedFilename

  const [filename, setFilename] = useState(filenameWithoutExt)

  useEffect(() => {
    const newFilename = suggestedFilename.includes('.')
      ? suggestedFilename.split('.')[0]
      : suggestedFilename
    setFilename(newFilename)
  }, [suggestedFilename])

  const handleRename = () => {
    const trimmed = filename.trim()
    if (trimmed && trimmed !== filenameWithoutExt) {
      onRename(trimmed)
    }
  }

  return (
    <div className="space-y-4">
      <div className="text-center pb-3 border-b border-blue-200">
        <div className="text-4xl mb-2">📄</div>
        <p className="text-sm text-gray-700 font-medium">{content}</p>
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">파일명:</label>
        <input
          type="text"
          value={filename}
          onChange={(e) => setFilename(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') handleRename() }}
          className="w-full px-4 py-2 border-2 border-gray-300 rounded-lg focus:outline-none focus:border-blue-500 text-sm"
          placeholder="파일명을 입력하세요 (확장자 제외)"
        />
        <p className="text-xs text-gray-500 mt-1">
          다운로드 파일명: <span className="font-mono font-semibold">{filename}.{format}</span>
        </p>
      </div>
      <div className="flex gap-2">
        <button
          onClick={() => onDownload(reportId, filename.trim(), format)}
          className="flex-1 px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm"
        >
          <span>⬇️</span><span>다운로드</span>
        </button>
        <button
          onClick={handleRename}
          disabled={!filename.trim() || filename.trim() === filenameWithoutExt}
          className="px-4 py-3 bg-green-600 text-white rounded-lg hover:bg-green-700 transition flex items-center justify-center space-x-2 font-medium shadow-sm disabled:bg-gray-300 disabled:cursor-not-allowed"
        >
          <span>✏️</span><span>파일명 변경</span>
        </button>
      </div>
    </div>
  )
}
