import { useEffect, useState } from "react"

import { config } from "@/config"
import type { Box } from "@/hooks/use-faces"
import { cn } from "@/lib/utils"

/** The camera as a mirror, with a box around each face. */
export function CameraView({ camera, faces, className }: {
  camera: string
  faces: Box[]
  className?: string
}) {
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!failed) return
    const timer = window.setTimeout(() => {
      setFailed(false)
      setAttempt((n) => n + 1)
    }, config.cameraRetryMs)
    return () => window.clearTimeout(timer)
  }, [failed])

  if (!camera || failed) return null
  return (
    <div className={cn("flex items-center justify-center", className)}>
      <div className="relative aspect-4/3 h-full -scale-x-100 overflow-hidden rounded-lg">
        <img
          key={attempt}
          src={`${camera}/camera`}
          alt=""
          className="size-full object-cover"
          onError={() => setFailed(true)}
        />
        {faces.map(([x, y, w, h], index) => (
          <div
            key={index}
            className="border-primary absolute rounded-lg border-4"
            style={{ left: `${x * 100}%`, top: `${y * 100}%`,
                     width: `${w * 100}%`, height: `${h * 100}%` }}
          />
        ))}
      </div>
    </div>
  )
}
