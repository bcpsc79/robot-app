// The window around the screen app. Ctrl+Q closes it, F11 toggles fullscreen.
// In production, closing it stops the robot (deploy/supervise.py).
const { app, BrowserWindow, powerSaveBlocker, session } = require("electron")
const fs = require("node:fs")
const path = require("node:path")

// Shown until the page is drawn; taken from the theme so there is one source
const theme = fs.readFileSync(path.join(__dirname, "..", "src", "theme.css"), "utf8")
const background = theme.match(/--background:\s*(#[0-9a-f]{6})/i)[1]

const kiosk = process.env.SCREEN_KIOSK
  ? process.env.SCREEN_KIOSK === "1"
  : process.platform === "linux"
const demo = process.argv.includes("--demo")

// The bars are drawn from sound that nobody clicked to start
app.commandLine.appendSwitch("autoplay-policy", "no-user-gesture-required")
app.commandLine.appendSwitch("ozone-platform-hint", "auto")
if (!app.requestSingleInstanceLock()) app.exit(0)

app.whenReady().then(() => {
  session.defaultSession.setSpellCheckerEnabled(false)
  powerSaveBlocker.start("prevent-display-sleep")
  const window = new BrowserWindow({
    width: 800,
    height: 480,
    useContentSize: true,
    kiosk,
    frame: !kiosk,
    autoHideMenuBar: true,
    backgroundColor: background,
    // spellcheck would download a dictionary from Google
    webPreferences: { sandbox: true, contextIsolation: true, spellcheck: false },
  })
  window.removeMenu()
  window.webContents.on("before-input-event", (event, input) => {
    if (input.type !== "keyDown") return
    if (input.control && input.key.toLowerCase() === "q") app.quit()
    if (input.key === "F11") window.setKiosk(!window.isKiosk())
  })
  window.webContents.on("will-navigate", (event) => event.preventDefault())
  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }))
  window.webContents.on("render-process-gone", () => window.reload())
  window.loadFile(path.join(__dirname, "..", "dist", "index.html"), {
    query: {
      port: process.env.SCREEN_PORT || "8765",
      ...(demo && { demo: "1" }),
      ...(kiosk && { kiosk: "1" }),
    },
  })
})

app.on("window-all-closed", () => app.quit())
