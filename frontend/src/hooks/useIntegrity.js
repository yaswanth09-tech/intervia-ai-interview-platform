import { useCallback, useEffect, useRef, useState } from 'react'
import api from '../api/axios'

// Browser event -> name saved on the server
const BLOCKED = [
  ['paste', 'paste_blocked'],
  ['copy', 'copy_blocked'],
  ['cut', 'cut_blocked'],
  ['contextmenu', 'contextmenu_blocked'],
  ['drop', 'drop_blocked'],
]

export default function useIntegrity(sessionId, round, questionNo, enabled = true) {
  const supported = !!document.documentElement.requestFullscreen
  const [inFullscreen, setInFullscreen] = useState(!!document.fullscreenElement)
  const questionRef = useRef(questionNo)
  const armed = useRef(false) // true after the first time fullscreen is entered
  const wasFullscreen = useRef(false)
  const awayStart = useRef(null)

  useEffect(() => {
    questionRef.current = questionNo
  }, [questionNo])

  // Send one event. Silent: no UI, errors ignored.
  const send = useCallback(
    (type, extra = {}) => {
      if (!sessionId) return
      api
        .post(`/interview/integrity/${sessionId}`, {
          events: [
            { type, round, question_no: questionRef.current ?? null, at: new Date().toISOString(), ...extra },
          ],
        })
        .catch(() => {})
    },
    [sessionId, round]
  )

  useEffect(() => {
    if (!enabled || !sessionId) return
    const fs = !!document.fullscreenElement
    setInFullscreen(fs)
    armed.current = fs
    wasFullscreen.current = fs
    send('monitor_start')

    // One "away" period: tab hidden, window not focused, or not fullscreen
    function checkAway() {
      if (!armed.current) return
      const away = document.hidden || !document.hasFocus() || !document.fullscreenElement
      if (away && awayStart.current === null) awayStart.current = Date.now()
      if (!away && awayStart.current !== null) {
        const secs = (Date.now() - awayStart.current) / 1000
        awayStart.current = null
        send('returned', { away_seconds: Math.round(secs * 10) / 10 })
      }
    }

    const onVisibility = () => {
      if (document.hidden && armed.current) send('tab_switch')
      checkAway()
    }
    const onBlur = () =>
      setTimeout(() => {
        // A tab switch is already logged by onVisibility, so skip it here
        if (armed.current && !document.hidden && document.fullscreenElement) send('window_blur')
        checkAway()
      }, 100)
    const onFullscreen = () => {
      const now = !!document.fullscreenElement
      setInFullscreen(now)
      if (now) {
        armed.current = true
        wasFullscreen.current = true
      } else if (wasFullscreen.current) {
        send('fullscreen_exit')
      }
      checkAway()
    }

    document.addEventListener('visibilitychange', onVisibility)
    document.addEventListener('fullscreenchange', onFullscreen)
    window.addEventListener('blur', onBlur)
    window.addEventListener('focus', checkAway)

    // Block paste, copy, cut, right-click and drop, and log each attempt
    const blockers = BLOCKED.map(([name, type]) => {
      const fn = (e) => {
        e.preventDefault()
        send(type)
      }
      document.addEventListener(name, fn)
      return [name, fn]
    })
    const noDrag = (e) => e.preventDefault()
    document.addEventListener('dragstart', noDrag)

    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      document.removeEventListener('fullscreenchange', onFullscreen)
      window.removeEventListener('blur', onBlur)
      window.removeEventListener('focus', checkAway)
      blockers.forEach(([name, fn]) => document.removeEventListener(name, fn))
      document.removeEventListener('dragstart', noDrag)
    }
  }, [enabled, sessionId, send])

  const enterFullscreen = () => {
    document.documentElement.requestFullscreen?.().catch(() => {})
  }

  return { blocked: enabled && supported && !inFullscreen, enterFullscreen }
}