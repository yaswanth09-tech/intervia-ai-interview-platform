import { useState } from 'react'

// Chips you can remove (x) and add (type + Enter).
export default function ChipEditor({ items, onChange, placeholder = 'Add a skill and press Enter' }) {
  const [text, setText] = useState('')

  function add() {
    const value = text.trim()
    if (value && !items.some((i) => i.toLowerCase() === value.toLowerCase())) {
      onChange([...items, value])
    }
    setText('')
  }

  return (
    <div>
      <div className="flex flex-wrap gap-2">
        {items.map((item, i) => (
          <span key={i} className="inline-flex items-center gap-1.5 rounded-full bg-signal-soft px-2.5 py-1 text-sm text-signal ring-1 ring-inset ring-signal/20">
            {item}
            <button
              type="button"
              onClick={() => onChange(items.filter((_, j) => j !== i))}
              className="text-signal/70 hover:text-signal"
              aria-label={`Remove ${item}`}
            >
              ×
            </button>
          </span>
        ))}
        {items.length === 0 && <span className="text-sm text-muted">None yet.</span>}
      </div>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            add()
          }
        }}
        placeholder={placeholder}
        className="mt-3 w-full rounded-lg border border-border bg-white px-3 py-2 text-sm text-ink outline-none transition focus:border-signal"
      />
    </div>
  )
}