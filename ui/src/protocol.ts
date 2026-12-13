// The messages from agent/screen.py. Sound arrives as binary instead.
export type RobotMode = "connecting" | "asleep" | "waking" | "listening" | "thinking" | "speaking"
export type Speaker = "user" | "assistant"

export type Message =
  | { type: "config"; camera: string; sleepCamera: "always" | "face" }
  | { type: "state"; state: RobotMode; tool: string | null; person?: string }
  | { type: "caption"; from: Speaker; text: string }
  | { type: "tool_result"; tool: string; result: string; person?: string }
  | { type: "turn_end" }
  | { type: "clear" }
  | { type: "offline" }
  | { type: "disconnected" }
