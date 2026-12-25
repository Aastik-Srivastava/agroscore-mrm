import { useEffect, useState } from 'react'
import { Copy } from 'lucide-react'
export function CopyButton({
  text,
  label = 'Copy',
}: {
  text: string
  label?: string
}) {
  const [message, set] = useState('')
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => set(''), 2500)
    return () => clearTimeout(timer)
  }, [message])
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      set('Copied')
    } catch {
      set('Copy unavailable')
    }
  }
  return (
    <button className="action" onClick={copy}>
      <Copy size={13} />
      <span aria-live="polite">{message || label}</span>
    </button>
  )
}
