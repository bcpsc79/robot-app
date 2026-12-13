import type { AnimationName } from "@/animations"
import { config } from "@/config"
import type { Message, RobotMode, Speaker } from "@/protocol"
import { faceTools, strings } from "@/strings"

export interface Caption {
  id: number
  from: Speaker
  text: string
  done: boolean
}

export interface Notice {
  id: number
  title: string
  text: string
  failed: boolean
  animation?: AnimationName
  photo?: string
  lasts?: number
  big?: boolean // a card of its own, without a picture
}

export interface RobotState {
  mode: RobotMode
  tool: string | null
  person: string
  problem: string // why a face was not saved; the camera stays up meanwhile
  captions: Caption[]
  notice: Notice | null
  camera: string
  sleepCamera: "always" | "face"
}

export const initialState: RobotState = {
  mode: "connecting",
  tool: null,
  person: "",
  problem: "",
  captions: [],
  notice: null,
  camera: "",
  sleepCamera: "always",
}

let nextId = 0

// Models like dashes and dots between words; the screen shows commas
const clean = (text: string) => text.replace(/\s*[–—·•]\s*/g, ", ")

function caption(captions: Caption[], from: Speaker, text: string): Caption[] {
  const last = captions.at(-1)
  if (last && last.from === from && !last.done) {
    return [...captions.slice(0, -1), { ...last, text: clean(last.text + text) }]
  }
  const added = { id: ++nextId, from, text: clean(text).trimStart(), done: false }
  return [...captions, added].slice(-config.messagesKept)
}

export type Action = Message | { type: "notice_done" } | { type: "problem_done" }

export function reduce(state: RobotState, message: Action): RobotState {
  switch (message.type) {
    case "config":
      return { ...state, camera: message.camera, sleepCamera: message.sleepCamera }
    case "state":
      return {
        ...state,
        mode: message.state,
        tool: message.tool,
        person: message.person ?? "",
        // capturing has its own screen; the name card has done its work
        notice: message.tool === "remember_person" ? null : state.notice,
        problem: message.tool === "remember_person" ? "" : state.problem,
      }
    case "caption":
      return { ...state, captions: caption(state.captions, message.from, message.text) }
    case "turn_end":
      return { ...state, captions: state.captions.map((c) => ({ ...c, done: true })) }
    case "clear":
      return { ...state, captions: [], notice: null, problem: "" }
    case "offline":
      return {
        ...state,
        notice: { id: ++nextId, title: strings.offlineTitle, text: strings.offline,
                  failed: true, animation: "offline" },
      }
    case "tool_result": {
      if (message.tool === "show_name" && message.person) {
        const card = { id: ++nextId, title: strings.checkName, text: message.person,
                       failed: false, lasts: config.nameCardMs }
        return { ...state, notice: { ...card, big: true } }
      }
      if (!faceTools.includes(message.tool)) return state
      const failed = message.result.startsWith("Failed:")
      const text = message.result.replace(/^Failed:\s*/, "")
      // they need the camera to put it right, such as by coming closer
      if (failed && message.tool === "remember_person") return { ...state, problem: text }
      const animation = failed || message.tool === "forget_person" ? undefined : "saved"
      const id = ++nextId
      const photo = message.tool === "remember_person" && animation && state.camera ? `${state.camera}/shot/0?n=${id}` : undefined
      return { ...state, notice: { id, title: strings.faceTitle, text, failed, animation, photo } }
    }
    case "problem_done":
      return { ...state, problem: "" }
    case "notice_done":
      return { ...state, notice: null }
    case "disconnected":
      // said again at every retry: no change, so nothing is redrawn
      if (state.mode === "connecting") return state
      return { ...initialState, camera: state.camera, sleepCamera: state.sleepCamera }
  }
}
