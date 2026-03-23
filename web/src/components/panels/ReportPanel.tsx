import { useState, useEffect } from 'react'
import { useReportStore, type ReportEntry } from '../../stores/reportStore'

const FORMAT_BADGES: Record<string, { label: string; color: string }> = {
  pdf: { label: 'PDF', color: 'bg-red-100 text-red-700' },
  docx: { label: 'DOCX', color: 'bg-blue-100 text-blue-700' },
  xlsx: { label: 'XLSX', color: 'bg-green-100 text-green-700' },
  md: { label: 'MD', color: 'bg-gray-100 text-gray-700' },
}

export function ReportPanel() {
  const { reports } = useReportStore()

  return (
    <div className="flex flex-col h-full bg-white border-l">
      {/* 헤더 */}
      <div className="px-4 py-3 border-b bg-gray-50">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
          <span>📋</span> 보고서
        </h2>
        <p className="text-xs text-gray-500 mt-1">
          생성된 보고서 목록
        </p>
      </div>

      {/* 보고서 목록 */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {reports.length === 0 && (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <div className="text-4xl mb-3">📄</div>
            <p className="text-sm text-gray-400">아직 생성된 보고서가 없습니다</p>
            <p className="text-xs text-gray-300 mt-1">채팅에서 보고서를 요청해보세요</p>
          </div>
        )}

        {reports.map((report) => (
          <ReportCard key={report.id} report={report} />
        ))}
      </div>

      {/* 하단 정보 */}
      <div className="px-4 py-2 border-t bg-gray-50">
        <p className="text-xs text-gray-400">
          {reports.length}개 보고서
        </p>
      </div>
    </div>
  )
}

function ReportCard({ report }: { report: ReportEntry }) {
  const { updateReport } = useReportStore()
  const [filename, setFilename] = useState(report.filename)
  const [isDownloading, setIsDownloading] = useState(false)

  // report.filename이 외부에서 변경되면 로컬 state 동기화
  useEffect(() => {
    setFilename(report.filename)
  }, [report.filename])

  const badge = FORMAT_BADGES[report.format] || FORMAT_BADGES.md
  const createdTime = new Date(report.createdAt).toLocaleTimeString('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
  })

  const handleDownload = async () => {
    const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
    setIsDownloading(true)

    try {
      const filenameBase = filename.includes('.') ? filename.split('.')[0] : filename
      const url = `${API_URL}/api/report/${report.reportId}/download?filename=${encodeURIComponent(filenameBase)}&format=${report.format}`
      const response = await fetch(url)
      if (!response.ok) { alert('다운로드에 실패했습니다'); return }

      const blob = await response.blob()
      const downloadUrl = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = downloadUrl

      const contentDisposition = response.headers.get('Content-Disposition')
      let downloadFilename = `${filenameBase}.${report.format}`
      if (contentDisposition) {
        const match = contentDisposition.match(/filename\*?=['"]?(?:UTF-\d['"]*)?([^;\r\n"']*)['"]?;?/)
        if (match?.[1]) downloadFilename = decodeURIComponent(match[1])
      }

      a.download = downloadFilename
      a.click()
      URL.revokeObjectURL(downloadUrl)
    } catch (error) {
      console.error('다운로드 오류:', error)
      alert('다운로드 중 오류가 발생했습니다')
    } finally {
      setIsDownloading(false)
    }
  }

  const handleFilenameChange = (newFilename: string) => {
    setFilename(newFilename)
    updateReport(report.reportId, report.format, { filename: newFilename })
  }

  return (
    <div className="bg-white border rounded-lg p-3 shadow-sm hover:shadow-md transition">
      {/* 제목 + 뱃지 */}
      <div className="flex items-start justify-between mb-2">
        <h3 className="text-sm font-medium text-gray-800 flex-1 truncate pr-2">
          {report.title}
        </h3>
        <div className="flex items-center gap-1 shrink-0">
          {report.version > 1 && (
            <span className="text-xs px-1.5 py-0.5 rounded-full font-medium bg-purple-100 text-purple-700">
              v{report.version}
            </span>
          )}
          <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${badge.color}`}>
            {badge.label}
          </span>
        </div>
      </div>

      {/* 생성 시각 */}
      <p className="text-xs text-gray-400 mb-2">🕐 {createdTime}</p>

      {/* 파일명 입력 */}
      <div className="mb-2">
        <input
          type="text"
          value={filename}
          onChange={(e) => handleFilenameChange(e.target.value)}
          className="w-full px-2 py-1.5 text-xs border border-gray-200 rounded focus:outline-none focus:border-blue-400"
          placeholder="파일명"
        />
        <p className="text-xs text-gray-400 mt-0.5 font-mono">
          {filename}.{report.format}
        </p>
      </div>

      {/* 다운로드 버튼 */}
      <button
        onClick={handleDownload}
        disabled={isDownloading}
        className="w-full px-3 py-2 bg-blue-600 text-white text-xs rounded-lg hover:bg-blue-700 transition flex items-center justify-center gap-1 font-medium disabled:bg-gray-300 disabled:cursor-not-allowed"
      >
        {isDownloading ? (
          <>
            <span className="animate-spin">⏳</span>
            <span>다운로드 중...</span>
          </>
        ) : (
          <>
            <span>⬇️</span>
            <span>다운로드</span>
          </>
        )}
      </button>
    </div>
  )
}
