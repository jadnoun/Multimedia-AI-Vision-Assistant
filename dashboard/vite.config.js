
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backendTarget =
  process.env.DASHBOARD_BACKEND_TARGET || 'http://127.0.0.1:8000'

// Temporary local session bridge for development.
// This is separate from Jad's FastAPI routes.
function sessionBridge() {
  let activeSessionId = null

  return {
    name: 'ai-vision-session-bridge',

    configureServer(server) {
      server.middlewares.use('/session-bridge', async (req, res, next) => {
        const respond = (code, data) => {
          res.statusCode = code
          res.setHeader('Content-Type', 'application/json')
          res.setHeader('Cache-Control', 'no-store')
          res.end(JSON.stringify(data))
        }

        if (req.url !== '/') {
          next()
          return
        }

        if (req.method === 'GET') {
          respond(200, { session_id: activeSessionId })
          return
        }

        if (req.method !== 'POST' && req.method !== 'DELETE') {
          respond(405, { error: 'Method not allowed' })
          return
        }

        const bridgeKey = process.env.SESSION_BRIDGE_KEY

        if (!bridgeKey || req.headers['x-session-bridge-key'] !== bridgeKey) {
          respond(403, { error: 'Unauthorized bridge request' })
          return
        }

        try {
          let body = ''

          for await (const chunk of req) {
            body += chunk.toString()
            if (body.length > 4096) {
              respond(413, { error: 'Request too large' })
              return
            }
          }

          const data = JSON.parse(body)
          const id = data.session_id

          if (
            typeof id !== 'string' ||
            !/^session_[a-zA-Z0-9_-]{1,128}$/.test(id)
          ) {
            respond(400, { error: 'Invalid session ID' })
            return
          }

          if (req.method === 'POST') {
            activeSessionId = id
          } else if (activeSessionId === id) {
            activeSessionId = null
          }

          respond(200, { session_id: activeSessionId })
        } catch {
          respond(400, { error: 'Invalid JSON request' })
        }
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), sessionBridge()],

  server: {
    // Allows Flutter on the Motorola to reach this local bridge.
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,

    proxy: {
      '/api': {
        target: backendTarget,
        changeOrigin: true,
      },
    },
  },
})
