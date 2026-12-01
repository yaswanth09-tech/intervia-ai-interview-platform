import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import DashboardHeader from '../components/DashboardHeader'
import api from '../api/axios'
import useIntegrity from '../hooks/useIntegrity'
import FullscreenGate from '../components/FullscreenGate'

export default function MCQTest() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const sessionId = searchParams.get('session_id')

  const [data, setData] = useState(null) // { done, answered, total, question }
  const [selected, setSelected] = useState('')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const integrity = useIntegrity(sessionId, 'mcq', data ? data.answered + 1 : null, !!data && !data.done)

  // Load the first (or current) question
  useEffect(() => {
    if (!sessionId) {
      setError('No active session found.')
      setLoading(false)
      return
    }
    api
      .post(`/interview/mcq/begin/${sessionId}`)
      .then((res) => setData(res.data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not start the MCQ round.'))
      .finally(() => setLoading(false))
  }, [sessionId])

  async function handleNext() {
    if (!selected) return
    setSubmitting(true)
    setError('')
    try {
      const res = await api.post('/interview/mcq/answer', {
        session_id: sessionId,
        question_id: data.question.id,
        selected_option: selected,
      })
      setData(res.data)
      setSelected('')
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save your answer. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  const shell = (content) => (
    <div className="relative min-h-screen overflow-x-hidden bg-paper font-body">
      <div className="relative z-10">
        <DashboardHeader />
        <main className="mx-auto max-w-2xl px-6 py-10">{content}</main>
      </div>
    </div>
  )

  if (loading) {
    return shell(<p className="text-center text-sm text-muted">Loading your questions…</p>)
  }

  if (!data) {
    return shell(
      <div className="rounded-xl border border-bad/30 bg-[#FDECEF] p-4 text-sm text-[#9B1C31]">
        {error || 'No questions available.'}
      </div>
    )
  }
  // Not in fullscreen: hide the question until the student goes back in
  if (!data.done && integrity.blocked) {
    return shell(<FullscreenGate onEnter={integrity.enterFullscreen} />)
  }

  // Finished: no scores are shown here (results come at the very end)
  if (data.done) {
    return shell(
      <div className="rounded-2xl border border-border bg-white p-6 text-center shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
        <h1 className="font-display text-xl font-bold text-ink">MCQ round complete</h1>
        <p className="mt-2 text-sm text-[#4A4D68]">
          You answered {data.answered} questions. Your results will be shown at the end of the full
          interview.
        </p>
        <button
          onClick={goToDescriptive}
          className="mt-6 rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110"
        >
          Continue to descriptive round →
        </button>
      </div>
    )
  }

  const q = data.question
  const progress = (data.answered / data.total) * 100

  return shell(
    <>
      <div className="mb-6">
        <div className="mb-2 flex items-center justify-between text-xs font-semibold text-muted">
          <span>Question {data.answered + 1} of up to {data.total}</span>
          <span>Skill: {q.skill}</span>
        </div>
        <div className="h-1.5 w-full rounded-full bg-border">
          <div
            className="h-full rounded-full bg-signal transition-all duration-300"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-bad/30 bg-[#FDECEF] p-3 text-sm text-[#9B1C31]">
          {error}
        </div>
      )}

      <div className="rounded-2xl border border-border bg-white p-6 shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
        <h2 className="select-none whitespace-pre-wrap text-lg font-semibold leading-relaxed text-ink">
          {q.question}
        </h2>
        <div className="mt-6 space-y-3">
          {q.options.map((opt, i) => {
            const isSelected = selected === opt
            return (
              <button
                key={i}
                onClick={() => setSelected(opt)}
                className={`flex w-full items-center gap-3 rounded-lg border p-4 text-left text-sm font-medium transition ${
                  isSelected
                    ? 'border-signal bg-signal-soft text-signal'
                    : 'border-border bg-paper text-ink hover:border-signal/40'
                }`}
              >
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-bold ${
                    isSelected ? 'border-transparent bg-signal text-white' : 'border-border bg-white text-muted'
                  }`}
                >
                  {String.fromCharCode(65 + i)}
                </span>
                <span>{opt}</span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="mt-8 flex justify-end">
        <button
          onClick={handleNext}
          disabled={!selected || submitting}
          className="rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110 disabled:opacity-50"
        >
          {submitting ? 'Saving…' : 'Next →'}
        </button>
      </div>
    </>
  )
}

// Ask for the microphone now (monitor is off here), so no popup appears later in fullscreen
async function goToDescriptive() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.getTracks().forEach((t) => t.stop())
    } catch {
      // Denied: the student can still type their answers
    }
    navigate(`/interview/descriptive?session_id=${sessionId}`)
}