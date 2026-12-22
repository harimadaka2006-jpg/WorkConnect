import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/noto-sans/400.css'
import '@fontsource/noto-sans/600.css'
import '@fontsource/noto-sans/700.css'
import '@fontsource/noto-sans-telugu/400.css'
import '@fontsource/noto-sans-telugu/600.css'
import '@fontsource/noto-sans-devanagari/400.css'
import '@fontsource/noto-sans-devanagari/600.css'
import './index.css'
import { i18nReady } from './i18n'
import { applyTheme, readTheme } from './lib/theme'
import { App } from './app/App'
import { registerServiceWorker } from './lib/pwa'

applyTheme(readTheme())
registerServiceWorker()

// Wait for the saved language (a small file) so the first paint is already in it.
void i18nReady.then(() =>
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  ),
)
