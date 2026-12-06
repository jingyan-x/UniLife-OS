import { useState } from 'react'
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
export function ModelSettings() {
  const [revision, update] = useState(0)
  const current = useResource<{
    base_url?: string
    fast?: string
    strong?: string
    protocol?: Protocol
  }>('/model-settings', revision)
  const [preset, setPreset] = useState('DeepSeek'),
    [url, setUrl] = useState(providers.DeepSeek.url)
  const [protocol, setProtocol] = useState<Protocol>('openai'),
    [secret, setSecret] = useState('')
  const [strong, setStrong] = useState(''),
    [fast, setFast] = useState(''),
    [options, setOptions] = useState<string[]>([])
  const [working, setWorking] = useState(false),
    [error, setError] = useState(''),
    [note, setNote] = useState('')
  const credentials = () => ({ base_url: url.trim(), protocol, key: secret })
  async function act(fn: () => Promise<void>) {
    setWorking(true)
    setError('')
    setNote('')
    try {
      await fn()
    } catch (e) {
      setError(explain(e))
    } finally {
      setWorking(false)
    }
  }
  return (
    <section className="sheet native-work">
      <h2>模型设置</h2>
      <p className="muted">
        {current.data?.base_url
          ? '使用中 · ' + current.data.base_url + ' · ' + current.data.strong
          : '使用中 · 后端启动配置'}
        。密钥仅保留在本机后端内存中。
      </p>
      <form
        className="native-form"
        onSubmit={(e) => {
          e.preventDefault()
          void act(async () => {
            await api(
              '/model-settings',
              json('PUT', {
                ...credentials(),
                strong: strong.trim(),
                fast: fast.trim() || strong.trim(),
              }),
            )
            setSecret('')
            update((n) => n + 1)
            setNote('已应用到本机工作台。')
          })
        }}
      >
        <fieldset disabled={working}>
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
              required
            />
          </label>
          <button
            type="button"
            disabled={!url.trim() || !secret}
            className="text-btn"
            onClick={() =>
              void act(async () => {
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
            读取可用模型
          </button>
          <label>
            对话模型 ID
            <input
              required
              list="provider-models"
              value={strong}
              onChange={(e) => setStrong(e.target.value)}
              placeholder="选择已读取的模型，或粘贴控制台中的 ID"
            />
          </label>
          <datalist id="provider-models">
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
              <input list="provider-models" value={fast} onChange={(e) => setFast(e.target.value)} />
            </label>
          </details>
          <button className="primary">应用模型</button>
        </fieldset>
      </form>
      <button
        className="secondary"
        disabled={working}
        onClick={() =>
          void act(async () => {
            await api('/model-settings/reset', { method: 'POST' })
            setSecret('')
            update((n) => n + 1)
            setNote('已恢复启动配置。')
          })
        }
      >
        恢复启动配置
      </button>
      {providers[preset].docs && (
        <p>
          <a target="_blank" rel="noreferrer" href={providers[preset].docs}>
            查看平台官方文档
          </a>
        </p>
      )}
      {(error || current.error) && <p role="alert">{error || current.error}</p>}
      {note && <p aria-live="polite">{note}</p>}
    </section>
  )
}
