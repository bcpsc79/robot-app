import { motion } from "motion/react"

import { config } from "@/config"
import { useDemo } from "@/hooks/use-demo"
import { useLinger } from "@/hooks/use-linger"
import { useFaces } from "@/hooks/use-faces"
import { useRobot } from "@/hooks/use-robot"
import { NoticeView } from "@/screens/notice"
import { RememberScreen } from "@/screens/remember-screen"
import { SleepScreen } from "@/screens/sleep-screen"
import { StatusScreen } from "@/screens/status-screen"
import { TalkScreen } from "@/screens/talk-screen"
import { strings, toolLabels } from "@/strings"

export function App({ port, demo }: { port: string; demo: boolean }) {
  const { state, dispatch, stream, wake } = useRobot(port, demo)
  useDemo(demo, dispatch)
  const { mode, tool, camera, notice } = state
  const remembering = tool === "remember_person" || state.problem !== ""
  const seen = useFaces(mode === "asleep" || remembering ? camera : "")

  // a face lost for a frame or two must not switch the picture off and on
  const someone = useLinger(seen.faces.length > 0, config.cameraLingerMs)
  const screen = mode === "asleep" || mode === "connecting" || mode === "waking"
    ? mode : remembering ? "remember" : "talk"

  return (
    <>
      <motion.div key={screen} className="h-full" initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }} transition={{ duration: 0.25 }}>
      {mode === "connecting" ? (
        <StatusScreen text={strings.starting} state="connecting" animation="starting" />
      ) : mode === "waking" ? (
        <StatusScreen text={strings.waking} state="initializing" animation="waking" />
      ) : mode === "asleep" ? (
        <SleepScreen
          camera={camera}
          faces={seen.faces}
          showCamera={state.sleepCamera === "always" || someone}
          onWake={wake}
        />
      ) : remembering ? (
        <RememberScreen camera={camera} seen={seen} problem={state.problem} />
      ) : (
        <TalkScreen
          captions={state.captions}
          state={mode}
          tool={tool}
          status={(tool && toolLabels[tool]) || strings[mode]}
          stream={stream}
          demo={demo}
          camera={camera}
        />
      )}
      </motion.div>
      {notice && <NoticeView notice={notice} />}
    </>
  )
}
