import { useEffect, useState } from 'react'
import { API_ORIGIN } from '../api/client'

const marker = () => document.documentElement.dataset.unilifeSuatVersion || ''
export function ExtensionGuide({ handshake }: { handshake?: string | null }) {
  const [pageVersion, setVersion] = useState(marker)
  const version = handshake && handshake !== 'legacy' ? handshake : pageVersion
  const [step, setStep] = useState(() => Number(sessionStorage.getItem('suat.install.step')) || 1)
  const [show, setShow] = useState(
    () =>
      (!marker() && !sessionStorage.getItem('suat.guide.closed')) ||
      sessionStorage.getItem('suat.install.check') === '1',
  )
  const [browser, setBrowser] = useState(() =>
    navigator.userAgent.includes('Edg/') ? 'Edge' : 'Chrome',
  )
  const [major = 0, minor = 0, patch = 0] = version.split('.').map(Number)
  const ready = major > 1 || (major === 1 && (minor > 4 || (minor === 4 && patch >= 1)))
  function go(n: number) {
    setStep(n)
    sessionStorage.setItem('suat.install.step', String(n))
  }
  useEffect(() => {
    sessionStorage.removeItem('suat.install.check')
    const observer = new MutationObserver(() => setVersion(marker()))
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-unilife-suat-version'],
    })
    setVersion(marker())
    return () => observer.disconnect()
  }, [])
  return (
    <div className="extension-guide">
      <button
        className="text-btn"
        aria-expanded={show}
        onClick={() => {
          setShow(!show)
          if (show) sessionStorage.setItem('suat.guide.closed', '1')
        }}
      >
        {ready
          ? '扩展已就绪 · v' + version
          : handshake === 'legacy'
            ? '旧版扩展已连接 · 更新说明'
            : version
              ? '更新课表扩展'
              : '安装或检查扩展 · 3 步'}
      </button>
      {show && (
        <div className="guide-card">
          {ready ? (
            <p>已检测到 v{version}。勾选需要的教务信息后即可导入。</p>
          ) : (
            <>
              <p>
                <b>
                  第 {step} 步 / 共 3 步　{['下载和解压', '在默认浏览器加载', '验证安装'][step - 1]}
                </b>
              </p>
              {step === 1 && (
                <>
                  <p>下载 ZIP 后解压。把扩展文件夹放在一个固定位置，以后浏览器会从这里加载。</p>
                  <a
                    className="extension-download"
                    href={API_ORIGIN + '/api/schools/suat/extension.zip'}
                  >
                    下载 UniLife 扩展 ZIP
                  </a>
                  <button className="secondary" onClick={() => go(2)}>
                    已解压，下一步
                  </button>
                </>
              )}
              {step === 2 && (
                <>
                  <label>
                    默认浏览器{' '}
                    <select value={browser} onChange={(e) => setBrowser(e.target.value)}>
                      <option>Edge</option>
                      <option>Chrome</option>
                    </select>
                  </label>
                  <p>
                    {browser} 右上角菜单 → 扩展 → 管理扩展。开启「
                    {browser === 'Edge' ? '开发人员模式' : '开发者模式'}
                    」，点「加载解压缩的扩展」，选择直接包含 <code>manifest.json</code> 的文件夹。
                  </p>
                  <button className="secondary" onClick={() => go(3)}>
                    已加载，去验证
                  </button>
                </>
              )}
              {step === 3 && (
                <>
                  <p>在加载扩展的同一浏览器配置中刷新本页。看到版本号就准备好了。</p>
                  <button
                    className="secondary"
                    onClick={() => {
                      sessionStorage.setItem('suat.install.check', '1')
                      window.location.reload()
                    }}
                  >
                    刷新本页并验证
                  </button>
                  <p className="muted">
                    {version
                      ? '当前版本 v' + version + '，请更新至 1.4.0 或更新版本。'
                      : handshake === 'legacy'
                        ? '默认浏览器的旧版扩展已连通。先下载并解压新版，替换当时加载的目录内容，再在扩展管理页点「重新加载」。'
                        : '此页尚未收到版本号。1.2.x 不会上报版本；点「导入教务信息」可实际检查连接。如果管理页仍显示旧版，先用新 ZIP 替换原先加载的文件夹，再点「重新加载」。'}
                  </p>
                </>
              )}
              {step > 1 && (
                <button className="text-btn" onClick={() => go(step - 1)}>
                  上一步
                </button>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
