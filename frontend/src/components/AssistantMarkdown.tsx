import { memo } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

const plugins = [remarkGfm]
const components: Components = {
  a: ({ href, children }) => /^https?:\/\//i.test(href ?? '')
    ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
    : <>{children}</>,
  img: ({ alt }) => <>{alt}</>,
  table: ({ children }) => <div className="reply-table"><table>{children}</table></div>,
}

export const AssistantMarkdown = memo(function AssistantMarkdown({ text }: { text: string }) {
  return (
    <div className="reply">
      <Markdown skipHtml remarkPlugins={plugins} components={components}>{text}</Markdown>
    </div>
  )
})
