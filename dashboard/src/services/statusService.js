// API Contract v1.6: GET /api/v1/status.
// Relative URLs are routed to FastAPI by the Vite development proxy.
export async function getDashboardStatus() {
  const response = await fetch('/api/v1/status', { cache: 'no-store' })
  if (!response.ok) throw new Error(`Backend returned HTTP ${response.status}`)
  const data = await response.json()
  if (
    typeof data.backend !== 'string' ||
    !['connected', 'disconnected'].includes(data.database) ||
    typeof data.retention_minutes !== 'number' ||
    !(Number.isInteger(data.active_sessions) || data.active_sessions === null)
  ) {
    throw new Error('Unexpected response from /api/v1/status')
  }
  return data
}
