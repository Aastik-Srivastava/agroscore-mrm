import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import {
  keepPreviousData,
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query'
import { WorkbenchProvider } from './context/WorkbenchContext'
import App from './App'
import './index.css'

const client = new QueryClient({
  defaultOptions: {
    queries: {
      placeholderData: keepPreviousData,
      staleTime: 60000,
      retry: false,
      refetchOnWindowFocus: false,
    },
  },
})
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <WorkbenchProvider>
        <App />
      </WorkbenchProvider>
    </QueryClientProvider>
  </StrictMode>,
)
