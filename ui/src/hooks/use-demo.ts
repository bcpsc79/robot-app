import { useEffect, useState, type Dispatch } from "react"

import type { Action } from "@/state"

const say = (from: "user" | "assistant", text: string): Action => ({ type: "caption", from, text })
const mode = (state: "asleep" | "waking" | "listening" | "thinking" | "speaking",
              tool: string | null = null): Action => ({ type: "state", state, tool })

// Keys 1 to 9 and 0 show each screen with made up words, without the robot
export const scenes: Action[][] = [
  [{ type: "disconnected" }],
  [{ type: "clear" }, mode("asleep")],
  [mode("waking")],
  [{ type: "clear" }, mode("listening")],
  [{ type: "clear" }, say("user", "What is the weather today?"), mode("thinking", "get_weather")],
  [{ type: "clear" }, say("user", "What is the weather today?"),
   say("assistant", "It is 22 degrees in Bogura with a clear sky. You will not need an umbrella."),
   mode("speaking")],
  [{ type: "clear" }, say("user", "আজ আবহাওয়া কেমন?"),
   say("assistant", "আজ বগুড়ায় ২২ ডিগ্রি, আকাশ পরিষ্কার। ছাতা লাগবে না।"), mode("speaking")],
  [mode("thinking", "remember_person")],
  [{ type: "offline" }, mode("asleep")],
  [{ type: "tool_result", tool: "remember_person", result: "Remembered Rima" }, mode("listening")],
]

/** Returns true in demo mode, after wiring the number keys to the scenes. */
export function useDemo(demo: boolean, dispatch: Dispatch<Action>) {
  const [scene, setScene] = useState(1)

  useEffect(() => {
    if (!demo) return
    const onKey = ({ key }: KeyboardEvent) => {
      const index = key === "0" ? 9 : Number(key) - 1
      if (scenes[index]) setScene(index)
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [demo])

  useEffect(() => {
    if (demo) scenes[scene].forEach(dispatch)
  }, [demo, scene, dispatch])
}
