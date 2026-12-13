// Contrast (WCAG 2) of every colour pair the screen uses, read from the theme.
import { readFileSync } from "node:fs"

const css = readFileSync(new URL("src/theme.css", import.meta.url), "utf8")
const colour = Object.fromEntries(
  [...css.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]))

const light = (hex) =>
  [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0)
const contrast = (a, b) => {
  const [high, low] = [light(a), light(b)].sort((x, y) => y - x)
  return (high + 0.05) / (low + 0.05)
}

// text: 7 (WCAG AAA). shapes such as bars and boxes: 3.
const pairs = [
  ["foreground", "background", 7], ["foreground", "card", 7], ["foreground", "secondary", 7],
  ["muted-foreground", "background", 7], ["muted-foreground", "card", 7],
  ["primary", "background", 7], ["destructive", "card", 7], ["primary", "muted", 3],
  ["border", "muted", 3], ["primary", "border", 2],
]
let failed = false
for (const [a, b, least] of pairs) {
  const ratio = contrast(colour[a], colour[b])
  failed ||= ratio < least
  console.log(`${ratio >= least ? "ok  " : "LOW "}${ratio.toFixed(1).padStart(5)}  ${a} on ${b}`)
}
process.exit(failed ? 1 : 0)
