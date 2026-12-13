import type { AnimationName } from "@/animations"
import { BarVisualizer, type AgentState } from "@/components/ui/bar-visualizer"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import { config } from "@/config"
import { Animation } from "@/screens/animation"

/** A picture, one line of text and the visualizer, for starting and waking. */
export function StatusScreen({ text, state, animation }: {
  text: string
  state: AgentState
  animation: AnimationName
}) {
  return (
    <main className="flex h-full flex-col items-center justify-center gap-3 p-3">
      <Animation name={animation} className="min-h-0 w-full flex-1" />
      <ShimmeringText text={text} className="text-4xl font-semibold" startOnView={false} />
      <BarVisualizer state={state} barCount={config.barCount} centerAlign
                     className="h-20 shrink-0" />
    </main>
  )
}
