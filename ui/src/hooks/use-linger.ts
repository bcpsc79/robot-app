import { useEffect, useState } from "react"

/** True while `on`, and for `ms` after. */
export function useLinger(on: boolean, ms: number) {
  const [lingering, setLingering] = useState(on)
  useEffect(() => {
    if (on) return setLingering(true)
    const timer = window.setTimeout(() => setLingering(false), ms)
    return () => window.clearTimeout(timer)
  }, [on, ms])
  return on || lingering
}
