// Which moving picture goes with what. Files and their sources: assets/animations.
import idle from "@/assets/animations/idle.json"
import news from "@/assets/animations/news.gif" // a picture file, not Lottie
import offline from "@/assets/animations/offline.json"
import saved from "@/assets/animations/saved.json"
import search from "@/assets/animations/search.json"
import starting from "@/assets/animations/starting.json"
import thinking from "@/assets/animations/thinking.json"
import waking from "@/assets/animations/waking.json"
import weather from "@/assets/animations/weather.json"

export const animations = { idle, news, offline, saved, search, starting, thinking, waking, weather }
export type AnimationName = keyof typeof animations

const byTool: Record<string, AnimationName> = {
  get_weather: "weather",
  get_news: "news",
  web_search: "search",
  school_search: "search",
}

export const animationFor = (tool: string | null) => (tool && byTool[tool]) || "thinking"
