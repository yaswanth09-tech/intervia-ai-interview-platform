import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import DashboardHeader from '../components/DashboardHeader'
import ChipEditor from '../components/ChipEditor'
import ScoreCard from '../components/ScoreCard'
import api from '../api/axios'

const MODES = [
  { id: 'resume', title: 'Resume only', subtitle: 'Questions are built from the skills found in your resume.' },
  { id: 'resume_jd', title: 'Resume + Job Description', subtitle: 'Questions follow the skills the job asks for, and we show which ones your resume is missing.' },
]

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6" aria-hidden="true">
      <path d="M12 15V4M12 4 7.5 8.5M12 4l4.5 4.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M4.5 15v3.5A1.5 1.5 0 0 0 6 20h12a1.5 1.5 0 0 0 1.5-1.5V15" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function Card({ title, children, empty, emptyText }) {
  return (
    <div className="rounded-2xl border border-border bg-white p-5 shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
      <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">{title}</h3>
      {empty ? <p className="text-sm text-muted">{emptyText || 'Nothing detected in this section.'}</p> : children}
    </div>
  )
}

const label = (s) => s.replace(/_/g, ' ')

export default function ResumeUpload() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const jdId = searchParams.get('jd_id')
  const fromJd = searchParams.get('mode') === 'resume_jd' && !!jdId
  const fileInputRef = useRef(null)

  const [step, setStep] = useState(fromJd ? 'upload' : 'mode') // 'mode' | 'upload' | 'review'
  const [mode, setMode] = useState(fromJd ? 'resume_jd' : 'resume')
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [parsed, setParsed] = useState(null)
  const [resumeId, setResumeId] = useState(null)
  const [skills, setSkills] = useState([])
  const [domain, setDomain] = useState('other')
  const [detected, setDetected] = useState('other')
  const [domains, setDomains] = useState([])
  const [dirty, setDirty] = useState(false)
  const [score, setScore] = useState(null)
  const [saving, setSaving] = useState(false)
  const [starting, setStarting] = useState(false)
  const [startLabel, setStartLabel] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    api.get('/resume/meta/domains').then((r) => setDomains(r.data)).catch(() => {})
  }, [])

  function pickFile(f) {
    if (f) {
      setFile(f)
      setError('')
      setNotice('')
    }
  }

  async function loadScore(id) {
    try {
      const res = await api.get(`/resume/${id}/score`, { params: fromJd ? { jd_id: jdId } : {} })
      setScore(res.data)
    } catch {
      setScore(null) // the score is helpful, not required
    }
  }

  function applyResume(r) {
    setParsed(r.parsed)
    setSkills(r.parsed.skills)
    setDomain(r.analysis?.domain || 'other')
    setDetected(r.analysis?.detected_domain || 'other')
    setDirty(false)
  }

  async function handleUpload() {
    if (!file) {
      setNotice('Please upload your resume (PDF) to continue.')
      return
    }
    setNotice('')
    setError('')
    setUploading(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const res = await api.post('/resume/upload', formData, { headers: { 'Content-Type': 'multipart/form-data' } })
      setResumeId(res.data.id)
      applyResume(res.data)
      setStep('review')
      loadScore(res.data.id)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to parse resume. Try a different file.')
    } finally {
      setUploading(false)
    }
  }

  async function saveEdits() {
    setSaving(true)
    setError('')
    try {
      const res = await api.patch(`/resume/${resumeId}`, { skills, domain })
      applyResume(res.data)
      await loadScore(resumeId)
      return true
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save your changes.')
      return false
    } finally {
      setSaving(false)
    }
  }

  async function handleStart() {
    if (!resumeId) {
      setNotice('Please upload your resume to continue.')
      setStep('upload')
      return
    }
    if (dirty && !(await saveEdits())) return
    setStarting(true)
    setError('')
    try {
      setStartLabel('Analyzing your skills…')
      const s = await api.post('/interview/start', { resume_id: resumeId, mode, jd_id: mode === 'resume_jd' ? jdId : null })
      setStartLabel('Preparing your questions…')
      await api.post(`/interview/prepare/${s.data.session_id}`)
      navigate(`/interview/test?session_id=${s.data.session_id}`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not start the interview. Please try again.')
      setStarting(false)
    }
  }

  const primaryBtn =
    'rounded-xl bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none'
  const lightBtn =
    'rounded-xl border border-border bg-white px-4 py-2 text-sm font-medium text-ink transition hover:border-signal hover:bg-signal-soft hover:text-signal disabled:opacity-50'

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-paper font-body">
      <div
        className="pointer-events-none fixed inset-0 z-0 opacity-[0.035]"
        style={{
          backgroundImage: 'linear-gradient(#14162B 1px, transparent 1px), linear-gradient(90deg, #14162B 1px, transparent 1px)',
          backgroundSize: '46px 46px',
          maskImage: 'linear-gradient(to bottom, transparent, black 10%, black 90%, transparent)',
        }}
      />
      <div className="relative z-10">
        <DashboardHeader />
        <main className="mx-auto max-w-3xl px-6 py-10">
          {error && <div className="mb-6 rounded-xl border border-bad/30 bg-[#FDECEF] p-4 text-sm text-[#9B1C31]">{error}</div>}
          {notice && <div className="mb-6 rounded-xl border border-[#F2D58A] bg-[#FFF8E6] p-4 text-sm text-[#8A5A00]">{notice}</div>}

          {/* STEP 1: choose mode */}
          {step === 'mode' && (
            <>
              <h1 className="font-display text-2xl font-bold tracking-tight text-ink">Choose interview mode</h1>
              <p className="mt-1.5 text-sm text-[#4A4D68]">Pick what the interview should be based on.</p>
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
                        <div className={`flex h-5 w-5 items-center justify-center rounded-full border transition ${isSelected ? 'border-transparent bg-gradient-to-br from-[#4640DE] to-[#3B5BDB]' : 'border-[#B8BCCD] bg-white'}`}>
                          {isSelected && <div className="h-2 w-2 rounded-full bg-white" />}
                        </div>
                        <h3 className="font-display text-lg font-semibold text-ink">{m.title}</h3>
                      </div>
                      <p className="mt-2 pl-8 text-sm text-[#3F4260]">{m.subtitle}</p>
                    </div>
                  )
                })}
              </div>
              <div className="mt-10 flex justify-end">
                <button onClick={() => (mode === 'resume_jd' ? navigate('/interview/jd') : setStep('upload'))} className={primaryBtn}>
                  Continue →
                </button>
              </div>
            </>
          )}

          {/* STEP 2: upload resume */}
          {step === 'upload' && (
            <>
              <h1 className="font-display text-2xl font-bold tracking-tight text-ink">Upload your resume</h1>
              <p className="mt-1.5 text-sm text-[#4A4D68]">PDF only, up to 5MB.</p>
              <div
                onDrop={(e) => { e.preventDefault(); pickFile(e.dataTransfer.files?.[0]) }}
                onDragOver={(e) => e.preventDefault()}
                className="mt-6 rounded-2xl border-2 border-dashed border-[#B8BCCD] bg-white p-10 text-center transition hover:border-signal/50 hover:bg-[#F6F6FD]"
              >
                <input ref={fileInputRef} type="file" accept="application/pdf" onChange={(e) => pickFile(e.target.files?.[0])} className="hidden" />
                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-signal-soft text-signal ring-1 ring-signal/20">
                  <UploadIcon />
                </div>
                <p className="text-sm text-[#4A4D68]">Drag and drop your PDF here, or</p>
                <button onClick={() => fileInputRef.current?.click()} className={`mt-3 ${lightBtn}`}>Choose file</button>
                {file && (
                  <p className="mt-4 font-mono text-sm text-ink">
                    {file.name} <span className="text-muted">({(file.size / 1024).toFixed(0)} KB)</span>
                  </p>
                )}
              </div>
              <div className="mt-8 flex items-center justify-between">
                <button onClick={() => (fromJd ? navigate('/interview/jd') : setStep('mode'))} className={lightBtn}>← Back</button>
                <button onClick={handleUpload} disabled={uploading} className={primaryBtn}>
                  {uploading ? 'Parsing…' : 'Upload and parse'}
                </button>
              </div>
            </>
          )}

          {/* STEP 3: review, correct, score, start */}
          {step === 'review' && parsed && (
            <>
              <h1 className="font-display text-2xl font-bold tracking-tight text-ink">Review your resume</h1>
              <p className="mt-1.5 text-sm text-[#4A4D68]">
                Check what we read and correct it. Mode: <span className="font-semibold text-ink">{mode === 'resume_jd' ? 'Resume + JD' : 'Resume only'}</span>
              </p>

              <div className="mt-6 space-y-4">
                <Card title="Contact" empty={!parsed.contact.email && !parsed.contact.phone && parsed.contact.links.length === 0} emptyText="No contact details found at the top.">
                  <div className="space-y-1 text-sm text-[#3F4260]">
                    {parsed.contact.email && <p>Email: <span className="text-ink">{parsed.contact.email}</span></p>}
                    {parsed.contact.phone && <p>Phone: <span className="text-ink">{parsed.contact.phone}</span></p>}
                    {parsed.contact.links.map((l, i) => <p key={i} className="break-all font-mono text-xs text-muted">{l}</p>)}
                  </div>
                </Card>

                <Card title="Summary" empty={!parsed.summary} emptyText="No summary section found.">
                  <p className="text-sm text-[#3F4260]">{parsed.summary}</p>
                </Card>

                <Card title={`Skills (${skills.length})`}>
                  <ChipEditor items={skills} onChange={(v) => { setSkills(v); setDirty(true) }} />
                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <label className="text-sm font-medium text-ink">Field</label>
                    <select
                      value={domain}
                      onChange={(e) => { setDomain(e.target.value); setDirty(true) }}
                      className="rounded-lg border border-border bg-white px-3 py-2 text-sm text-ink outline-none focus:border-signal"
                    >
                      {(domains.length ? domains : [domain]).map((d) => <option key={d} value={d}>{label(d)}</option>)}
                    </select>
                    <span className="text-xs text-muted">Detected: {label(detected)}</span>
                  </div>
                  {dirty && (
                    <button onClick={saveEdits} disabled={saving} className={`mt-4 ${lightBtn}`}>
                      {saving ? 'Saving…' : 'Save changes'}
                    </button>
                  )}
                </Card>

                <Card title="Education" empty={parsed.education.length === 0}>
                  <div className="space-y-2">
                    {parsed.education.map((e, i) => (
                      <p key={i} className="text-sm text-[#3F4260]">
                        {e.institution || e.raw_text}
                        {e.date_range && <span className="ml-2 font-mono text-xs text-muted">{e.date_range}</span>}
                      </p>
                    ))}
                  </div>
                </Card>

                <Card title="Experience" empty={parsed.experience.length === 0} emptyText="No work experience found.">
                  <div className="space-y-4">
                    {parsed.experience.map((e, i) => (
                      <div key={i}>
                        <p className="text-sm font-medium text-ink">
                          {e.organization || 'Unknown organization'}
                          {e.date_range && <span className="ml-2 font-mono text-xs text-muted">{e.date_range}</span>}
                        </p>
                        <ul className="mt-1 list-inside list-disc text-sm text-[#3F4260]">
                          {e.details.slice(0, 4).map((d, j) => <li key={j}>{d}</li>)}
                        </ul>
                      </div>
                    ))}
                  </div>
                </Card>

                <Card title={`Projects (${parsed.project_details.length})`} empty={parsed.project_details.length === 0}>
                  <div className="space-y-5">
                    {parsed.project_details.map((p, i) => (
                      <div key={i}>
                        <p className="text-sm font-semibold text-ink">{p.name}</p>
                        {p.tech.length > 0 && (
                          <div className="mt-1.5 flex flex-wrap gap-1.5">
                            {p.tech.map((t, j) => (
                              <span key={j} className="rounded-full border border-border bg-paper px-2 py-0.5 text-xs text-[#3F4260]">{t}</span>
                            ))}
                          </div>
                        )}
                        {p.description && <p className="mt-1.5 text-sm text-[#3F4260]">{p.description}</p>}
                        {p.link && <p className="mt-1 break-all font-mono text-xs text-muted">{p.link}</p>}
                      </div>
                    ))}
                  </div>
                </Card>

                <Card title="Certifications" empty={parsed.certifications.length === 0}>
                  <ul className="list-inside list-disc text-sm text-[#3F4260]">
                    {parsed.certifications.map((c, i) => <li key={i}>{c}</li>)}
                  </ul>
                </Card>

                <ScoreCard score={score} />
              </div>

              <div className="mt-8 flex items-center justify-between">
                <button onClick={() => { setParsed(null); setFile(null); setScore(null); setStep('upload') }} disabled={starting} className={lightBtn}>
                  Upload a different file
                </button>
                <button onClick={handleStart} disabled={starting || saving} className={primaryBtn}>
                  {starting ? startLabel : 'Start interview →'}
                </button>
              </div>
              {starting && <p className="mt-3 text-right text-xs text-muted">This can take up to a minute. Please keep this page open.</p>}
            </>
          )}
        </main>
      </div>
    </div>
  )
}