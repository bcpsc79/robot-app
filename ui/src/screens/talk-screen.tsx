import { animationFor } from "@/animations"
import { useEffect, useState } from "react"
import { useStickToBottomContext } from "use-stick-to-bottom"

import { BarVisualizer, type AgentState } from "@/components/ui/bar-visualizer"
import { Conversation, ConversationContent } from "@/components/ui/conversation"
import { Message, MessageContent } from "@/components/ui/message"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import { config } from "@/config"
import { cn } from "@/lib/utils"
import { Animation } from "@/screens/animation"
import { CameraView } from "@/screens/camera-view"
import type { Caption } from "@/state"

/** True while `on`, and for `ms` after. */
function useLinger(on: boolean, ms: number) {
  const [lingering, setLingering] = useState(on)
  useEffect(() => {
    if (on) return setLingering(true)
    const timer = window.setTimeout(() => setLingering(false), ms)
    return () => window.clearTimeout(timer)
  }, [on, ms])
  return on || lingering
}

/** Keeps the newest words in view. The list alone stops following when old
 *  messages are trimmed off its top, which looks to it like scrolling up. */
function FollowLatest({ captions, state }: { captions: Caption[]; state: AgentState }) {
  const { scrollToBottom } = useStickToBottomContext()
  useEffect(() => {
    void scrollToBottom({ animation: "instant", ignoreEscapes: true })
    // state too: the box shrinks when a picture appears under it
  }, [captions, state, scrollToBottom])
  return null
}

export function TalkScreen({ captions, state, tool, status, stream, demo, camera }: {
  camera: string
  captions: Caption[]
  tool: string | null
  state: AgentState
  status: string
  stream: MediaStream | null
  demo: boolean
}) {
  // Show what the robot is looking at, so people know when a picture is taken
  const looking = useLinger(tool === "see", config.lookLingerMs) && camera !== ""
  const picture = looking || state === "thinking"
  return (
    <main className="flex h-full flex-col gap-2 p-3">
      <Conversation className={cn("min-h-0", picture && "h-1/4 flex-none")}>
        <ConversationContent className="p-0">
          {captions.map((caption) => (
            <Message key={caption.id} from={caption.from} className="py-1">
              <MessageContent
                variant="flat"
                className={cn("leading-snug",
                  caption.from === "user" ? "text-lg" : "text-2xl")}
              >
                {caption.text}
              </MessageContent>
            </Message>
          ))}
        </ConversationContent>
        <FollowLatest captions={captions} state={state} />
      </Conversation>
      {looking ? (
        <CameraView camera={camera} faces={[]} className="min-h-0 flex-1" />
      ) : (
        state === "thinking" && <Animation name={animationFor(tool)} className="min-h-0 flex-1" />
      )}
      <footer className="flex shrink-0 flex-col items-center gap-1">
        {state === "thinking" ? (
          <ShimmeringText text={status} className="text-xl" startOnView={false} />
        ) : (
          <p className="text-muted-foreground text-xl">{status}</p>
        )}
        <BarVisualizer
          state={state}
          barCount={config.barCount}
          mediaStream={demo ? undefined : stream}
          demo={demo}
          centerAlign
          className={picture ? "h-14" : captions.length ? "h-28" : "h-60"}
        />
      </footer>
    </main>
  )
}
