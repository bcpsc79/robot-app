import { useEffect, useState, type ReactNode } from "react"

import { config } from "@/config"
import type { Box } from "@/hooks/use-faces"
import { cn } from "@/lib/utils"

/** The camera as a mirror, with a box around each face. It keeps its place
 *  whether or not there is a picture, so nothing around it ever jumps: until the
 *  first picture arrives, and while the camera is away, `children` show there. */
export function CameraView({ camera, faces, className, children }: {
  camera: string
  faces: Box[]
  className?: string
  children?: ReactNode
}) {
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const [live, setLive] = useState(false) // a picture has arrived

  useEffect(() => {
    if (!failed) return
    const timer = window.setTimeout(() => {
      setFailed(false)
      setAttempt((n) => n + 1)
    }, config.cameraRetryMs)
    return () => window.clearTimeout(timer)
  }, [failed])

  return (
    <div className={cn("relative", className)}>
      {!live && <div className="absolute inset-0 flex flex-col">{children}</div>}
      {camera && !failed && (
        <div className={cn("absolute inset-0 flex items-center justify-center transition-opacity duration-300",
                           !live && "opacity-0")}>
          <div className="relative aspect-4/3 h-full -scale-x-100 overflow-hidden rounded-lg">
            <img
              key={attempt}
              src={`${camera}/camera`}
              alt=""
              className="size-full object-cover"
              onLoad={() => setLive(true)}
              onError={() => {
                setLive(false)
                setFailed(true)
              }}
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
      )}
    </div>
  )
}
