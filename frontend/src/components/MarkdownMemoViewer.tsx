import type { ReactNode } from 'react'

// Emit React text nodes exclusively. Raw HTML, URLs and Markdown images stay inert.
function inline(value: string, allowBold = true): ReactNode[] {
  const tokens = allowBold ? /(`[^`]+`|\*\*[^*]+\*\*)/g : /(`[^`]+`)/g
  return value
    .split(tokens)
    .map((part, i) =>
      i % 2 === 0 ? (
        part
      ) : part.startsWith('`') ? (
        <code key={i}>{part.slice(1, -1)}</code>
      ) : (
        <strong key={i}>{inline(part.slice(2, -2), false)}</strong>
      ),
    )
}
function cells(line: string) {
  return line
    .trim()
    .replace(/^\||\|$/g, '')
    .split(/(?<!\\)\|/)
    .map((s) => s.replaceAll('\\|', '|').trim())
}
const bullet = /^([-+*]|\d+[.)])\s+(.+)$/
function blocks(markdown: string) {
  const lines = markdown
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .map((s) => s.trim())
  const result: ReactNode[] = []
  let i = 0
  while (i < lines.length) {
    const key = i,
      line = lines[i++]
    if (!line) continue
    const heading = line.match(/^(#{1,3})\s+(.+)$/)
    if (heading) {
      const H =
        heading[1].length === 1 ? 'h1' : heading[1].length === 2 ? 'h2' : 'h3'
      result.push(<H key={key}>{inline(heading[2])}</H>)
    } else if (/^(-{3,}|\*{3,}|_{3,})$/.test(line)) {
      result.push(<hr key={key} />)
    } else if (line.startsWith('>')) {
      while (lines[i]?.startsWith('>')) i++
      result.push(
        <blockquote key={key}>
          {lines.slice(key, i).map((s, j) => (
            <p key={j}>{inline(s.slice(1).trim())}</p>
          ))}
        </blockquote>,
      )
    } else if (
      line.includes('|') &&
      lines[i]?.includes('|') &&
      cells(lines[i]).every((v) => /^:?-{2,}:?$/.test(v))
    ) {
      const head = cells(line)
      i++
      const rows = []
      while (lines[i]?.includes('|')) rows.push(cells(lines[i++]))
      result.push(
        <div className="memo-table" key={key}>
          <table>
            <thead>
              <tr>
                {head.map((s, j) => (
                  <th scope="col" key={j}>
                    {inline(s)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, j) => (
                <tr key={j}>
                  {row.map((s, k) => (
                    <td key={k}>{inline(s)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
    } else if (bullet.test(line)) {
      const ordered = /^\d/.test(line)
      while (bullet.test(lines[i] ?? '') && /^\d/.test(lines[i]) === ordered)
        i++
      const items = lines
        .slice(key, i)
        .map((s, j) => <li key={j}>{inline(s.replace(bullet, '$2'))}</li>)
      result.push(
        ordered ? (
          <ol key={key} start={parseInt(line, 10)}>
            {items}
          </ol>
        ) : (
          <ul key={key}>{items}</ul>
        ),
      )
    } else result.push(<p key={key}>{inline(line)}</p>)
  }
  return result
}

export function MarkdownMemoViewer({
  markdown,
  runId,
  verdict,
}: {
  markdown: string
  runId: string
  verdict: string
}) {
  const status =
    verdict === 'GREEN'
      ? 'PASS'
      : verdict === 'AMBER'
        ? 'WATCH'
        : verdict === 'RED'
          ? 'BREACH'
          : undefined
  return (
    <article className="memo">
      <div className="memo-letterhead">
        <div>
          <div className="eyebrow">Model Risk Committee</div>
          <code>RBI MRM 2026 · {runId}</code>
        </div>
        <span className="pill" data-status={status}>
          <i />
          {verdict}
        </span>
      </div>
      {blocks(markdown)}
    </article>
  )
}
