import { useState, useEffect } from 'react'

export interface ToolInfo {
  name: string
  description: string
}

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export function useTools() {
  const [tools, setTools] = useState<ToolInfo[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function fetchTools() {
      try {
        const response = await fetch(`${API_URL}/api/tools`)
        if (!response.ok) throw new Error('Tool 목록 조회 실패')
        const data = await response.json()
        if (!cancelled) {
          setTools(data.tools || [])
          setError(null)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Tool 목록 조회 실패')
        }
      } finally {
        if (!cancelled) setIsLoading(false)
      }
    }

    fetchTools()
    return () => { cancelled = true }
  }, [])

  return { tools, isLoading, error }
}
