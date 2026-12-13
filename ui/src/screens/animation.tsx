import lottie from "lottie-web/build/player/lottie_light" // the player without eval
import { useEffect, useRef } from "react"

import { animations, type AnimationName } from "@/animations"
import { cn } from "@/lib/utils"

export function Animation({ name, loop = true, className }: {
  name: AnimationName
  loop?: boolean
  className?: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const art = animations[name]
  const picture = typeof art === "string" ? art : null

  useEffect(() => {
    if (typeof art === "string") return
    const player = lottie.loadAnimation({
      container: box.current!,
      renderer: "svg",
      loop,
      // The player writes into the data it is given, so each gets its own copy
      animationData: structuredClone(art),
    })
    return () => player.destroy()
  }, [art, loop])

  if (picture) {
    return <img src={picture} alt="" aria-hidden className={cn("pointer-events-none object-contain", className)} />
  }

  return <div ref={box} aria-hidden className={cn("pointer-events-none", className)} />
}
