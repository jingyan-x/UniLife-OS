import { usePages } from '../api/data'
import type { Asset, Outcome } from '../types/api'
import { Download } from '../components/RunDrawer'

const kinds = {
  certificate: '证书',
  transcript: '成绩单',
  experience: '经历',
  proof: '证明',
  other: '其他材料',
}
export function Assets({
  revision,
  result,
  refresh,
}: {
  revision: number
  result?: Outcome | null
  refresh: () => void
}) {
  const assets = usePages<Asset>('/assets', revision)
  return (
    <section className="sheet">
      <div className="section-heading">
        <h2>数字资产与填表</h2>
      </div>
      <p className="muted">
        把证明文件放到投喂栏存入资产库。再放入空白 Word 或 Excel，附上申报要求，即可核对字段并打包。
      </p>
      {result?.kind === 'missing' && (
        <section className="missing" aria-label="缺失材料">
          <h3>还需补齐</h3>
          <ul>
            {result.items.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </section>
      )}
      {result?.kind === 'export' && (
        <div className="bundle">
          <strong>申报包已就绪</strong>
          <Download result={result} />
        </div>
      )}
      <div aria-label="数字资产" className="assets">
        {assets.error && (
          <p role="alert">
            {assets.error} <button onClick={refresh}>重试</button>
          </p>
        )}
        {assets.data?.length === 0 && (
          <p className="empty">资产库还是空的。可以先存一份证书或志愿证明。</p>
        )}
        {assets.data?.map((a) => (
          <article className="asset" key={a.id}>
            <small>{kinds[a.kind]}</small>
            <h3>{a.title}</h3>
            <details>
              <summary>查看 {Object.keys(a.fields).length} 个字段</summary>
              <dl>
                {Object.entries(a.fields).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </details>
          </article>
        ))}
      </div>
      {assets.more && (
        <button className="secondary" onClick={assets.moreItems}>
          更多资产
        </button>
      )}
    </section>
  )
}
