import { useRef, useState } from 'react'
import { api, explain } from '../api/client'
import type { AgentInput } from '../types/api'

export function Inbox({
  busy,
  start,
  chat = false,
}: {
  busy: boolean
  start: (v: AgentInput) => boolean | Promise<boolean>
  chat?: boolean
}) {
  const [text, setText] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const receipts = useRef(new WeakMap<File, string>())
  const locked = uploading || busy
  function add(incoming: File[]) {
    if (locked || !incoming.length) return
    let message = ''
    const next = [...files]
    for (const f of incoming) {
      if (next.length >= 8) {
        message = '每次最多提交 8 份文件。'
        break
      }
      if (f.size > 20 * 1024 ** 2 || !/\.(txt|csv|pdf|docx|xlsx|zip|webp|png|jpe?g)$/i.test(f.name)) {
        message = f.name + ' 未添加。请选择 20 MiB 内的文档、表格、ZIP 或图片。'
        continue
      }
      if (!next.some((n) => n.name === f.name && n.size === f.size && n.lastModified === f.lastModified))
        next.push(f)
    }
    setFiles(next)
    setError(message)
  }
  async function submit() {
    if (locked || (!text.trim() && !files.length)) return
    setUploading(true)
    setError('')
    try {
      const ids: string[] = []
      for (const f of files) {
        let id = receipts.current.get(f)
        if (!id) {
          const body = new FormData()
          body.append('file', f)
          id = (await api<{ file_id: string }>('/upload', { method: 'POST', body })).file_id
          receipts.current.set(f, id)
        }
        ids.push(id)
      }
      if (await start({ text: text.trim() || (chat ? '请看看这些附件。' : undefined), file_ids: ids })) {
        setText('')
        setFiles([])
      }
    } catch (e) {
      setError(explain(e))
    } finally {
      setUploading(false)
    }
  }
  return (
    <form
      className={'inbox ' + (chat ? 'chat-compose ' : '') + (drag ? 'dragging' : '')}
      onSubmit={(e) => {
        e.preventDefault()
        void submit()
      }}
      onDragOver={(e) => {
        e.preventDefault()
        setDrag(true)
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setDrag(false)
      }}
      onDrop={(e) => {
        e.preventDefault()
        setDrag(false)
        add(Array.from(e.dataTransfer.files))
      }}
    >
      <label className={chat ? 'sr-only' : 'inbox-title'} htmlFor={chat ? 'chat-message' : 'feed'}>
        {chat ? '聊天消息' : '统一投喂栏'}
      </label>
      <textarea
        id={chat ? 'chat-message' : 'feed'}
        aria-label={chat ? '聊天消息' : '投喂内容'}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={
          chat ? '接着聊，或问问这周的安排…' : '粘贴一条群通知，或把证书、截图和空白申请表拖到这里…'
        }
        onPaste={(e) => {
          const incoming = Array.from(e.clipboardData.files)
          if (incoming.length) {
            e.preventDefault()
            add(incoming)
          }
        }}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
            e.preventDefault()
            void submit()
          }
        }}
      />
      {files.length > 0 && (
        <ul className="chips">
          {files.map((f, i) => (
            <li key={i}>
              {f.name}
              <button
                type="button"
                disabled={locked}
                aria-label={'移除 ' + f.name}
                onClick={() => setFiles(files.filter((_, n) => n !== i))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="inbox-actions">
        <input
          type="file"
          ref={input}
          hidden
          multiple
          aria-label={chat ? '聊天附件' : '选择文件'}
          accept=".txt,.csv,.pdf,.docx,.xlsx,.zip,.webp,.png,.jpg,.jpeg"
          onChange={(e) => {
            add(Array.from(e.target.files ?? []))
            e.target.value = ''
          }}
        />
        <button
          type="button"
          className="attach"
          disabled={locked}
          onClick={() => input.current?.click()}
        >
          <span aria-hidden="true">＋</span> 添加文件
        </button>
        {!chat && <small>文档或图片 · 最多 8 份</small>}
        <button className="primary send" disabled={locked || (!text.trim() && !files.length)}>
          {uploading ? '准备中…' : busy ? '处理中…' : chat ? '发送' : '交给 Agent'}{' '}
          <span aria-hidden="true">↗</span>
        </button>
      </div>
    </form>
  )
}
