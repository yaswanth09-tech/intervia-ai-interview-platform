import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import DashboardHeader from '../components/DashboardHeader'
import ChipEditor from '../components/ChipEditor'
import api from '../api/axios'

const MIN_JD = 50

export default function JdParse() {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [jd, setJd] = useState(null) // { id, parsed }
  const [title, setTitle] = useState('')
  const [required, setRequired] = useState([])
  const [preferred, setPreferred] = useState([])
  const [loading, setLoading] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const primaryBtn =
    'rounded-xl bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50'
  const lightBtn =
    'rounded-xl border border-border bg-white px-4 py-2 text-sm font-medium text-ink transition hover:border-signal hover:bg-signal-soft hover:text-signal'

  async function handleParse() {
    if (text.trim().length < MIN_JD) {
      setNotice(`Please paste the job description (at least ${MIN_JD} characters).`)
      return
    }
    setNotice('')
    setError('')
    setLoading(true)
    try {
      const res = await api.post('/jd/parse', { jd_text: text })
      setJd(res.data)
      setTitle(res.data.parsed.role_title || '')
      setRequired(res.data.parsed.required_skills)
      setPreferred(res.data.parsed.preferred_skills)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not read the job description.')
    } finally {
      setLoading(false)
    }
  }

  async function handleContinue() {
    if (required.length + preferred.length === 0) {
      setNotice('Please add at least one skill before continuing.')
      return
    }
    setLoading(true)
    setError('')
    try {
      await api.patch(`/jd/${jd.id}`, { role_title: title, required_skills: required, preferred_skills: preferred })
      navigate(`/interview/new?mode=resume_jd&jd_id=${jd.id}`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save your changes.')
      setLoading(false)
    }
  }

  const years = jd?.parsed.experience_years
  const yearsText = years ? (years.max ? `${years.min}-${years.max} years` : `${years.min}+ years`) : 'Not mentioned'

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-paper font-body">
      <div className="relative z-10">
        <DashboardHeader />
        <main className="mx-auto max-w-3xl px-6 py-10">
          <h1 className="font-display text-2xl font-bold tracking-tight text-ink">Job description</h1>
          <p className="mt-1.5 text-sm text-[#4A4D68]">Paste the job description. We read the skills it asks for, and you can correct them.</p>

          {error && <div className="mt-6 rounded-xl border border-bad/30 bg-[#FDECEF] p-4 text-sm text-[#9B1C31]">{error}</div>}
          {notice && <div className="mt-6 rounded-xl border border-[#F2D58A] bg-[#FFF8E6] p-4 text-sm text-[#8A5A00]">{notice}</div>}

          {!jd && (
            <>
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                maxLength={6000}
                rows={12}
                placeholder="Paste the job description here…"
                className="mt-6 w-full rounded-xl border border-border bg-white p-3 text-sm text-ink outline-none transition focus:border-signal"
              />
              <p className="mt-1 text-xs text-muted">{text.length} / 6000 characters</p>
              <div className="mt-6 flex items-center justify-between">
                <button onClick={() => navigate('/interview/new')} className={lightBtn}>← Back</button>
                <button onClick={handleParse} disabled={loading} className={primaryBtn}>
                  {loading ? 'Reading…' : 'Parse job description'}
                </button>
              </div>
            </>
          )}

          {jd && (
            <div className="mt-6 space-y-4">
              <div className="rounded-2xl border border-border bg-white p-5">
                <label className="text-xs font-semibold uppercase tracking-wide text-muted">Role title</label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-white px-3 py-2 text-sm text-ink outline-none focus:border-signal"
                />
                <p className="mt-3 text-sm text-[#3F4260]">
                  Experience: <span className="font-semibold text-ink">{yearsText}</span> · Field:{' '}
                  <span className="font-semibold text-ink">{jd.parsed.domain.replace(/_/g, ' ')}</span>
                </p>
              </div>

              <div className="rounded-2xl border border-border bg-white p-5">
                <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Required skills ({required.length})</h3>
                <ChipEditor items={required} onChange={setRequired} />
              </div>

              <div className="rounded-2xl border border-border bg-white p-5">
                <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Preferred skills ({preferred.length})</h3>
                <ChipEditor items={preferred} onChange={setPreferred} />
              </div>

              {jd.parsed.responsibilities.length > 0 && (
                <div className="rounded-2xl border border-border bg-white p-5">
                  <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Responsibilities</h3>
                  <ul className="list-inside list-disc space-y-1 text-sm text-[#3F4260]">
                    {jd.parsed.responsibilities.map((r, i) => <li key={i}>{r}</li>)}
                  </ul>
                </div>
              )}

              <div className="flex items-center justify-between pt-2">
                <button onClick={() => { setJd(null); setNotice('') }} disabled={loading} className={lightBtn}>
                  ← Edit text
                </button>
                <button onClick={handleContinue} disabled={loading} className={primaryBtn}>
                  {loading ? 'Saving…' : 'Save and upload resume →'}
                </button>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}