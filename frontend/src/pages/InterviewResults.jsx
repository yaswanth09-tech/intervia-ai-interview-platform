import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import DashboardHeader from '../components/DashboardHeader'
import ScoreCard from '../components/ScoreCard'
import api from '../api/axios'

const TABS = ['Resume Rating', 'Test Results', 'Skill Gaps & Roadmap', 'Integrity']

const LIGHT = {
  green: { label: 'Green', cls: 'bg-[#E6F6EC] text-[#1B7F3B]' },
  amber: { label: 'Amber', cls: 'bg-[#FFF4DB] text-[#8A5A00]' },
  red: { label: 'Red', cls: 'bg-[#FDECEF] text-[#9B1C31]' },
  not_evidenced: { label: 'Not evidenced', cls: 'bg-[#FDECEF] text-[#9B1C31]' },
  not_assessed: { label: 'Not assessed', cls: 'bg-paper text-muted' },
}

const card =
  'rounded-2xl border border-border bg-white p-6 shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]'

function Badge({ status }) {
  const l = LIGHT[status] || LIGHT.not_assessed
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${l.cls}`}>{l.label}</span>
}

const fmt = (v) => (v === null || v === undefined ? '–' : v)

// ---------- Tab 1: Resume Rating (placeholder, filled in next step) ----------
function ResumeTab({ report }) {
  const [score, setScore] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const params = report.jd_id ? { jd_id: report.jd_id } : {}
    api
      .get(`/resume/${report.resume_id}/score`, { params })
      .then((res) => setScore(res.data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load the resume rating.'))
  }, [report.resume_id, report.jd_id])

  if (error) return <div className={card}>{error}</div>
  if (!score) return <p className="text-sm text-muted">Loading resume rating…</p>
  return <ScoreCard score={score} />
}

// ---------- Tab 2: Test Results ----------
function TestTab({ results }) {
  const { overall, mcq, descriptive, formulas } = results
  return (
    <div className="space-y-6">
      <div className={card}>
        <p className="text-xs font-semibold uppercase text-muted">Overall interview score</p>
        <div className="mt-2 flex items-center gap-3">
          <span className="font-display text-4xl font-bold text-ink">{overall.score}</span>
          <span className="text-sm text-muted">/ 100</span>
          <Badge status={overall.status} />
        </div>
        <p className="mt-2 text-sm text-[#4A4D68]">
          MCQ {fmt(overall.mcq_score)} · Descriptive {fmt(overall.descriptive_score)}
        </p>
      </div>

      <div className={card}>
        <h3 className="font-display text-lg font-bold text-ink">MCQ results by skill</h3>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="py-2">Skill</th><th>Correct</th><th>Easy</th><th>Medium</th>
                <th>Hard</th><th>Score</th><th>Avg time</th>
              </tr>
            </thead>
            <tbody>
              {mcq.per_skill.map((r) => (
                <tr key={r.skill} className="border-t border-border">
                  <td className="py-2 font-medium text-ink">{r.skill}</td>
                  <td>{r.correct}/{r.answered}</td>
                  {['easy', 'medium', 'hard'].map((lv) => (
                    <td key={lv}>{r.levels[lv].correct}/{r.levels[lv].asked}</td>
                  ))}
                  <td>{fmt(r.score)}</td>
                  <td>{r.avg_seconds}s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {(mcq.questions || []).length > 0 && (
        <div className={card}>
          <h3 className="font-display text-lg font-bold text-ink">Time per MCQ</h3>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-muted">
                <tr><th className="py-2">#</th><th>Skill</th><th>Level</th><th>Result</th><th>Time</th></tr>
              </thead>
              <tbody>
                {mcq.questions.map((q) => (
                  <tr key={q.n} className="border-t border-border">
                    <td className="py-2">{q.n}</td>
                    <td className="font-medium text-ink">{q.skill}</td>
                    <td>{q.level}</td>
                    <td>{q.correct ? 'Correct' : 'Wrong'}</td>
                    <td>{q.seconds}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <div className={card}>
        <h3 className="font-display text-lg font-bold text-ink">
          Descriptive answers ({descriptive.skipped} of {descriptive.total} skipped)
        </h3>
        <div className="mt-4 space-y-4">
          {descriptive.answers.map((a) => (
            <div key={a.id} className="rounded-lg border border-border p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-muted">
                <span>{a.kind === 'project' ? 'Project' : 'Skill'}: {a.label}</span>
                <span>
                  {a.skipped ? 'Skipped (0)' : `Score ${a.score}`}
                  {a.seconds != null && ` · ${a.seconds}s`}
                </span>
              </div>
              <p className="mt-2 text-sm font-medium text-ink">{a.question}</p>
              {!a.skipped && (
                <>
                  <p className="mt-2 whitespace-pre-wrap text-sm text-[#4A4D68]">{a.answer_text}</p>
                  <p className="mt-2 text-xs text-muted">
                    Correctness {a.scores.correctness} · Relevance {a.scores.relevance} · Completeness{' '}
                    {a.scores.completeness} · Communication {a.scores.communication}
                  </p>
                  <p className="mt-1 text-xs text-muted">{a.scores.justification}</p>
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className={card}>
        <h3 className="font-display text-lg font-bold text-ink">How the scores are calculated</h3>
        <ul className="mt-3 space-y-2 text-sm text-[#4A4D68]">
          {Object.entries(formulas).map(([k, v]) => (
            <li key={k}><span className="font-semibold text-ink">{k.replace(/_/g, ' ')}:</span> {v}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted">
          Each skill has only a few questions, so these results are indicative, not final.
        </p>
      </div>
    </div>
  )
}

// ---------- Tab 3: Skill gaps + roadmap tree ----------
function GapsTab({ results, roadmap }) {
  return (
    <div className="space-y-6">
      <div className={card}>
        <h3 className="font-display text-lg font-bold text-ink">Skill gap table</h3>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="py-2">Skill</th><th>In resume</th><th>MCQ</th>
                <th>Descriptive</th><th>Combined</th><th>Status</th>
              </tr>
            </thead>
            <tbody>
              {results.skills.map((s) => (
                <tr key={s.skill} className="border-t border-border">
                  <td className="py-2 font-medium text-ink">{s.skill}</td>
                  <td>{s.resume_status === 'missing' ? 'No' : 'Yes'}</td>
                  <td>{fmt(s.mcq_score)}</td>
                  <td>{fmt(s.descriptive_score)}</td>
                  <td>{fmt(s.score)}</td>
                  <td><Badge status={s.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-muted">
          Green 70 and above · Amber 40 to 69.9 · Red below 40. "Not assessed" means we did not test
          that skill, so nothing is claimed about it.
        </p>
      </div>

      <div className={card}>
        <h3 className="font-display text-lg font-bold text-ink">Learning roadmap</h3>
        {roadmap.length === 0 ? (
          <p className="mt-3 text-sm text-[#4A4D68]">No weak or missing skills were found. Nothing to add.</p>
        ) : (
          <ul className="mt-4 space-y-5">
            {roadmap.map((t) => (
              <li key={t.topic}>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-ink">{t.topic}</span>
                  <Badge status={t.status} />
                </div>
                <p className="text-xs text-muted">{t.reason}</p>
                <ul className="ml-2 mt-2 space-y-1 border-l-2 border-border pl-4">
                  {t.subtopics.map((s) => (
                    <li key={s} className="text-sm text-[#4A4D68]">{s}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-4 text-xs text-muted">
          Topics are listed from most urgent to least urgent. They are general study topics, not
          statements about you.
        </p>
      </div>
    </div>
  )
}


// ---------- Tab 4: Integrity ----------
const EVENT_LABEL = {
  tab_switch: 'Tab switches',
  window_blur: 'Window focus lost',
  fullscreen_exit: 'Fullscreen exits',
  paste_blocked: 'Paste blocked',
  copy_blocked: 'Copy blocked',
  cut_blocked: 'Cut blocked',
  contextmenu_blocked: 'Right-click blocked',
  drop_blocked: 'Drop blocked',
}
const FLAG = {
  low: 'bg-[#E6F6EC] text-[#1B7F3B]',
  medium: 'bg-[#FFF4DB] text-[#8A5A00]',
  high: 'bg-[#FDECEF] text-[#9B1C31]',
}

function IntegrityTab({ integrity }) {
  const s = integrity.summary
  return (
    <div className="space-y-6">
      {!integrity.monitored ? (
        <div className={card}>
          <h3 className="font-display text-lg font-bold text-ink">Integrity</h3>
          <p className="mt-3 text-sm text-[#4A4D68]">No integrity monitoring data was recorded for this interview.</p>
        </div>
      ) : (
        <>
          <div className={card}>
            <p className="text-xs font-semibold uppercase text-muted">Integrity flag</p>
            <div className="mt-2 flex items-center gap-3">
              <span className={`rounded-full px-3 py-1 text-sm font-semibold ${FLAG[s.flag]}`}>
                {s.flag.charAt(0).toUpperCase() + s.flag.slice(1)}
              </span>
              <span className="text-sm text-[#4A4D68]">
                {s.total} events · {s.away_seconds}s away from the test
              </span>
            </div>
            <p className="mt-2 text-xs text-muted">Rule: {s.rule}</p>
          </div>

          <div className={card}>
            <h3 className="font-display text-lg font-bold text-ink">Events by type</h3>
            <table className="mt-4 w-full text-left text-sm">
              <tbody>
                {Object.entries(EVENT_LABEL).map(([k, label]) => (
                  <tr key={k} className="border-t border-border">
                    <td className="py-2 text-ink">{label}</td>
                    <td className="text-right font-mono">{s.counts[k]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {s.per_question.length > 0 && (
            <div className={card}>
              <h3 className="font-display text-lg font-bold text-ink">Events by question</h3>
              <table className="mt-4 w-full text-left text-sm">
                <thead className="text-xs text-muted">
                  <tr><th className="py-2">Round</th><th>Question</th><th>Events</th></tr>
                </thead>
                <tbody>
                  {s.per_question.map((r, i) => (
                    <tr key={i} className="border-t border-border">
                      <td className="py-2">{r.round === 'mcq' ? 'MCQ' : 'Descriptive'}</td>
                      <td>{r.question_no ?? '–'}</td>
                      <td>{r.events}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {s.timeline.length > 0 && (
            <div className={card}>
              <h3 className="font-display text-lg font-bold text-ink">Timeline</h3>
              <ul className="mt-4 max-h-72 space-y-1 overflow-y-auto text-xs text-[#4A4D68]">
                {s.timeline.map((e, i) => (
                  <li key={i} className="font-mono">
                    {e.at ? new Date(e.at).toLocaleTimeString() : '–'} ·{' '}
                    {e.round === 'mcq' ? 'MCQ' : 'Desc'} Q{e.question_no ?? '–'} ·{' '}
                    {e.type === 'returned' ? `returned after ${e.away_seconds}s` : EVENT_LABEL[e.type] || e.type}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
      <p className="rounded-lg border border-border bg-paper p-3 text-xs text-muted">{integrity.note}</p>
    </div>
  )
}


export default function InterviewResults() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const sessionId = searchParams.get('session_id')

  const [report, setReport] = useState(null)
  const [tab, setTab] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!sessionId) {
      setError('No active session found.')
      setLoading(false)
      return
    }
    // Scoring is safe to call again: it returns the saved results
    api
      .post(`/interview/score/${sessionId}`)
      .then(() => api.get(`/interview/report/${sessionId}`))
      .then((res) => setReport(res.data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load your results.'))
      .finally(() => setLoading(false))
  }, [sessionId])

  const shell = (content) => (
    <div className="relative min-h-screen overflow-x-hidden bg-paper font-body">
      <div className="relative z-10">
        <DashboardHeader />
        <main className="mx-auto max-w-4xl px-6 py-10">{content}</main>
      </div>
    </div>
  )

  if (loading) return shell(<p className="text-center text-sm text-muted">Scoring your interview… this can take a little while.</p>)

  if (!report) {
    return shell(
      <div className="rounded-xl border border-bad/30 bg-[#FDECEF] p-4 text-sm text-[#9B1C31]">
        {error || 'No results available.'}
      </div>
    )
  }

  return shell(
    <>
      <h1 className="font-display text-2xl font-bold text-ink">Your interview results</h1>
      <div className="mt-5 flex flex-wrap gap-2">
        {TABS.map((t, i) => (
          <button
            key={t}
            onClick={() => setTab(i)}
            className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
              tab === i ? 'bg-signal text-white' : 'border border-border bg-white text-muted hover:text-ink'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="mt-6">
        {tab === 0 && <ResumeTab report={report} />}
        {tab === 1 && <TestTab results={report.results} />}
        {tab === 2 && <GapsTab results={report.results} roadmap={report.roadmap} />}
        {tab === 3 && <IntegrityTab integrity={report.integrity} />}
      </div>

      <button
        onClick={() => navigate('/dashboard')}
        className="mt-8 rounded-lg border border-border bg-white px-4 py-2 text-sm font-medium text-ink transition hover:border-signal hover:bg-signal-soft hover:text-signal"
      >
        Back to Dashboard
      </button>
    </>
  )
}