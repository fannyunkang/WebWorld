// Run the existing production client with its local interview backend.
import path from 'node:path'
import { pathToFileURL } from 'node:url'

import { fileURLToPath } from 'node:url'
const sibling = fileURLToPath(new URL('../../../../lnxx-hr-agent/', import.meta.url))
const root = path.join(process.env.HR_AGENT_REPO || sibling, 'frontend')
const entry = path.join(root, 'node_modules/vite/dist/node/index.js')
const { preview } = await import(pathToFileURL(entry).href)
const server = await preview({
  root,
  configFile: false,
  preview: {
    host: '127.0.0.1',
    port: 8767,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:18481',
        changeOrigin: true,
        configure(proxy) {
          proxy.on('proxyReq', (outgoing, incoming) => {
            if (incoming.headers.origin === 'http://127.0.0.1:8767') {
              outgoing.setHeader('origin', 'http://127.0.0.1:18481')
            }
          })
        }
      }
    }
  }
})
server.printUrls()
