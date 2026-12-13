import { useEffect, useState } from "react"

/** x, y, width, height, each as a part of the picture */
export type Box = [number, number, number, number]

export interface Faces {
  faces: Box[]
  shots: number // pictures taken of someone being remembered
  wanted: number
  countdown: number
  hint: string // why no picture could be taken just now
  name: string // who is being remembered
}

const none: Faces = { faces: [], shots: 0, wanted: 0, countdown: 0, hint: "", name: "" }

export function useFaces(camera: string) {
  const [seen, setSeen] = useState(none)
  useEffect(() => {
    if (!camera) return
    const events = new EventSource(`${camera}/faces`)
    events.onmessage = ({ data }) => setSeen(JSON.parse(data))
    events.onerror = () => setSeen(none)
    return () => {
      events.close()
      setSeen(none)
    }
  }, [camera])
  return seen
}
