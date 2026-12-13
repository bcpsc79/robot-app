import { fileURLToPath, URL } from "node:url"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url))

export default defineConfig({
  base: "./", // loaded from a file, not a web server
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      // The ElevenLabs components are copied unchanged, so their own imports work
      "@/registry/elevenlabs-ui/ui": at("./src/components/ui"),
      "@": at("./src"),
    },
  },
})
