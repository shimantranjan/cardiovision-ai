import { lazy, StrictMode, Suspense } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource-variable/inter/wght.css'
import '@fontsource-variable/manrope/wght.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import { AppShell } from './components/layout/AppShell'
import { ToastProvider, Waiting } from './ui'
import './styles.css'

const Overview = lazy(() => import('./research').then(module => ({ default: module.Overview })))
const DatasetPage = lazy(() => import('./research').then(module => ({ default: module.DatasetPage })))
const Performance = lazy(() => import('./research').then(module => ({ default: module.Performance })))
const System = lazy(() => import('./research').then(module => ({ default: module.System })))
const Studio = lazy(() => import('./studio').then(module => ({ default: module.Studio })))
const ExplanationLab = lazy(() => import('./studio').then(module => ({ default: module.ExplanationLab })))
const HistoryPage = lazy(() => import('./studio').then(module => ({ default: module.HistoryPage })))
const Reports = lazy(() => import('./studio').then(module => ({ default: module.Reports })))
const VascularLab = lazy(() => import('./studio').then(module => ({ default: module.VascularLab })))
const Training = lazy(() => import('./training').then(module => ({ default: module.Training })))

function App() {
  return <AppShell>
    <Suspense fallback={<Waiting />}>
      <Routes>
        <Route index element={<Overview />} />
        <Route path="analysis" element={<Studio />} />
        <Route path="explainability" element={<ExplanationLab />} />
        <Route path="vascular" element={<VascularLab />} />
        <Route path="performance" element={<Performance />} />
        <Route path="dataset" element={<DatasetPage />} />
        <Route path="training" element={<Training />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="reports" element={<Reports />} />
        <Route path="settings" element={<System />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  </AppShell>
}

const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 20_000 } } })

ReactDOM.createRoot(document.getElementById('root')!).render(
  <StrictMode><QueryClientProvider client={client}><ToastProvider>
    <BrowserRouter><App /></BrowserRouter>
  </ToastProvider></QueryClientProvider></StrictMode>,
)
