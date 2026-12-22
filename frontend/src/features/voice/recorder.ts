import { useCallback, useEffect, useRef, useState } from 'react'

/** Backend limits: 10 MiB of audio and 30 s of decoded speech. We stop a little early. */
export const MAX_AUDIO_BYTES = 10 * 1024 * 1024
export const MAX_SECONDS = 30
const AUTO_STOP_MS = 29_000

const MIME_CANDIDATES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']

export type RecorderState = 'idle' | 'requesting' | 'recording'
export type RecorderFailure = 'unsupported' | 'denied' | 'no_device' | 'too_large' | 'empty' | 'failed'

export function pickMimeType(isSupported: (type: string) => boolean = t => MediaRecorder.isTypeSupported(t)): string | undefined {
  return MIME_CANDIDATES.find(type => {
    try {
      return isSupported(type)
    } catch {
      return false
    }
  })
}

export function recorderSupported(): boolean {
  return typeof window !== 'undefined' && typeof window.MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia
}

/**
 * Microphone recorder built on MediaRecorder. The stream is released as soon
 * as recording stops or the component unmounts, so the mic light goes off.
 */
export function useRecorder(onDone: (audio: Blob) => void) {
  const [state, setState] = useState<RecorderState>('idle')
  const [elapsed, setElapsed] = useState(0)
  const [failure, setFailure] = useState<RecorderFailure | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const chunks = useRef<Blob[]>([])
  const timers = useRef<{ tick?: number; stop?: number }>({})
  const cancelled = useRef(false)
  const doneRef = useRef(onDone)
  useEffect(() => {
    doneRef.current = onDone
  }, [onDone])

  const release = useCallback(() => {
    window.clearInterval(timers.current.tick)
    window.clearTimeout(timers.current.stop)
    stream.current?.getTracks().forEach(track => track.stop())
    stream.current = null
    recorder.current = null
  }, [])

  useEffect(
    () => () => {
      cancelled.current = true
      if (recorder.current?.state === 'recording') recorder.current.stop()
      release()
    },
    [release],
  )

  const start = useCallback(async () => {
    setFailure(null)
    if (!recorderSupported()) {
      setFailure('unsupported')
      return
    }
    setState('requesting')
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (error) {
      const name = error instanceof DOMException ? error.name : ''
      setFailure(name === 'NotAllowedError' || name === 'SecurityError' ? 'denied' : name === 'NotFoundError' ? 'no_device' : 'failed')
      setState('idle')
      return
    }
    const mimeType = pickMimeType()
    const rec = new MediaRecorder(stream.current, mimeType ? { mimeType } : undefined)
    chunks.current = []
    cancelled.current = false
    rec.ondataavailable = event => {
      if (event.data.size > 0) chunks.current.push(event.data)
    }
    rec.onstop = () => {
      const type = rec.mimeType || mimeType || 'audio/webm'
      release()
      setState('idle')
      if (cancelled.current) return
      const audio = new Blob(chunks.current, { type })
      if (audio.size === 0) setFailure('empty')
      else if (audio.size > MAX_AUDIO_BYTES) setFailure('too_large')
      else doneRef.current(audio)
    }
    recorder.current = rec
    rec.start(1000)
    const began = Date.now()
    setElapsed(0)
    setState('recording')
    timers.current.tick = window.setInterval(() => setElapsed(Math.floor((Date.now() - began) / 1000)), 250)
    timers.current.stop = window.setTimeout(() => {
      if (rec.state === 'recording') rec.stop()
    }, AUTO_STOP_MS)
  }, [release])

  const stop = useCallback(() => {
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }, [])

  const cancel = useCallback(() => {
    cancelled.current = true
    if (recorder.current?.state === 'recording') recorder.current.stop()
    else release()
    setState('idle')
  }, [release])

  return { state, elapsed, failure, start, stop, cancel }
}
