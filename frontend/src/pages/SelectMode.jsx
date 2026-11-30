import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import DashboardHeader from '../components/DashboardHeader'
import api from '../api/axios'

const MODES = [
  {
    id: 'resume',
    title: 'Resume only',
    subtitle: 'Questions are built from the skills found in your resume.',
  },
  {
    id: 'resume_jd',
    title: 'Resume + Job Description',
    subtitle: 'Questions follow the skills the job asks for, and we show which ones your resume is missing.',
  },
]

export default function SelectMode() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const resumeId = searchParams.get('resume_id')

  const [mode, setMode] = useState('resume')
  const [jdText, setJdText] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [prep, setPrep] = useState(null)
  const [preparing, setPreparing] = useState(false)

  async function handleAnalyze() {
    if (!resumeId) {
      setError('Missing resume reference. Please upload your resume first.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const res = await api.post('/interview/start', {
        resume_id: resumeId,
        mode,
        jd_text: mode === 'resume_jd' ? jdText : null,
      })
      setResult(res.data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not analyze. Please try again.')
    } finally {
      setLoading(false)
    }
  }
  async function handlePrepare() {
    setPreparing(true)
    setError('')
    try {
      const res = await api.post(`/interview/prepare/${result.session_id}`)
      setPrep(res.data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not prepare questions. Please try again.')
    } finally {
      setPreparing(false)
    }
  }
  return (
    <div className="relative min-h-screen overflow-x-hidden bg-paper font-body">
      <div
        className="pointer-events-none fixed inset-0 z-0 opacity-[0.035]"
        style={{
          backgroundImage:
            'linear-gradient(#14162B 1px, transparent 1px), linear-gradient(90deg, #14162B 1px, transparent 1px)',
          backgroundSize: '46px 46px',
          maskImage: 'linear-gradient(to bottom, transparent, black 10%, black 90%, transparent)',
        }}
      />

      <div className="relative z-10">
        <DashboardHeader />

        <main className="mx-auto max-w-3xl px-6 py-12">
          <h1 className="font-display text-2xl font-bold tracking-tight text-ink">Choose interview mode</h1>
          <p className="mt-1.5 text-sm text-[#4A4D68]">
            Pick what the interview should be based on.
          </p>

          {error && (
            <div className="mt-6 rounded-xl border border-bad/30 bg-[#FDECEF] p-4 text-sm text-[#9B1C31]">
              {error}
            </div>
          )}

          {!result && (
            <>
              <div className="mt-8 space-y-4">
                {MODES.map((m) => {
                  const isSelected = mode === m.id
                  return (
                    <div
                      key={m.id}
                      onClick={() => setMode(m.id)}
                      className={`cursor-pointer rounded-2xl border p-6 transition ${
                        isSelected
                          ? 'border-signal bg-[#F6F6FD] shadow-[0_14px_36px_-20px_rgba(70,64,222,0.45)] ring-1 ring-signal/30'
                          : 'border-border bg-white shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)] hover:border-signal/40'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <div
                          className={`flex h-5 w-5 items-center justify-center rounded-full border transition ${
                            isSelected
                              ? 'border-transparent bg-gradient-to-br from-[#4640DE] to-[#3B5BDB]'
                              : 'border-[#B8BCCD] bg-white'
                          }`}
                        >
                          {isSelected && <div className="h-2 w-2 rounded-full bg-white" />}
                        </div>
                        <h3 className="font-display text-lg font-semibold text-ink">{m.title}</h3>
                      </div>
                      <p className="mt-2 pl-8 text-sm text-[#3F4260]">{m.subtitle}</p>
                    </div>
                  )
                })}
              </div>

              {mode === 'resume_jd' && (
                <div className="mt-6">
                  <label className="mb-1.5 block text-sm font-medium text-ink">Job description</label>
                  <textarea
                    value={jdText}
                    onChange={(e) => setJdText(e.target.value)}
                    maxLength={6000}
                    rows={8}
                    placeholder="Paste the job description here…"
                    className="w-full rounded-xl border border-border bg-white p-3 text-sm text-ink outline-none transition focus:border-signal"
                  />
                  <p className="mt-1 text-xs text-muted">{jdText.length} / 6000 characters</p>
                </div>
              )}

              <div className="mt-10 flex items-center justify-between">
                <button
                  onClick={() => navigate('/interview/new')}
                  className="rounded-lg border border-border bg-white px-4 py-2 text-sm font-medium text-ink transition hover:border-signal hover:bg-signal-soft hover:text-signal"
                >
                  ← Back to Resume
                </button>
                <button
                  onClick={handleAnalyze}
                  disabled={loading}
                  className="rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110 disabled:opacity-50"
                >
                  {loading ? 'Analyzing…' : 'Analyze skills →'}
                </button>
              </div>
            </>
          )}

          {result && (
            <div className="mt-8">
              <div className="rounded-2xl border border-border bg-white p-5 shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
                <p className="text-sm text-[#3F4260]">
                  Detected field: <span className="font-semibold text-ink">{result.domain}</span> · Mode:{' '}
                  <span className="font-semibold text-ink">
                    {result.mode === 'resume_jd' ? 'Resume + JD' : 'Resume only'}
                  </span>
                </p>

                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="text-xs uppercase tracking-wide text-muted">
                        <th className="py-2 pr-4">Skill</th>
                        <th className="py-2 pr-4">Type</th>
                        <th className="py-2 pr-4">Code questions</th>
                        {result.mode === 'resume_jd' && <th className="py-2">In your resume</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {result.skills.map((s, i) => (
                        <tr key={i} className="border-t border-border">
                          <td className="py-2 pr-4 font-medium text-ink">{s.name}</td>
                          <td className="py-2 pr-4 text-[#3F4260]">{s.type}</td>
                          <td className="py-2 pr-4 text-[#3F4260]">{s.can_have_code ? 'Yes' : 'No'}</td>
                          {result.mode === 'resume_jd' && (
                            <td className="py-2">
                              <span
                                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                                  s.status === 'in_resume'
                                    ? 'bg-[#E7F6F0] text-[#0B6B4C]'
                                    : 'bg-[#FDECEF] text-[#9B1C31]'
                                }`}
                              >
                                {s.status === 'in_resume' ? 'Found' : 'Missing'}
                              </span>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

                  <button
                    onClick={() => navigate(`/interview/test?session_id=${prep.session_id}`)}
                    className="mt-4 rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110"
                  >
                    Start interview →
                  </button>

                            {!prep ? (
                <div className="mt-6">
                  <button
                    onClick={handlePrepare}
                    disabled={preparing}
                    className="rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110 disabled:opacity-50"
                  >
                    {preparing ? 'Preparing questions…' : 'Prepare questions →'}
                  </button>
                  <p className="mt-2 text-xs text-muted">This can take up to a minute.</p>
                </div>
              ) : (
                <div className="mt-6 rounded-2xl border border-border bg-white p-5">
                  <p className="text-sm font-semibold text-ink">Question pools are ready</p>
                  <ul className="mt-3 space-y-1 text-sm text-[#3F4260]">
                    {prep.skills.map((s, i) => (
                      <li key={i}>
                        {s.skill}: {s.mcq_count} MCQs, {s.descriptive_count} descriptive
                        {s.status !== 'ready' && <span className="text-[#9B1C31]"> (failed)</span>}
                      </li>
                    ))}
                  </ul>
                  <button
                    onClick={() => navigate(`/interview/test?session_id=${prep.session_id}`)}
                    className="mt-4 rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110"
                  >
                    Start interview →
                  </button>
                </div>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  )
}