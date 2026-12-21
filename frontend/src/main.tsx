import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { applyTheme, initialTheme } from './features/theme'
import './style.css'

// Before the first render, so the stored colour scheme shows without a flash (#203).
applyTheme(initialTheme())
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
