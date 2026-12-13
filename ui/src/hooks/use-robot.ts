import { useCallback, useEffect, useReducer, useRef } from "react"

import { config } from "@/config"
import { useAudioStream } from "@/hooks/use-audio-stream"
import type { Message } from "@/protocol"
import { initialState, reduce } from "@/state"

/** The robot's state, kept up to date from the agent. Reconnects by itself. */
export function useRobot(port: string, demo: boolean) {
  const [state, dispatch] = useReducer(reduce, initialState)
  const { stream, push } = useAudioStream()
  const socket = useRef<WebSocket>(null)

  useEffect(() => {
    if (demo) return
    let closed = false
    let retry: number
    let lost: number | undefined // set while a break is being waited out
    const connect = () => {
      const ws = new WebSocket(`ws://127.0.0.1:${port}`)
      ws.binaryType = "arraybuffer"
      ws.onopen = () => {
        window.clearTimeout(lost)
        lost = undefined
      }
      ws.onmessage = ({ data }) => {
        if (typeof data === "string") dispatch(JSON.parse(data) as Message)
        else push(data)
      }
      ws.onclose = () => {
        if (closed) return
        lost ??= window.setTimeout(() => dispatch({ type: "disconnected" }), config.disconnectGraceMs)
        retry = window.setTimeout(connect, config.reconnectMs)
      }
      socket.current = ws
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(retry)
      window.clearTimeout(lost)
      socket.current?.close()
    }
  }, [port, demo, push])

  useEffect(() => {
    if (!state.notice) return
    const timer = window.setTimeout(() => dispatch({ type: "notice_done" }), state.notice.lasts ?? config.noticeMs)
    return () => window.clearTimeout(timer)
  }, [state.notice?.id])

  useEffect(() => {
    if (!state.problem) return
    const timer = window.setTimeout(() => dispatch({ type: "problem_done" }), config.cameraProblemMs)
    return () => window.clearTimeout(timer)
  }, [state.problem])

  const wake = useCallback(() => {
    if (socket.current?.readyState === WebSocket.OPEN) {
      socket.current.send(JSON.stringify({ action: "wake" }))
    }
  }, [])

  return { state, dispatch, stream, wake }
}
