import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Workspace } from './pages/Workspace'
import { initializeBackend } from './api/client'
import './style.css'

const root = createRoot(document.getElementById('root')!)
async function start() {
  root.render(<main className="workspace"><p role="status">正在连接本机工作台…</p></main>)
  try {
    await initializeBackend()
    root.render(<StrictMode><Workspace /></StrictMode>)
  } catch (error) {
    root.render(<main className="workspace">
      <h1>本机服务未就绪</h1><p role="alert">{String(error)}</p>
      <button className="secondary" onClick={() => void start()}>重新连接</button>
    </main>)
  }
}
void start()
