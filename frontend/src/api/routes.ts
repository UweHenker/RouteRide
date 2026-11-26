export const MAX_GPX_BYTES = 20 * 1024 * 1024

export interface ImportResult {
  name: string
  track_count: number
  segment_count: number
  point_count: number
  warnings: { code: string; message: string; count: number }[]
  stored: false
}

export async function importGPX(file: File, signal: AbortSignal): Promise<ImportResult> {
  if (file.size > MAX_GPX_BYTES) throw new Error('Die GPX-Datei darf höchstens 20 MiB groß sein.')
  const response = await fetch('/api/v1/routes', {
    method: 'POST', headers: { 'Content-Type': 'application/gpx+xml' }, body: file,
    signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
  })
  const data: unknown = await response.json()
  if (!response.ok) {
    const detail = (data as { detail?: { message?: unknown } })?.detail
    throw new Error(typeof detail?.message === 'string'
      ? detail.message : 'Die GPX-Datei konnte nicht eingelesen werden.')
  }
  if (typeof data !== 'object' || data === null) throw new Error('Ungültige Importantwort.')
  const result = data as Record<string, unknown>
  if (typeof result.name !== 'string' || result.stored !== false
    || ['track_count', 'segment_count', 'point_count'].some(key =>
      typeof result[key] !== 'number' || !Number.isInteger(result[key]) || result[key] < 0)
    || !Array.isArray(result.warnings)
    || result.warnings.some(item => typeof item !== 'object' || item === null
      || typeof item.code !== 'string' || typeof item.message !== 'string'
      || !Number.isInteger(item.count) || item.count < 0)) {
    throw new Error('Ungültige Importantwort.')
  }
  return data as ImportResult
}
