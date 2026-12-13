import { motion } from "motion/react"

import type { Faces } from "@/hooks/use-faces"
import { cn } from "@/lib/utils"
import { Animation } from "@/screens/animation"
import { CameraView } from "@/screens/camera-view"
import { strings } from "@/strings"

/** The live camera while a face is learnt: the face found, a countdown, then
 *  every picture as it is taken. */
export function RememberScreen({ camera, seen, problem }: {
  camera: string
  seen: Faces
  problem: string // the last try failed
}) {
  const { faces, shots, wanted, countdown, hint, name } = seen

  return (
    <main className="flex h-full gap-2 p-2">
      <div className="relative min-w-0 flex-1">
        <CameraView camera={camera} faces={faces} className="h-full">
          <Animation name="idle" className="min-h-0 flex-1" />
        </CameraView>
        {name && (
          <p className="bg-background/85 absolute top-2 left-2 max-w-3/5 truncate rounded-lg px-3 py-1 text-2xl font-semibold">
            {name}
          </p>
        )}
        {countdown > 0 && (
          <motion.p
            key={countdown}
            className="bg-background/80 absolute top-2 right-2 w-24 rounded-lg text-center text-6xl font-semibold"
            initial={{ scale: 1.5, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
          >
            {countdown}
          </motion.p>
        )}
        {shots > 0 && (
          <motion.div
            key={shots}
            className="bg-foreground absolute inset-0 rounded-lg"
            initial={{ opacity: 0.85 }}
            animate={{ opacity: 0 }}
            transition={{ duration: 0.35, ease: "easeOut" }}
          />
        )}
        <p className={cn(
          "bg-background/85 absolute inset-x-2 bottom-2 rounded-lg py-1 text-center text-xl font-semibold first-letter:uppercase",
          problem && "text-destructive")}>
          {problem || hint || strings.lookAtCamera}
        </p>
      </div>
      <aside className="flex w-20 shrink-0 flex-col items-center gap-1">
        <p className="text-3xl font-semibold tabular-nums" aria-label={strings.captured}>
          {shots} / {wanted || "-"}
        </p>
        {Array.from({ length: shots }, (_, index) => (
          <motion.img
            key={index}
            src={`${camera}/shot/${index}`}
            alt=""
            className="border-primary size-12 shrink-0 -scale-x-100 rounded-md border-2 object-cover"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
          />
        ))}
        {Array.from({ length: Math.max(0, wanted - shots) }, (_, index) => (
          <div key={index} className="bg-muted size-12 shrink-0 rounded-md" />
        ))}
      </aside>
    </main>
  )
}
