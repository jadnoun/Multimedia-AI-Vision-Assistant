import { useCallback, useEffect, useRef, useState } from 'react'
import { getDashboardStatus } from './services/statusService'
import { askQuestion, frameImageUrl, getFrames, searchFrames } from './services/frameService'
import './App.css'

// MediaMTX's tested browser player is compatible with the project's planned WHEP playback.
// 127.0.0.1 is correct when Chrome and MediaMTX run on the same Windows laptop.
const CAMERA_URL = import.meta.env.VITE_MEDIAMTX_PLAYER_URL || 'http://127.0.0.1:8889/camera/'

function fmtDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

function StatusDot({ ok }) {
  return <span className={`status-dot ${ok ? 'good' : 'bad'}`} aria-hidden="true" />
}

function Metric({ title, value, detail, state }) {
  return (
    <article className="metric-card">
      <span className="metric-title">{title}</span>
      <strong className="metric-value">
        {state !== undefined && <StatusDot ok={state} />}
        {value}
      </strong>
      <span className="metric-detail">{detail}</span>
    </article>
  )
}

function App() {
  const [page, setPage] = useState('overview')
  const [playerVersion, setPlayerVersion] = useState(0)
  const [status, setStatus] = useState(null)
  const [statusError, setStatusError] = useState('')
  const [lastChecked, setLastChecked] = useState(null)
  const [sessionDraft, setSessionDraft] = useState('')
  const [sessionId, setSessionId] = useState('')
  const [sessionSource, setSessionSource] = useState('manual')
  const selectedSessionRef = useRef({ id: '', source: 'manual' })
  const [frames, setFrames] = useState([])
  const [framesBusy, setFramesBusy] = useState(false)
  const [framesError, setFramesError] = useState('')
  const [framesLoaded, setFramesLoaded] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchActive, setSearchActive] = useState(false)
  const [question, setQuestion] = useState('')
  const [language, setLanguage] = useState('en')
  const [asking, setAsking] = useState(false)
  const [questionError, setQuestionError] = useState('')
  const [localAnswers, setLocalAnswers] = useState([])

  const refreshStatus = useCallback(async () => {
    try {
      const result = await getDashboardStatus()
      setStatus(result)
      setStatusError('')
    } catch (error) {
      setStatus(null)
      setStatusError(error.message || 'Backend is unavailable')
    } finally {
      setLastChecked(new Date())
    }
  }, [])

  useEffect(() => {
    refreshStatus()
    const timer = window.setInterval(refreshStatus, 15000)
    return () => window.clearInterval(timer)
  }, [refreshStatus])

  const loadFrames = useCallback(async (id, query = '') => {
    if (!id) return
    setFramesBusy(true)
    setFramesError('')
    try {
      const result = query ? await searchFrames(id, query) : await getFrames(id)
      setFrames(result)
      setSearchActive(Boolean(query))
      setFramesLoaded(true)
    } catch (error) {
      setFrames([])
      setFramesError(error.message || 'Could not load saved frames')
      setFramesLoaded(true)
    } finally {
      setFramesBusy(false)
    }
  }, [])



  function connectSession(event) {
    event.preventDefault()

    const id = sessionDraft.trim()
    if (!id) return

    // Manual session selection remains available as a fallback.
    selectedSessionRef.current = { id, source: 'manual' }
    setSessionSource('manual')
    setSessionId(id)
    setFrames([])
    setFramesLoaded(false)
    setFramesError('')
    setLocalAnswers([])
    setQuestionError('')
    setSearchActive(false)
    setSearchQuery('')
    loadFrames(id)
  }


  // Follow the real phone session through the local Vite bridge.
  useEffect(() => {
    let cancelled = false
    let checking = false
    let previousPhoneSessionId

    async function checkPhoneSession() {
      if (checking) return
      checking = true

      try {
        const response = await fetch('/session-bridge', { cache: 'no-store' })
        if (!response.ok) return
        const data = await response.json()
        if (cancelled) return

        const phoneSessionId =
          typeof data.session_id === 'string' &&
          /^session_[a-zA-Z0-9_-]+$/.test(data.session_id)
            ? data.session_id
            : null

        // Do not reload frames every 3 seconds when the session is unchanged.
        if (phoneSessionId === previousPhoneSessionId) return
        previousPhoneSessionId = phoneSessionId

        if (phoneSessionId) {
          selectedSessionRef.current = { id: phoneSessionId, source: 'automatic' }
          setSessionDraft(phoneSessionId)
          setSessionId(phoneSessionId)
          setSessionSource('automatic')
          setFrames([])
          setFramesLoaded(false)
          setFramesError('')
          setLocalAnswers([])
          setQuestionError('')
          setSearchActive(false)
          setSearchQuery('')
          loadFrames(phoneSessionId)
        } else if (selectedSessionRef.current.source === 'automatic') {
          // The phone ended this session; preserve any manually selected session.
          selectedSessionRef.current = { id: '', source: 'manual' }
          setSessionDraft('')
          setSessionId('')
          setSessionSource('manual')
          setFrames([])
          setFramesLoaded(false)
          setFramesError('')
          setLocalAnswers([])
          setQuestionError('')
          setSearchActive(false)
          setSearchQuery('')
        }
      } catch (error) {
        // The bridge is optional: dashboard and manual entry remain usable.
        console.debug('Session bridge temporarily unavailable:', error)
      } finally {
        checking = false
      }
    }

    checkPhoneSession()
    const interval = window.setInterval(checkPhoneSession, 3000)
    return () => {
      cancelled = true
      window.clearInterval(interval)
    }
  }, [loadFrames])

  // Newly processed frames may arrive after the phone creates its session.
  // Refresh only the automatically selected unfiltered frame list.
  useEffect(() => {
    if (!sessionId || sessionSource !== 'automatic' || searchActive) return
    const interval = window.setInterval(() => loadFrames(sessionId), 6000)
    return () => window.clearInterval(interval)
  }, [sessionId, sessionSource, searchActive, loadFrames])

  async function submitQuestion(event) {
    event.preventDefault()
    if (!sessionId || !question.trim() || asking) return
    setAsking(true)
    setQuestionError('')
    const submittedQuestion = question.trim()
    try {
      const response = await askQuestion(sessionId, submittedQuestion, language)
      setLocalAnswers((current) => [{ question: submittedQuestion, ...response }, ...current])
      setQuestion('')
    } catch (error) {
      setQuestionError(error.message || 'Could not answer the question')
    } finally {
      setAsking(false)
    }
  }

  const backendOnline = status?.backend === 'running'
  const databaseOnline = status?.database === 'connected'

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">AI</div>
          <div><strong>Vision Assistant</strong><small>Monitoring console</small></div>
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav className="nav-links" aria-label="Dashboard sections">
          <button className={page === 'overview' ? 'selected' : ''} onClick={() => setPage('overview')}>◫ <span>Overview</span></button>
          <button className={page === 'frames' ? 'selected' : ''} onClick={() => setPage('frames')}>▦ <span>Saved frames</span></button>
          <button className={page === 'questions' ? 'selected' : ''} onClick={() => setPage('questions')}>◎ <span>Ask AI</span></button>
        </nav>
        <div className="sidebar-foot">
          <span className="eyebrow">SYSTEM</span>
          <div className="sidebar-status"><StatusDot ok={backendOnline} /> {backendOnline ? 'Backend reachable' : 'Backend offline'}</div>
          <small>Video playback uses MediaMTX separately from FastAPI.</small>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div><span className="eyebrow">MULTIMEDIA DATABASE</span><h1>AI Vision Assistant</h1><p>Live monitoring and visual memory</p></div>
          <div className="topbar-tools">
            <span className="mode-label">Local deployment</span>
            <button className="button subtle" onClick={refreshStatus} type="button">↻ Refresh status</button>
          </div>
        </header>

        <form className="session-bar" onSubmit={connectSession}>
          <div className="session-text"><strong>Active session</strong><small>Automatically follows the Motorola session. Manual entry remains available as a backup.</small></div>
          <label className="sr-only" htmlFor="session-id">Session ID</label>
          <input id="session-id" value={sessionDraft} onChange={(event) => setSessionDraft(event.target.value)} placeholder="session_..." autoComplete="off" />
          <button className="button primary" type="submit">Load session</button>
        </form>
        {sessionId && <div className="session-confirm">Selected session ({sessionSource === 'automatic' ? 'Motorola · automatic' : 'manual'}): <code>{sessionId}</code> · Selecting an ID does not verify its existence until an API call succeeds.</div>}

        {page === 'overview' && <>
          <section className="section-heading"><div><span className="eyebrow">LIVE VIEW</span><h2>Camera feed</h2></div><span className="section-description">MediaMTX WebRTC player</span></section>
          <section className="video-panel">
            <div className="video-toolbar"><span className="video-title"><span className="live-light" /> Motorola camera</span><button className="button subtle" type="button" onClick={() => setPlayerVersion((old) => old + 1)}>↻ Reconnect video</button></div>
            <div className="video-frame"><iframe key={playerVersion} src={CAMERA_URL} title="MediaMTX live camera player" allow="autoplay; fullscreen" allowFullScreen /></div>
            <div className="video-caption">Live video comes directly from MediaMTX. This panel does not indicate whether AI frame processing is running.</div>
          </section>
          <section className="section-heading compact"><div><span className="eyebrow">SYSTEM HEALTH</span><h2>Service overview</h2></div><span className="section-description">{lastChecked ? `Last checked ${lastChecked.toLocaleTimeString()}` : 'Checking...'}</span></section>
          <div className="metrics-grid">
            <Metric title="AI backend" value={status ? status.backend : 'Offline / unavailable'} detail="FastAPI service" state={backendOnline} />
            <Metric title="Database" value={status ? status.database : 'Unknown'} detail="PostgreSQL connection" state={databaseOnline} />
            <Metric title="Session records" value={status?.active_sessions ?? '—'} detail="Total saved session rows; not live viewers" />
            <Metric title="Visual memory" value={status ? `${status.retention_minutes} min` : '—'} detail="Saved-frame retention policy" />
          </div>
          {statusError && <p className="notice" role="status">FastAPI status unavailable: {statusError}. The camera player can still work independently.</p>}
          <div className="next-actions"><button className="text-link" onClick={() => setPage('frames')}>Explore saved frames →</button><button className="text-link" onClick={() => setPage('questions')}>Ask a visual question →</button></div>
        </>}

        {page === 'frames' && <>
          <section className="section-heading"><div><span className="eyebrow">VISUAL MEMORY</span><h2>Saved frames</h2></div><span className="section-description">Latest 30 retained frames · newest first</span></section>
          <section className="content-panel">
            <form className="filter-row" onSubmit={(event) => { event.preventDefault(); loadFrames(sessionId, searchQuery.trim()) }}>
              <label htmlFor="frame-search">Search by visual description</label>
              <input id="frame-search" value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="e.g. a red backpack" maxLength={500} />
              <button className="button primary" disabled={!sessionId || framesBusy} type="submit">{framesBusy ? 'Loading...' : searchQuery.trim() ? 'Find frames' : 'Show latest'}</button>
              <button className="button subtle" disabled={!sessionId || framesBusy} type="button" onClick={() => { setSearchQuery(''); loadFrames(sessionId) }}>↻ Refresh</button>
            </form>
            <p className="helper">Frames are supplied by FastAPI and retained for approximately 30 minutes. Search ranks frames by similarity; it does not confirm that a detected object is present.</p>
            {!sessionId && <div className="empty-state">Start streaming on the Motorola, or enter a real session ID above.</div>}
            {framesError && <div className="notice" role="alert">{framesError}</div>}
            {sessionId && !framesBusy && framesLoaded && !framesError && frames.length === 0 && <div className="empty-state">No {searchActive ? 'matching' : 'retained'} frames returned for this session.</div>}
            {frames.length > 0 && <div className="frame-grid">{frames.map((frame) => <article className="frame-card" key={frame.frame_id}>
              <img src={frameImageUrl(sessionId, frame.frame_id)} alt={`Stored camera frame ${frame.frame_id}`} loading="lazy" />
              <div className="frame-info"><strong>Frame #{frame.frame_id}</strong><small>{fmtDate(frame.timestamp)}</small>
              <p><span className="light-label">Objects:</span> {frame.objects?.length ? frame.objects.map((item) => item.name).join(', ') : 'None detected'}</p>
              <p><span className="light-label">Detected text:</span> {frame.ocr_text || 'None'}</p>
              {typeof frame.cosine_similarity === 'number' && <p><span className="light-label">Similarity:</span> {frame.cosine_similarity.toFixed(3)} (not a confidence score)</p>}</div>
            </article>)}</div>}
          </section>
        </>}

        {page === 'questions' && <>
          <section className="section-heading"><div><span className="eyebrow">AI ASSISTANCE</span><h2>Ask about saved visual memory</h2></div><span className="section-description">Gemini answer via FastAPI</span></section>
          <section className="content-panel">
            <p className="helper question-helper">This sends a typed question using the selected session. The backend chooses an eligible saved frame; answers may describe an older frame and must not be treated as guaranteed live-scene or safety information.</p>
            <form className="question-form" onSubmit={submitQuestion}>
              <label htmlFor="question">Your question</label>
              <textarea id="question" rows={3} maxLength={500} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="What objects are visible in the saved images?" />
              <div className="question-actions"><label htmlFor="language">Answer language</label><select id="language" value={language} onChange={(event) => setLanguage(event.target.value)}><option value="en">English</option><option value="fr">Français</option></select><button className="button primary" type="submit" disabled={!sessionId || asking || !question.trim()}>{asking ? 'Asking...' : 'Ask AI'}</button></div>
            </form>
            {!sessionId && <div className="empty-state">Enter a real session ID above before asking a question.</div>}
            {questionError && <div className="notice" role="alert">{questionError}</div>}
          </section>
          <section className="section-heading compact"><div><span className="eyebrow">THIS BROWSER ONLY</span><h2>Questions asked here</h2></div></section>
          <section className="content-panel">
            <p className="helper">These answers exist only in this open dashboard page. The current API contract does not provide a GET question-history endpoint, so questions asked on the phone cannot be retrieved here automatically.</p>
            {localAnswers.length === 0 ? <div className="empty-state">No dashboard questions yet.</div> : <div className="answer-list">{localAnswers.map((entry, i) => <article className="answer-card" key={`${entry.created_at}-${i}`}><div className="answer-meta">{fmtDate(entry.created_at)} · {entry.language?.toUpperCase()} · {entry.uncertain ? 'Uncertain answer' : 'AI answer'}</div><strong>Q: {entry.question}</strong><p>A: {entry.answer}</p><small>Evidence frame IDs: {entry.frame_ids.length ? entry.frame_ids.join(', ') : 'None'}</small></article>)}</div>}
          </section>
        </>}
        <footer className="footer">AI Vision Assistant · Multimedia Database Project</footer>
      </main>
    </div>
  )
}

export default App
