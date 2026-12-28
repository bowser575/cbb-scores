import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router-dom'
import '@fontsource-variable/inter'
import './styles.css'
import { router } from './App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* Finish each address change right away, so a quick second click builds on the first. */}
    <RouterProvider router={router} useTransitions={false} />
  </StrictMode>,
)
