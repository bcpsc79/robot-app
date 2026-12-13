import { StrictMode } from "react"
import { createRoot } from "react-dom/client"

import { App } from "@/app"
import "@/theme.css"

const query = new URLSearchParams(location.search)
if (query.has("kiosk")) document.documentElement.dataset.kiosk = ""

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App port={query.get("port") ?? "8765"} demo={query.has("demo")} />
  </StrictMode>
)
