import React from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { OverviewPage } from './pages/OverviewPage'
import { SignalsExplorerPage } from './pages/SignalsExplorerPage'
import { BacktestPage } from './pages/BacktestPage'
import { ValidationPage } from './pages/ValidationPage'
import { ConfigLabPage } from './pages/ConfigLabPage'

export function App() {
  return (
    <BrowserRouter>
      <AppShell>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/signals" element={<SignalsExplorerPage />} />
          <Route path="/backtest" element={<BacktestPage />} />
          <Route path="/validation" element={<ValidationPage />} />
          <Route path="/config" element={<ConfigLabPage />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  )
}

export default App
