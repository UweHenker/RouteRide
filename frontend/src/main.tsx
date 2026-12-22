import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { applyTheme, initialTheme } from './features/theme'
// #229: Inter (SIL OFL 1.1) as a local web font, weights 100-900 in one variable file per script.
import '@fontsource-variable/inter/wght.css'
import './style.css'

// Before the first render, so the stored colour scheme shows without a flash (#203).
applyTheme(initialTheme())
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
