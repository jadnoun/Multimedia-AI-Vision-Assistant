// The only routes used here are IMPLEMENTED in API Contract v1.6.
async function readJson(response) {
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* The API can return plain-text errors. */ }
    throw new Error(detail)
  }
  return response.json()
}

export async function getFrames(sessionId, limit = 30) {
  const params = new URLSearchParams({ session_id: sessionId, limit: String(limit) })
  const data = await readJson(await fetch(`/api/v1/frames?${params}`, { cache: 'no-store' }))
  if (!Array.isArray(data.items)) throw new Error('Unexpected frames response')
  return data.items
}

export function frameImageUrl(sessionId, frameId) {
  return `/api/v1/frames/${encodeURIComponent(frameId)}/image?${new URLSearchParams({ session_id: sessionId })}`
}

export async function searchFrames(sessionId, query) {
  const data = await readJson(await fetch('/api/v1/frames/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, query: query.trim(), limit: 10 }),
  }))
  if (!Array.isArray(data.items)) throw new Error('Unexpected search response')
  return data.items
}

export async function askQuestion(sessionId, question, language) {
  const data = await readJson(await fetch('/api/v1/questions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, question: question.trim(), language }),
  }))
  if (typeof data.answer !== 'string' || !Array.isArray(data.frame_ids)) {
    throw new Error('Unexpected question response')
  }
  return data
}
