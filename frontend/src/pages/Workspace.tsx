import { ServiceStatus } from '../components/ServiceStatus'

export function Workspace() {
  return (
    <main className="mx-auto w-full max-w-3xl px-6 pb-16 pt-[12vh] sm:px-12">
      <header className="mb-11 flex items-center gap-5">
        <span aria-hidden="true" className="unilife-ring shrink-0" />
        <div>
          <p className="mb-1 text-sm tracking-wide text-[#68594d]">本地工作台</p>
          <h1 className="font-serif text-4xl font-bold tracking-tight sm:text-5xl">UniLife OS</h1>
        </div>
      </header>
      <ServiceStatus />
    </main>
  )
}
