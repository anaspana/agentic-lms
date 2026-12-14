import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import { AutomatorProvider } from './automation/Automator.jsx'
import { MessagesProvider, SessionProvider } from './context.jsx'
import './styles.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <MessagesProvider>
        <SessionProvider>
          <AutomatorProvider>
            <App />
          </AutomatorProvider>
        </SessionProvider>
      </MessagesProvider>
    </BrowserRouter>
  </StrictMode>,
)
