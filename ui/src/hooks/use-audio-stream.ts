import { useCallback, useEffect, useRef, useState } from "react"

import { config } from "@/config"

/**
 * Turns the sound the agent sends into a MediaStream, which is what the bar
 * visualizer listens to. It is never played: the agent owns the speaker.
 */
export function useAudioStream() {
  const [stream, setStream] = useState<MediaStream | null>(null)
  const audio = useRef<{ context: AudioContext; out: MediaStreamAudioDestinationNode }>(null)
  const until = useRef(0)
  const peak = useRef(0)

  useEffect(() => {
    const context = new AudioContext()
    const out = context.createMediaStreamDestination()
    audio.current = { context, out }
    setStream(out.stream)
    return () => {
      audio.current = null
      void context.close()
    }
  }, [])

  const push = useCallback((data: ArrayBuffer) => {
    if (!audio.current || data.byteLength <= 4) return
    const { context, out } = audio.current
    const rate = new DataView(data).getUint32(0, true)
    const samples = new Int16Array(data, 4, (data.byteLength - 4) >> 1)
    const buffer = context.createBuffer(1, samples.length, rate)
    const channel = buffer.getChannelData(0)
    let energy = 0
    for (let i = 0; i < samples.length; i++) {
      channel[i] = samples[i] / 32768
      energy += channel[i] * channel[i]
    }
    const { gate, quietestPeak, level, contrast, peakFade } = config.bars
    const loudness = Math.sqrt(energy / samples.length)
    peak.current = Math.max(loudness, peak.current * peakFade, quietestPeak)
    const gain = loudness < gate
      ? 0 : (level * (loudness / peak.current) ** contrast) / loudness
    for (let i = 0; i < samples.length; i++) {
      channel[i] = Math.max(-1, Math.min(1, channel[i] * gain))
    }
    const start = Math.max(until.current, context.currentTime)
    if (start - context.currentTime > config.audioBacklogSeconds) return // fell behind
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(out)
    source.start(start)
    until.current = start + buffer.duration
  }, [])

  return { stream, push }
}
