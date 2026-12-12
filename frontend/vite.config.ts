import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import ssl from '@vitejs/plugin-basic-ssl'
import tailwind from '@tailwindcss/vite'

const target = process.env.ERP_BACKEND_ORIGIN ?? 'http://127.0.0.1:5000'
const tlsDirectory = process.env.LOCALAPPDATA
  ? join(process.env.LOCALAPPDATA, 'ShreeMilkBank', 'loopback-tls')
  : undefined
const certPath = tlsDirectory && join(tlsDirectory, 'localhost.pem')
const keyPath = tlsDirectory && join(tlsDirectory, 'localhost-key.pem')
const https = certPath && keyPath && existsSync(certPath) && existsSync(keyPath)
  ? { cert: readFileSync(certPath), key: readFileSync(keyPath) }
  : undefined

export default defineConfig({
  plugins: [react(), tailwind(), ...https ? [] : [ssl()]],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, https, proxy: { '/api': { target }, '/health': { target } } },
})
