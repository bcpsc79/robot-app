import { Card, CardContent } from "@/components/ui/card"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import type { Box } from "@/hooks/use-faces"
import { Animation } from "@/screens/animation"
import { CameraView } from "@/screens/camera-view"
import { strings } from "@/strings"

export function SleepScreen({ camera, faces, showCamera, onWake }: {
  camera: string
  faces: Box[]
  showCamera: boolean
  onWake: () => void
}) {
  return (
    <main className="flex h-full flex-col gap-3 p-3" onPointerDown={onWake}>
      {showCamera && camera ? (
        <CameraView camera={camera} faces={faces} className="min-h-0 flex-1" />
      ) : (
        <Animation name="idle" className="min-h-0 flex-1" />
      )}
      <Card className="shrink-0 py-3">
        <CardContent className="flex flex-col items-center gap-1 px-3">
          <ShimmeringText text={strings.wakeWord} className="text-4xl font-semibold"
                          startOnView={false} duration={3} />
          <p className="text-muted-foreground text-lg">{strings.tapToWake}</p>
        </CardContent>
      </Card>
    </main>
  )
}
