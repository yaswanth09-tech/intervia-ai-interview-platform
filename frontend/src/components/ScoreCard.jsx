export default function ScoreCard({ score }) {
  if (!score) return null
  const title = (s) => s.replace(/_/g, ' ')

  return (
    <div className="rounded-2xl border border-border bg-white p-5 shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
      <div className="flex items-baseline justify-between">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-muted">Resume score</h3>
        <p className="font-display text-3xl font-bold text-ink">
          {score.total}
          <span className="text-base font-medium text-muted"> / 100</span>
        </p>
      </div>
      <p className="mt-1 text-xs text-muted">
        {score.mode === 'resume_jd'
          ? 'Includes the job description match.'
          : 'Resume-only mode: the items below are scaled to 100.'}
      </p>

      <div className="mt-4 space-y-3">
        {score.breakdown.map((b) => (
          <div key={b.key} title={b.detail}>
            <div className="flex justify-between text-sm">
              <span className="text-ink">{b.label}</span>
              <span className="font-mono text-xs text-muted">{b.score} / {b.max}</span>
            </div>
            <div className="mt-1 h-1.5 w-full rounded-full bg-border">
              <div className="h-full rounded-full bg-signal" style={{ width: `${(b.score / b.max) * 100}%` }} />
            </div>
            <p className="mt-1 text-xs text-muted">{b.detail}</p>
          </div>
        ))}
      </div>

      <div className="mt-6 border-t border-border pt-4">
        <h4 className="text-sm font-semibold text-ink">What to fix ({score.fix_list.length})</h4>
        {score.fix_list.length === 0 && <p className="mt-2 text-sm text-muted">Nothing to fix.</p>}
        <ul className="mt-3 space-y-3">
          {score.fix_list.map((f, i) => (
            <li key={i} className="rounded-xl border border-border bg-paper p-3 text-sm">
              <div className="flex items-center justify-between gap-3">
                <span className="font-medium text-ink">{f.section}</span>
                <span className="rounded-full bg-[#E7F6F0] px-2 py-0.5 text-xs font-medium text-[#0B6B4C]">+{f.points_gain} points</span>
              </div>
              <p className="mt-1 text-[#9B1C31]">{f.problem}</p>
              <p className="mt-1 text-[#3F4260]">{f.fix}</p>
            </li>
          ))}
        </ul>
      </div>

      <div className="mt-5 text-xs text-muted">
        <p>Your order: {score.current_order.map(title).join(' → ') || 'not detected'}</p>
        <p className="mt-1">Recommended: {score.recommended_order.map(title).join(' → ')}</p>
      </div>
    </div>
  )
}