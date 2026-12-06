import { useEffect, useId, useRef, useState } from 'react'
import { api, explain, json } from '../api/client'
import { useResource } from '../api/data'

type Protocol = 'openai' | 'anthropic'
interface Preset {
  url: string
  protocol?: Protocol
  docs?: string
}
const providers: Record<string, Preset> = {
  OpenAI: { url: 'https://api.openai.com/v1' },
  DeepSeek: { url: 'https://api.deepseek.com/v1' },
  '智谱 GLM': {
    url: 'https://open.bigmodel.cn/api/paas/v4',
    docs: 'https://docs.bigmodel.cn/cn/guide/develop/openai/introduction',
  },
  'MiniMax（国内）': { url: 'https://api.minimaxi.com/v1', docs: 'https://platform.minimaxi.com/' },
  'MiniMax（国际）': {
    url: 'https://api.minimax.io/v1',
    docs: 'https://platform.minimax.io/docs/api-reference/text-openai-api',
  },
  阶跃星辰: { url: 'https://api.stepfun.com/v1', docs: 'https://platform.stepfun.com/' },
  'Anthropic / Claude': {
    url: 'https://api.anthropic.com',
    protocol: 'anthropic',
    docs: 'https://platform.claude.com/docs/en/api/messages/create',
  },
  '腾讯混元（TokenHub）': {
    url: 'https://tokenhub.tencentmaas.com/v1',
    docs: 'https://cloud.tencent.com/document/product/1729/131925',
  },
  '腾讯混元（原接口）': {
    url: 'https://api.hunyuan.cloud.tencent.com/v1',
    docs: 'https://cloud.tencent.com/document/product/1729/111007',
  },
  '小米 MiMo': { url: 'https://api.xiaomimimo.com/v1', docs: 'https://mimo.mi.com/docs/' },
  通义千问: { url: 'https://dashscope.aliyuncs.com/compatible-mode/v1' },
  豆包: { url: 'https://ark.cn-beijing.volces.com/api/v3' },
  Kimi: { url: 'https://api.moonshot.cn/v1' },
  硅基流动: { url: 'https://api.siliconflow.cn/v1' },
  自定义: { url: '' },
}
interface ModelInfo {
  base_url?: string
  fast?: string
  strong?: string
  protocol?: Protocol
}
function providerName(config: ModelInfo) {
  if (!config.base_url) return 'DeepSeek'
  return Object.keys(providers).find(name =>
    providers[name].url === config.base_url && (providers[name].protocol || 'openai') === config.protocol
  ) ?? '自定义'
}
export function ModelSettings() {
  const [revision, update] = useState(0)
  const current = useResource<ModelInfo>('/model-settings', revision)
  return (
    <section className="sheet native-work model-settings">
      <h2>模型设置</h2>
      {current.data ? <SettingsPanel initial={current.data} /> : current.error
        ? <p role="alert">{current.error} <button onClick={() => update(n => n + 1)}>重新读取配置</button></p>
        : <p role="status">正在读取当前配置…</p>}
    </section>
  )
}
function SettingsPanel({ initial }: { initial: ModelInfo }) {
  const [active, setActive] = useState(initial)
  const [editing, setEditing] = useState(!initial.base_url)
  const [resetting, setResetting] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const summary = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (feedback) summary.current?.focus()
  }, [feedback])
  async function reset() {
    setResetting(true)
    setError('')
    try {
      const restored = await api<ModelInfo>('/model-settings/reset', { method: 'POST' })
      setActive(restored)
      setEditing(true)
      setFeedback('已恢复启动配置。')
    } catch (e) { setError(explain(e)) }
    finally { setResetting(false) }
  }
  return <>
    <div className={'model-current' + (active.base_url ? ' configured' : '')} role="region"
      aria-label="当前模型配置" tabIndex={-1} ref={summary}>
      <span className="model-seal" aria-hidden="true">{active.base_url ? '✓' : '◦'}</span>
      <div>
        <small>当前使用{active.base_url ? ' · ' + providerName(active) : ''}</small>
        <h3>{active.strong || '启动配置'}</h3>
        {active.base_url && <p>{active.base_url}
          {active.fast && active.fast !== active.strong && <> · 快速模型 {active.fast}</>}
        </p>}
      </div>
    </div>
    <p className="model-feedback" role="status">{feedback}</p>
    {error && <p role="alert">{error}</p>}
    {editing ? <SettingsEditor active={active}
      cancel={() => setEditing(false)}
      applied={info => {
        setActive(info)
        setEditing(false)
        setFeedback('模型已应用。下一条消息将使用 ' + info.strong + '。')
      }} /> : <>
        <p className="muted">密钥仅用于本次运行。重启后将恢复启动配置。</p>
        <div className="button-row model-actions">
          <button className="secondary" disabled={resetting} onClick={() => {
            setFeedback(''); setError(''); setEditing(true)
          }}>更换模型</button>
          <button className="text-btn" disabled={resetting} onClick={() => void reset()}>
            {resetting ? '正在恢复…' : '恢复启动配置'}
          </button>
        </div>
      </>}
  </>
}
function SettingsEditor({ active, applied, cancel }: {
  active: ModelInfo; applied: (info: ModelInfo) => void; cancel: () => void
}) {
  const catalogId = useId()
  const [preset, setPreset] = useState(providerName(active)),
    [url, setUrl] = useState(active.base_url || providers.DeepSeek.url)
  const [protocol, setProtocol] = useState<Protocol>(active.protocol || 'openai'),
    [secret, setSecret] = useState('')
  const [strong, setStrong] = useState(active.strong || ''),
    [fast, setFast] = useState(active.fast !== active.strong ? active.fast || '' : ''),
    [options, setOptions] = useState<string[]>([])
  const [working, setWorking] = useState<'' | 'catalog' | 'apply'>(''),
    [error, setError] = useState(''),
    [note, setNote] = useState('')
  const credentials = () => ({ base_url: url.trim(), protocol, key: secret })
  async function act(action: 'apply' | 'catalog', fn: () => Promise<void>) {
    setWorking(action)
    setError('')
    setNote('')
    try {
      await fn()
    } catch (e) {
      setError(explain(e))
    } finally {
      setWorking('')
    }
  }
  return (
    <>
      <form
        className="native-form"
        onSubmit={(e) => {
          e.preventDefault()
          void act('apply', async () => {
            const result = await api<ModelInfo>(
              '/model-settings',
              json('PUT', {
                ...credentials(),
                strong: strong.trim(),
                fast: fast.trim() || strong.trim(),
              }),
            )
            setSecret('')
            applied(result)
          })
        }}
      >
        <fieldset disabled={!!working}>
          <label>
            模型平台
            <select
              value={preset}
              onChange={(e) => {
                const p = e.target.value
                setPreset(p)
                setUrl(providers[p].url)
                setProtocol(providers[p].protocol || 'openai')
                setStrong('')
                setFast('')
                setSecret('')
                setOptions([])
                setError('')
                setNote('')
              }}
            >
              {Object.keys(providers).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <label>
            模型 API Key
            <input
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              type="password"
              autoComplete="off"
              placeholder={active.base_url ? '更换配置需重新输入密钥' : '输入平台提供的 API Key'}
              required
            />
          </label>
          <button
            type="button"
            disabled={!url.trim() || !secret}
            className="text-btn"
            onClick={() =>
              void act('catalog', async () => {
                const ids = await api<string[]>('/model-settings/catalog', json('POST', credentials()))
                setOptions(ids)
                setNote(
                  ids.length
                    ? '已读取可用模型，请选择支持工具调用的对话模型。'
                    : '平台未返回列表，请手动填入模型 ID。',
                )
              })
            }
          >
            {working === 'catalog' ? '正在读取…' : '读取可用模型'}
          </button>
          <label>
            对话模型 ID
            <input
              required
              list={catalogId}
              value={strong}
              onChange={(e) => setStrong(e.target.value)}
              placeholder="选择已读取的模型，或粘贴控制台中的 ID"
            />
          </label>
          <datalist id={catalogId}>
            {options.map((id) => (
              <option key={id} value={id} />
            ))}
          </datalist>
          <details open={preset === '自定义' || undefined}>
            <summary>接口地址、协议与快速模型</summary>
            <label>
              接口地址
              <input
                type="url"
                value={url}
                required
                onChange={(e) => {
                  setUrl(e.target.value)
                  setOptions([])
                }}
              />
            </label>
            <label>
              调用协议
              <select value={protocol} onChange={(e) => setProtocol(e.target.value as Protocol)}>
                <option value="openai">OpenAI Chat Completions</option>
                <option value="anthropic">Anthropic Messages</option>
              </select>
            </label>
            <label>
              快速模型 ID（留空沿用对话模型）
              <input list={catalogId} value={fast} onChange={(e) => setFast(e.target.value)} />
            </label>
          </details>
          {error && <p role="alert">{error}</p>}
          {note && <p role="status">{note}</p>}
          <div className="button-row model-actions">
            <button className="primary">{working === 'apply' ? '正在应用…' : '应用模型'}</button>
            {active.base_url && <button type="button" className="text-btn" onClick={cancel}>取消更换</button>}
          </div>
        </fieldset>
      </form>
      {providers[preset].docs && (
        <p>
          <a target="_blank" rel="noreferrer" href={providers[preset].docs}>
            查看平台官方文档
          </a>
        </p>
      )}
    </>
  )
}
