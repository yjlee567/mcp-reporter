import { create } from 'zustand'

export interface ReportEntry {
  id: string
  reportId: string
  title: string
  filename: string
  format: string
  version: number
  createdAt: number
}

interface ReportState {
  reports: ReportEntry[]
  addReport: (report: Omit<ReportEntry, 'id' | 'createdAt'>) => void
  updateReport: (reportId: string, format: string, updates: Partial<Pick<ReportEntry, 'filename' | 'format' | 'title'>>) => void
  removeReport: (reportId: string) => void
  clearReports: () => void
}

export const useReportStore = create<ReportState>((set) => ({
  reports: [],

  addReport: (report) => set((state) => {
    // 같은 reportId + 같은 format이면 업데이트, 다른 format이면 별도 카드 추가
    const existing = state.reports.find(
      r => r.reportId === report.reportId && r.format === report.format
    )
    if (existing) {
      return {
        reports: state.reports.map(r =>
          r.reportId === report.reportId && r.format === report.format
            ? { ...r, ...report }
            : r
        ),
      }
    }
    return {
      reports: [
        ...state.reports,
        {
          ...report,
          id: crypto.randomUUID(),
          createdAt: Date.now(),
        },
      ],
    }
  }),

  updateReport: (reportId, format, updates) => set((state) => ({
    reports: state.reports.map(r =>
      r.reportId === reportId && r.format === format ? { ...r, ...updates } : r
    ),
  })),

  removeReport: (reportId) => set((state) => ({
    reports: state.reports.filter(r => r.reportId !== reportId),
  })),

  clearReports: () => set({ reports: [] }),
}))
