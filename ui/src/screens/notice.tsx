import { motion } from "motion/react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Card, CardContent } from "@/components/ui/card"
import type { Notice } from "@/state"
import { Animation } from "@/screens/animation"

/** News worth stopping for: a picture when there is one, else a strip on top. */
export function NoticeView({ notice }: { notice: Notice }) {
  if (notice.big) {
    return (
      <div className="bg-background fixed inset-0 p-3">
        <Card className="h-full justify-center py-3">
          <CardContent className="flex flex-col items-center gap-4 text-center">
            <p className="text-muted-foreground text-2xl">{notice.title}</p>
            <p className="text-6xl leading-tight font-semibold break-words">{notice.text}</p>
          </CardContent>
        </Card>
      </div>
    )
  }
  if (!notice.animation) {
    return (
      <Alert variant={notice.failed ? "destructive" : "default"}
             className="fixed inset-x-3 top-3 w-auto">
        <AlertTitle className="text-xl">{notice.title}</AlertTitle>
        <AlertDescription className="text-lg">{notice.text}</AlertDescription>
      </Alert>
    )
  }
  return (
    <motion.div
      key={notice.id}
      className="bg-background fixed inset-0 p-3"
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
    >
      <Card className="h-full justify-center py-3">
        <CardContent className="flex flex-col items-center gap-2 text-center">
          <div className="flex items-center justify-center gap-4">
            {notice.photo && (
              <img
                src={notice.photo}
                alt=""
                className="size-48 -scale-x-100 rounded-lg object-cover"
                onError={(event) => event.currentTarget.remove()}
              />
            )}
            <Animation name={notice.animation} loop={notice.animation !== "saved"} className="size-40" />
          </div>
          <p className="text-3xl font-semibold">{notice.text}</p>
          {notice.failed && <p className="text-destructive text-xl">{notice.title}</p>}
        </CardContent>
      </Card>
    </motion.div>
  )
}
