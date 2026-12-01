import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import DashboardHeader from '../components/DashboardHeader'
import api from '../api/axios'
import useIntegrity from '../hooks/useIntegrity'
import FullscreenGate from '../components/FullscreenGate'

export default function DescriptiveRound() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const sessionId = searchParams.get('session_id')

  const [questions, setQuestions] = useState([])
  const [index, setIndex] = useState(0)
  const [done, setDone] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const [mode, setMode] = useState('text') // 'text' | 'voice'
  const [textAnswer, setTextAnswer] = useState('')
  const [isRecording, setIsRecording] = useState(false)
  const [recordedBlob, setRecordedBlob] = useState(null)
  const [transcript, setTranscript] = useState('')
  const [transcribing, setTranscribing] = useState(false)
  const mediaRecorderRef = useRef(null)
  const chunksRef = useRef([])

  // Load questions. After a refresh, continue at the first unanswered one.
  useEffect(() => {
    if (!sessionId) {
      setError('No active session found.')
      setLoading(false)
      return
    }
    api
      .post(`/interview/descriptive/begin/${sessionId}`)
      .then((res) => {
        const qs = res.data.questions
        const answered = new Set(res.data.answered_ids)
        const first = qs.findIndex((q) => !answered.has(q.id))
        setQuestions(qs)
        if (first === -1) setDone(true)
        else setIndex(first)
      })
      .catch((err) => setError(err.response?.data?.detail || 'Could not load the descriptive round.'))
      .finally(() => setLoading(false))
  }, [sessionId])

  const current = questions[index]
  const integrity = useIntegrity(sessionId, 'descriptive', index + 1, !!current && !done)

  // Leave fullscreen when the round is finished
  useEffect(() => {
    if (done && document.fullscreenElement) document.exitFullscreen().catch(() => {})
  }, [done])
  async function transcribeBlob(blob) {
    setTranscribing(true)
    setTranscript('')
    setError('')
    try {
      const form = new FormData()
      form.append('file', blob, 'answer.webm')
      const res = await api.post(`/interview/answer/transcribe?session_id=${sessionId}`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setTranscript(res.data.text)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not transcribe. Please record again.')
    } finally {
      setTranscribing(false)
    }
  }
  async function startRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data)
      }
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        setRecordedBlob(blob)
        stream.getTracks().forEach((t) => t.stop())
        transcribeBlob(blob)
      }
      recorder.start()
      mediaRecorderRef.current = recorder
      setIsRecording(true)
      setRecordedBlob(null)
      setTranscript('')
    } catch {
      setError('Microphone access denied. Switch to typing instead.')
    }
  }

  function stopRecording() {
    mediaRecorderRef.current?.stop()
    setIsRecording(false)
  }

  // After a saved answer: next question, or finish the round
  async function moveOn() {
    setTextAnswer('')
    setRecordedBlob(null)
    setTranscript('')
    if (index < questions.length - 1) {
      setIndex(index + 1)
      return
    }
    await api.post(`/interview/descriptive/finish/${sessionId}`)
    // Score now. If this fails, the results page (Step 7) will ask again.
    await api.post(`/interview/score/${sessionId}`).catch(() => {})
    setDone(true)
  }

  // One helper for text, voice and skip
  async function send(request, fallbackMessage) {
    setSubmitting(true)
    setError('')
    try {
      await request()
      await moveOn()
    } catch (err) {
      setError(err.response?.data?.detail || fallbackMessage)
    } finally {
      setSubmitting(false)
    }
  }

  function handleSubmit() {
    if (mode === 'text') {
      if (!textAnswer.trim()) return setError('Please write an answer, or skip.')
      send(
        () =>
          api.post('/interview/answer/text', {
            session_id: sessionId,
            question_id: current.id,
            answer_text: textAnswer.trim(),
          }),
        'Could not save your answer.'
      )
    } else {
      if (!transcript) return setError('Record an answer first, or skip.')
      send(
        () =>
          api.post('/interview/answer/text', {
            session_id: sessionId,
            question_id: current.id,
            answer_text: transcript,
            answer_type: 'voice',
          }),
        'Could not save your answer.'
      )
    }
  }

  function handleSkip() {
    send(
      () => api.post('/interview/answer/skip', { session_id: sessionId, question_id: current.id }),
      'Could not skip this question.'
    )
  }

  const shell = (content) => (
    <div className="relative min-h-screen overflow-x-hidden bg-paper font-body">
      <div className="relative z-10">
        <DashboardHeader />
        <main className="mx-auto max-w-2xl px-6 py-10">{content}</main>
      </div>
    </div>
  )

  if (loading) return shell(<p className="text-center text-sm text-muted">Loading your questions…</p>)

  if (done) {
    return shell(
      <div className="rounded-2xl border border-border bg-white p-6 text-center shadow-[0_10px_30px_-24px_rgba(20,22,43,0.25)]">
        <h1 className="font-display text-xl font-bold text-ink">Interview questions complete</h1>
          <p className="mt-2 text-sm text-[#4A4D68]">
          Your answers are saved. Click below to see your results.
        </p>
        <button
          onClick={() => navigate(`/interview/results?session_id=${sessionId}`)}
          className="mt-6 rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110"
        >
          View my results →
        </button>
      </div>
    )
  }

  if (!current) {
    return shell(
      <div className="rounded-xl border border-bad/30 bg-[#FDECEF] p-4 text-sm text-[#9B1C31]">
        {error || 'No questions available.'}
      </div>
    )
  }
  if (integrity.blocked) {
    return shell(<FullscreenGate onEnter={integrity.enterFullscreen} />)
  }
  const progress = (index / questions.length) * 100
  const label = current.kind === 'project' ? `Project: ${current.label}` : `Skill: ${current.label}`

  return shell(
    <>
      <div className="mb-6">
        <div className="mb-2 flex items-center justify-between text-xs font-semibold text-muted">
          <span>Question {index + 1} of {questions.length}</span>
          <span>{label}</span>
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
          {current.question}
        </h2>

        <div className="mt-5 flex gap-2">
          {['text', 'voice'].map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                mode === m ? 'bg-signal text-white' : 'border border-border bg-white text-muted'
              }`}
            >
              {m === 'text' ? 'Type answer' : 'Record answer'}
            </button>
          ))}
        </div>

        <div className="mt-4">
          {mode === 'text' ? (
            <textarea
              value={textAnswer}
              onChange={(e) => setTextAnswer(e.target.value)}
              rows={7}
              placeholder="Type your answer here…"
              className="w-full rounded-lg border border-border bg-paper p-3 text-sm text-ink outline-none focus:border-signal"
            />
          ) : (
            <div className="rounded-lg border border-border bg-paper p-6 text-center">
              {!isRecording && !recordedBlob && (
                <button
                  onClick={startRecording}
                  className="rounded-full bg-signal px-6 py-3 text-sm font-medium text-white hover:brightness-110"
                >
                  ● Start recording
                </button>
              )}
              {isRecording && (
                <button
                  onClick={stopRecording}
                  className="animate-pulse rounded-full bg-bad px-6 py-3 text-sm font-medium text-white"
                >
                  ■ Stop recording
                </button>
              )}
              {recordedBlob && !isRecording && (
                <div>
                  <audio controls src={URL.createObjectURL(recordedBlob)} className="mx-auto mb-3" />
                  {transcribing ? (
                    <p className="mb-3 text-sm text-muted">Converting your speech to text…</p>
                  ) : (
                    transcript && (
                      <p className="mb-3 whitespace-pre-wrap rounded-lg border border-border bg-white p-3 text-left text-sm text-ink">
                        {transcript}
                      </p>
                    )
                  )}
                  <button onClick={startRecording} className="text-sm text-muted underline hover:text-ink">
                    Re-record
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="mt-8 flex gap-3">
        <button
          onClick={handleSkip}
          disabled={submitting || isRecording}
          className="rounded-lg border border-border bg-white px-4 py-2 text-sm font-medium text-muted transition hover:border-ink disabled:opacity-50"
        >
          Skip question
        </button>
        <button
          onClick={handleSubmit}
          disabled={submitting || isRecording || transcribing}
          className="ml-auto rounded-lg bg-gradient-to-r from-[#4640DE] via-[#5A3FD6] to-[#3B5BDB] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(70,64,222,0.6)] transition hover:brightness-110 disabled:opacity-50"
        >
          {submitting
            ? mode === 'voice' ? 'Transcribing…' : 'Saving…'
            : index < questions.length - 1 ? 'Submit & next →' : 'Submit & finish'}
        </button>
      </div>
    </>
  )
}