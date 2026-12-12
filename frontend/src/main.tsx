import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { LanguageProvider } from './localization/i18n'
import { SessionProvider } from './app/session'
import { App } from './routes/App'
import './styles/base.css'

const query = new QueryClient({ defaultOptions: {
  queries: { retry:false, staleTime:15_000 },
  mutations: { retry:false },
} })
createRoot(document.getElementById('root')!).render(
  <BrowserRouter><QueryClientProvider client={query}><LanguageProvider>
    <SessionProvider><App/></SessionProvider>
  </LanguageProvider></QueryClientProvider></BrowserRouter>,
)
