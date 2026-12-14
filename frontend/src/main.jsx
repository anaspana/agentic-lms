import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import { MessagesProvider, SessionProvider } from './context.jsx'
import './styles.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <MessagesProvider>
        <SessionProvider>
          <App />
        </SessionProvider>
      </MessagesProvider>
    </BrowserRouter>
  </StrictMode>,
)
