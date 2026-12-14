#include <WiFi.h>
#include <WebServer.h>
#include <esp_task_wdt.h>
#include "virtual_joystick.h"

// WiFi credentials
const char* ssid = "ESP32_Robot";
const char* password = "12345678";

WebServer server(80);

// Motor pins
#define R_RPWM 19
#define R_LPWM 21
#define L_RPWM 22
#define L_LPWM 23

// ================= TUNING =================
// PWM values are 0-255. Tune with the wheels off the ground first.
const float NORMAL_FWD_MAX = 100;
const float NORMAL_REV_MAX = 70;
const float DANGER_FWD_MAX = 200;
const float DANGER_REV_MAX = 130;

// Ramp times in ms: from zero to the forward max, and from the forward max to zero
const float NORMAL_ACCEL_MS = 1500;
const float NORMAL_DECEL_MS = 500;
const float DANGER_ACCEL_MS = 1200;
const float DANGER_DECEL_MS = 500;

const unsigned long LOOP_MS = 20;              // Motor control runs at 50 Hz
const unsigned long WEB_TIMEOUT_MS = 500;      // Page sends every 100 ms, gives up a request after 250 ms
const unsigned long SERIAL_TIMEOUT_MS = 1000;  // One serial "move" lasts this long
const unsigned long LOST_LINK_MS = 2000;       // Silence this long = disarm
const unsigned long REVERSE_PAUSE_MS = 200;    // Pause at zero before changing direction
const unsigned long DANGER_IDLE_MS = 30000;    // Unused danger mode switches itself off
const unsigned long IDLE_DISARM_MS = 60000;    // Armed but not moved this long = disarm
// Serial is driven by the AI, so it gets tighter limits than a person. Enforced here, not on the Pi.
const int SERIAL_MAX_SPEED = 57;
const int SERIAL_MAX_STEER = 57;
const unsigned long SERIAL_MAX_RUN_MS = 3000;   // Longest unbroken movement
const unsigned long SERIAL_REST_MS = 1000;      // Stillness needed before the run time resets
const unsigned long HUMAN_HOLD_MS = 10000;      // Serial cannot arm this long after a person steps in
const int DEADZONE = 10;                       // Joystick percent treated as zero
const int WEB_MAX_SPEED = 57;                  // Web page speed limit, percent. Also set in PAGE

const bool INVERT_STEERING = false;  // Set true if the robot turns the wrong way

// ================= SHARED STATE =================
// Written by web/serial handlers, read by the motor task. Always use the lock.
portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;

bool armed = false;
bool estopLatched = false;
bool dangerMode = false;
bool needNeutral = true;  // Stick must be at zero before the robot may move
int cmdSpeed = 0;         // -100..100
int cmdSteer = 0;         // -100..100
unsigned long lastCmdAt = 0;
unsigned long lastMoveAt = 0;
unsigned long cmdTimeout = WEB_TIMEOUT_MS;
uint32_t sessionId = 0;
uint32_t lastSeq = 0;
bool webEstop = false;      // Set by a person: serial cannot reset it
bool humanStepped = false;
unsigned long humanAt = 0;
unsigned long serialRunAt = 0;    // Start of the current serial movement
unsigned long serialMovedAt = 0;

// Current wheel output, -255..255. Index 0 = left, 1 = right. Motor task only.
float actual[2] = {0, 0};
int lastDir[2] = {0, 0};
unsigned long zeroSince[2] = {0, 0};

// ================= STATE CHANGES (call with lock held) =================
void disarmLocked() {
  armed = false;
  dangerMode = false;
  needNeutral = true;
  cmdSpeed = 0;
  cmdSteer = 0;
}

void estopLocked() {
  estopLatched = true;
  disarmLocked();
}

void armLocked(unsigned long timeout) {
  disarmLocked();
  armed = true;
  cmdTimeout = timeout;
  lastCmdAt = millis();
  lastMoveAt = lastCmdAt;
}

// A person on the web page stopped or took over the robot
void humanLocked() {
  humanStepped = true;
  humanAt = millis();
}

void webEstopLocked() {
  webEstop = true;
  humanLocked();
  estopLocked();
}

void webDisarmLocked() {
  if (armed && sessionId == 0) humanLocked();
  disarmLocked();
}

void webResetLocked() {
  estopLatched = false;
  webEstop = false;
}

bool serialMayArm() {
  if (estopLatched || (armed && sessionId != 0)) return false;
  return !humanStepped || millis() - humanAt >= HUMAN_HOLD_MS;
}

void commandLocked(int speed, int steer) {
  cmdSpeed = constrain(speed, -100, 100);
  cmdSteer = constrain(steer, -100, 100);
  lastCmdAt = millis();
  if (abs(cmdSpeed) <= DEADZONE) {
    needNeutral = false;
  } else {
    lastMoveAt = lastCmdAt;
  }
}

void serialMoveLocked(int speed, int steer) {
  speed = constrain(speed, -SERIAL_MAX_SPEED, SERIAL_MAX_SPEED);
  steer = constrain(steer, -SERIAL_MAX_STEER, SERIAL_MAX_STEER);
  if (abs(speed) > DEADZONE) {
    unsigned long now = millis();
    if (now - serialMovedAt >= SERIAL_REST_MS) serialRunAt = now;
    if (now - serialRunAt >= SERIAL_MAX_RUN_MS) {
      disarmLocked();
      return;
    }
    serialMovedAt = now;
  }
  commandLocked(speed, steer);
}

const char* stateText() {
  if (estopLatched) return "estop";
  if (!armed) return "disarmed";
  return dangerMode ? "danger" : "armed";
}

// ================= MOTOR CONTROL =================
// Deadzone, then a gentle curve so small stick movements give fine control
float shapeInput(int percent) {
  int mag = abs(percent);
  if (mag <= DEADZONE) return 0;
  float x = (mag - DEADZONE) / float(100 - DEADZONE);
  float y = x * (0.4 + 0.6 * x);
  return percent > 0 ? y : -y;
}

float approach(float value, float target, float step) {
  if (value < target) return min(value + step, target);
  return max(value - step, target);
}

void rampWheel(int i, float target, float accelStep, float decelStep, unsigned long now) {
  int targetDir = (target > 0) - (target < 0);
  int actualDir = (actual[i] > 0) - (actual[i] < 0);

  // Direction change: slow to zero first
  if (actualDir != 0 && targetDir != actualDir) {
    float stopAt = (targetDir == -actualDir) ? 0 : target;
    actual[i] = approach(actual[i], stopAt, decelStep);
    if (actual[i] == 0) {
      lastDir[i] = actualDir;
      zeroSince[i] = now;
    }
    return;
  }

  // Then wait before driving the other way
  if (actualDir == 0 && targetDir != 0 && targetDir == -lastDir[i] &&
      now - zeroSince[i] < REVERSE_PAUSE_MS) {
    return;
  }

  bool speedingUp = fabs(target) > fabs(actual[i]);
  actual[i] = approach(actual[i], target, speedingUp ? accelStep : decelStep);
  if (actual[i] == 0 && actualDir != 0) {
    lastDir[i] = actualDir;
    zeroSince[i] = now;
  }
}

// Flip the two pins of a wheel here if that wheel spins the wrong way
void writeWheel(int forwardPin, int reversePin, float value) {
  int pwm = constrain((int)fabs(value), 0, 255);
  if (value >= 0) {
    analogWrite(reversePin, 0);
    analogWrite(forwardPin, pwm);
  } else {
    analogWrite(forwardPin, 0);
    analogWrite(reversePin, pwm);
  }
}

void writeMotors() {
  writeWheel(L_RPWM, L_LPWM, actual[0]);
  writeWheel(R_LPWM, R_RPWM, actual[1]);  // Right motor is mounted mirrored
}

void updateMotors() {
  portENTER_CRITICAL(&lock);
  unsigned long now = millis();
  unsigned long silent = now - lastCmdAt;

  if (armed && (silent > LOST_LINK_MS || now - lastMoveAt > IDLE_DISARM_MS)) {
    disarmLocked();
  } else if (armed && silent > cmdTimeout) {
    cmdSpeed = 0;
    cmdSteer = 0;
    needNeutral = true;
  }
  if (armed && sessionId == 0) {
    if (abs(cmdSpeed) > DEADZONE) {
      if (now - serialRunAt >= SERIAL_MAX_RUN_MS) disarmLocked();
      else serialMovedAt = now;
    }
  }
  if (dangerMode && now - lastMoveAt > DANGER_IDLE_MS) dangerMode = false;

  bool cut = estopLatched;
  bool off = !armed;
  bool danger = dangerMode;
  int speed = (armed && !needNeutral) ? cmdSpeed : 0;
  int steer = cmdSteer;
  portEXIT_CRITICAL(&lock);

  if (cut) {  // E-stop skips the ramp
    actual[0] = actual[1] = 0;
    writeMotors();
    return;
  }

  float fwdMax = danger ? DANGER_FWD_MAX : NORMAL_FWD_MAX;
  float revMax = danger ? DANGER_REV_MAX : NORMAL_REV_MAX;
  float accelStep = fwdMax * LOOP_MS / (danger ? DANGER_ACCEL_MS : NORMAL_ACCEL_MS);
  float decelStep = fwdMax * LOOP_MS / (danger ? DANGER_DECEL_MS : NORMAL_DECEL_MS);
  // Disarmed (also lost link) brakes at the fastest rate, even from danger speed
  if (off) decelStep = DANGER_FWD_MAX * LOOP_MS / DANGER_DECEL_MS;

  float throttle = shapeInput(speed);
  throttle *= throttle >= 0 ? fwdMax : revMax;
  float turn = shapeInput(steer);
  if (INVERT_STEERING) turn = -turn;

  // Turning slows the inside wheel: right turn slows the right wheel
  float left = throttle * (turn < 0 ? 1 + turn : 1);
  float right = throttle * (turn > 0 ? 1 - turn : 1);

  rampWheel(0, left, accelStep, decelStep, now);
  rampWheel(1, right, accelStep, decelStep, now);
  writeMotors();
}

// Separate task, so a slow web request cannot stall the watchdog
void motorTask(void*) {
  esp_task_wdt_add(nullptr);  // A stuck motor task reboots the board, which stops the motors
  TickType_t wake = xTaskGetTickCount();
  for (;;) {
    esp_task_wdt_reset();
    updateMotors();
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(LOOP_MS));
  }
}

// ================= WEB PAGE =================
const char PAGE[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>Robot Drive</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;}
body{background:#0f1216;color:#e8eaed;font-family:system-ui,Arial,sans-serif;padding:12px;max-width:560px;margin:auto;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;overscroll-behavior:none;touch-action:none;}
body.danger{background:#3a0d0d;}
header{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;font-size:14px;}
#link{display:flex;align-items:center;gap:6px;color:#9aa0a6;}
#dot{width:10px;height:10px;border-radius:50%;background:#e5484d;}
#dot.ok{background:#30a46c;}
#dot.slow{background:#f5a623;}
button{font:600 15px system-ui,Arial,sans-serif;color:#e8eaed;background:#2d333b;border:0;border-radius:12px;padding:14px;touch-action:none;}
button:disabled{opacity:.35;}
.row{display:flex;gap:8px;margin-bottom:8px;}
.row button{flex:1;}
#estop{width:100%;background:#e5484d;color:#fff;font-size:22px;padding:20px;margin-bottom:8px;}
#arm{background:#1f7a4d;}
#dangerBtn{width:100%;background:#4a3310;}
.sticks>div{text-align:center;background:#ffe8cc;color:#1b1b1b;border-radius:10px;padding:14px 4px;}
virtual-joystick{--radius:65px;margin:auto;}
/* The component demo's "Custom Transition" style */
.bounce::part(joystick),
.bounce::part(joystick):before,
.bounce::part(joystick):after{border-radius:14px;}
.bounce::part(joystick):after{transition-timing-function:cubic-bezier(.17,.67,.52,1.48);}
.bounce::part(active):after{transition-timing-function:ease;}
.sticks b{display:block;font-size:26px;margin-top:8px;}
.sticks span{font-size:13px;}
body:not(.live) .sticks{opacity:.35;}
footer{color:#9aa0a6;font-size:12px;text-align:center;margin-top:12px;}
#state{display:flex;width:max-content;max-width:65%;align-items:center;gap:7px;font-size:13px;font-weight:600;padding:5px 12px;border-radius:999px;border:1px solid #3b424c;color:#c9ced6;cursor:default;}
#state:before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor;}
#state.armed{color:#4ade80;border-color:#1f7a4d;}
#state.danger{color:#fbbf24;border-color:#b45309;}
#state.busy,#state.serial{color:#93c5fd;border-color:#2b4a8b;}
#state.estop,#state.offline{color:#fca5a5;border-color:#991b1b;}
#panel{display:flex;flex-direction:column;}
.sticks{display:contents;}
main{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
#panel{grid-column:1/3;}
.sticks>div{margin-top:8px;}
#rotate{display:none;}
@media (max-height:460px){footer{display:none;}}
@media (orientation:landscape){
body{max-width:900px;}
main{grid-template-columns:170px minmax(0,1fr) 170px;align-items:stretch;}
#panel{grid-column:2;grid-row:1;}
.sticks>div{grid-row:1;margin:0;display:flex;flex-direction:column;justify-content:center;}
#left{grid-column:1;}
#right{grid-column:3;}
}
@media (orientation:portrait) and (pointer:coarse){
.sticks>div,.row,#dangerBtn,footer{display:none;}
#rotate{display:block;text-align:center;padding:60px 20px;font-size:18px;}
}
</style>
</head>
<body>
<header><strong>Robot Drive</strong><div id="state">Connecting</div><div id="link"><div id="dot"></div><span id="ping">connecting</span></div></header>
<div id="rotate">Turn your phone sideways to drive</div>
<main>
<div id="panel">
<button id="estop">Emergency stop</button>
<div class="row">
<button id="arm">Arm</button>
<button id="disarm">Disarm</button>
<button id="reset">Reset e-stop</button>
</div>
<button id="dangerBtn">Hold 2s: danger mode</button>
</div>
<div class="sticks">
<div id="left"><virtual-joystick id="drive" data-lock="x" data-shape="box" class="bounce"></virtual-joystick><b id="sp">0</b><span>speed %</span></div>
<div id="right"><virtual-joystick id="turn" data-lock="y" data-shape="box" class="bounce"></virtual-joystick><b id="st">0</b><span>steer %</span></div>
</div>
</main>
<footer>Keyboard: W S or up/down drive, A D or left/right steer, Space emergency stop, Esc disarm</footer>

<script src="/virtual-joystick.js"></script>
<script>
const $=id=>document.getElementById(id);
const MAX_SPEED=57;      // must match WEB_MAX_SPEED
const STALE_MS=500;      // must match WEB_TIMEOUT_MS
const KEY_START=15;      // speed at first key press, just above the board's deadzone
const KEY_RAMP_MS=2000;  // holding the key this long reaches MAX_SPEED
const stick={speed:0,steer:0};
const keys=new Set();
const pointers=new Set();
let sid=0,seq=0,busy=false,state='offline',lastOk=0,keyDir=0,keySince=0;

function values(){
  const k=(a,b)=>keys.has(a)||keys.has(b)?1:0;
  const dir=k('KeyW','ArrowUp')-k('KeyS','ArrowDown');
  if(dir!==keyDir){keyDir=dir;keySince=performance.now();}  // a new direction starts slow again
  if(!keys.size) return stick;  // held keys win over the sticks
  const held=(performance.now()-keySince)/KEY_RAMP_MS;
  return {speed:dir*Math.round(Math.min(MAX_SPEED,KEY_START+(MAX_SPEED-KEY_START)*held)),
          steer:(k('KeyD','ArrowRight')-k('KeyA','ArrowLeft'))*100};
}
function draw(){
  const v=values();
  $('sp').textContent=v.speed;
  $('st').textContent=v.steer;
}

function bind(id,name,axis,scale){
  const el=$(id);
  const read=()=>{
    const d=el.dataset,f=Math.min(1,Number(d.force)||0),r=Number(d.radian)||0;
    stick[name]=Math.round(f*(axis==='x'?Math.cos(r):Math.sin(r))*scale)||0;
    draw();
  };
  ['joystickdown','joystickmove','joystickup'].forEach(n=>el.addEventListener(n,read));
}
bind('drive','speed','y',MAX_SPEED);
bind('turn','steer','x',100);

// The component only lets go on pointerup, so send one for every lost pointer
function release(id){
  pointers.delete(id);
  document.dispatchEvent(new PointerEvent('pointerup',{pointerId:id}));
}
document.addEventListener('pointerdown',e=>pointers.add(e.pointerId));
document.addEventListener('pointerup',e=>pointers.delete(e.pointerId));
document.addEventListener('pointercancel',e=>release(e.pointerId));
function letGo(){
  [...pointers].forEach(release);
  keys.clear();
  stick.speed=stick.steer=0;
  draw();
}

const NAMES={estop:'E-stop active',disarmed:'Disarmed',armed:'Armed',danger:'Danger mode',busy:'In use by another device',serial:'AI driving, Arm to take over',offline:'No connection'};
function show(s){
  if(s!==state&&s!=='armed'&&s!=='danger') letGo();
  state=s;
  const live=s==='armed'||s==='danger';
  $('state').textContent=NAMES[s]||s;
  $('state').className=s;
  document.body.classList.toggle('danger',s==='danger');
  document.body.classList.toggle('live',live);
  $('arm').disabled=s!=='disarmed'&&s!=='serial';
  $('reset').disabled=s!=='estop';
  $('disarm').disabled=!live;
  $('dangerBtn').disabled=!live;
  $('dangerBtn').textContent=s==='danger'?'Danger off':'Hold 2s: danger mode';
}

async function call(url,ms=250){
  const abort=new AbortController();
  const timer=setTimeout(()=>abort.abort(),ms);
  try{
    const r=await fetch(url,{signal:abort.signal,cache:'no-store'});
    return r.ok?(await r.text()):null;
  }catch(e){return null;}
  finally{clearTimeout(timer);}
}

// Heartbeat: always send, even when the values are zero. One request at a time.
setInterval(async()=>{
  // Silent too long: the board has stopped, so let go of everything here too
  if(lastOk&&performance.now()-lastOk>STALE_MS){
    lastOk=0;
    show('offline');
    $('dot').className='';
    $('ping').textContent='lost';
  }
  if(keys.size) draw();
  if(busy) return;
  busy=true;
  const v=values(),mine=sid,start=performance.now();
  const r=mine
    ? await call(`/drive?sid=${mine}&seq=${++seq}&speed=${v.speed}&steer=${v.steer}`)
    : await call('/status');
  busy=false;
  if(r===null||!NAMES[r]) return;
  lastOk=performance.now();
  const ms=Math.round(lastOk-start);
  $('dot').className=ms>150?'slow':'ok';
  $('ping').textContent=ms+' ms';
  if(mine!==sid) return;  // armed or disarmed while this was in flight
  if(r==='disarmed'||r==='estop') sid=0;
  // Without a session this page does not control the robot
  show(!sid&&(r==='armed'||r==='danger')?'busy':r);
},100);

function estop(){
  sid=0;
  letGo();
  show('estop');
  // Repeat until the board answers
  const send=async n=>{if(await call('/estop',500)===null&&n>0)send(n-1);};
  send(10);
}
async function arm(){
  letGo();
  const r=await call('/arm',1000);
  if(r==='busy') show('busy');
  else if(r&&/^\d+$/.test(r)){sid=r;seq=0;show('armed');}
}
function disarm(){sid=0;letGo();call('/disarm',1000);}

$('estop').addEventListener('pointerdown',estop);
$('arm').onclick=arm;
$('disarm').onclick=disarm;
$('reset').onclick=()=>call('/reset',1000);

// Danger mode needs a deliberate 2 second hold. Turning it off is one tap.
let hold=null;
$('dangerBtn').addEventListener('pointerdown',()=>{
  if(state==='danger'){call(`/danger?sid=${sid}&on=0`);return;}
  hold=setTimeout(()=>call(`/danger?sid=${sid}&on=1`),2000);
});
['pointerup','pointerleave','pointercancel'].forEach(n=>$('dangerBtn').addEventListener(n,()=>clearTimeout(hold)));

const DRIVE_KEYS=['KeyW','KeyA','KeyS','KeyD','ArrowUp','ArrowLeft','ArrowDown','ArrowRight'];
document.addEventListener('keydown',e=>{
  if(e.code==='Space'){e.preventDefault();estop();return;}
  if(e.code==='Escape'){disarm();return;}
  if(e.ctrlKey||e.metaKey||e.altKey||!DRIVE_KEYS.includes(e.code)) return;
  e.preventDefault();
  if(e.repeat) return;  // after a forced let go the key must be pressed again
  keys.add(e.code);
  draw();
});
document.addEventListener('keyup',e=>{
  if(e.code==='Space') e.preventDefault();  // else it clicks the focused button
  if(keys.delete(e.code)) draw();
});

// Leaving the page stops and disarms
function leave(){
  letGo();
  if(!sid) return;
  sid=0;
  fetch('/disarm',{keepalive:true});
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)leave();});
window.addEventListener('pagehide',leave);
window.addEventListener('blur',letGo);
window.addEventListener('orientationchange',letGo);
document.addEventListener('contextmenu',e=>e.preventDefault());
show('offline');
</script>
</body>
</html>
)rawliteral";

// ================= WEB HANDLERS =================
void sendState() {
  // "serial" tells the page the AI is driving and may be taken over
  server.send(200, "text/plain", armed && sessionId == 0 ? "serial" : stateText());
}

bool fromController() {
  return armed && server.hasArg("sid") &&
         strtoul(server.arg("sid").c_str(), nullptr, 10) == sessionId;
}

// One controller at a time: ARM is refused until the current one disarms or goes silent.
// E-stop and disarm are accepted from anyone.
void handleArm() {
  if (estopLatched) {
    sendState();
    return;
  }
  if (armed && sessionId != 0) {  // Another page. The AI (serial) can always be taken over
    server.send(200, "text/plain", "busy");
    return;
  }
  portENTER_CRITICAL(&lock);
  if (armed) humanLocked();
  armLocked(WEB_TIMEOUT_MS);
  sessionId = esp_random() | 1;
  lastSeq = 0;
  portEXIT_CRITICAL(&lock);
  server.send(200, "text/plain", String(sessionId));
}

void handleDrive() {
  if (fromController() && server.hasArg("seq") && server.hasArg("speed") && server.hasArg("steer")) {
    uint32_t seq = strtoul(server.arg("seq").c_str(), nullptr, 10);
    if (seq > lastSeq) {  // Ignore old or repeated messages
      int speed = constrain((int)server.arg("speed").toInt(), -WEB_MAX_SPEED, WEB_MAX_SPEED);
      int steer = server.arg("steer").toInt();
      portENTER_CRITICAL(&lock);
      lastSeq = seq;
      commandLocked(speed, steer);
      portEXIT_CRITICAL(&lock);
    }
    sendState();
    return;
  }
  server.send(200, "text/plain", estopLatched ? "estop" : "disarmed");
}

// Danger mode can only be switched on while armed, with the stick released and wheels stopped
void handleDanger() {
  if (fromController()) {
    bool on = server.arg("on") == "1";
    portENTER_CRITICAL(&lock);
    bool still = abs(cmdSpeed) <= DEADZONE && actual[0] == 0 && actual[1] == 0;
    if (!on) {
      dangerMode = false;
    } else if (still) {
      dangerMode = true;
      lastMoveAt = millis();
    }
    portEXIT_CRITICAL(&lock);
  }
  sendState();
}

// ================= SERIAL =================
void runSerialCommand(String cmd) {
  cmd.trim();
  cmd.toLowerCase();

  if (cmd == "status") {
    // Printed below
  } else if (cmd == "arm" && !estopLatched && !serialMayArm()) {
    Serial.println("busy");  // A person is in control, or just was
    return;
  } else if (cmd == "reset" && webEstop) {
    // A person pressed E-stop: only the web page can reset it
  } else if (cmd == "estop" || cmd == "stop" || cmd == "arm" || cmd == "reset") {
    portENTER_CRITICAL(&lock);
    if (cmd == "estop") estopLocked();
    else if (cmd == "stop") disarmLocked();
    else if (cmd == "reset") estopLatched = false;
    else if (!estopLatched) {
      armLocked(SERIAL_TIMEOUT_MS);
      sessionId = 0;
      needNeutral = false;
    }
    portEXIT_CRITICAL(&lock);
  } else if (cmd.startsWith("move ")) {
    int speed, steer;
    char extra;
    if (sscanf(cmd.c_str() + 5, "%d,%d%c", &speed, &steer, &extra) != 2) {
      Serial.println("Bad move");
      return;
    }
    if (!armed || sessionId != 0) {
      Serial.println(armed ? "busy" : stateText());
      return;
    }
    portENTER_CRITICAL(&lock);
    serialMoveLocked(speed, steer);
    portEXIT_CRITICAL(&lock);
  } else {
    Serial.println("Commands: arm | move <speed%,steer%> | stop | estop | reset | status");
    return;
  }
  Serial.println(stateText());
}

void checkSerial() {
  static String line;
  static bool tooLong = false;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (line.length() > 0 && !tooLong) runSerialCommand(line);
      line = "";
      tooLong = false;
    } else if (line.length() < 32) {
      line += c;
    } else {
      tooLong = true;
    }
  }
}

// ================= SETUP / LOOP =================
void setup() {
  // Motor pins low before anything else
  const int pins[] = {R_RPWM, R_LPWM, L_RPWM, L_LPWM};
  for (int pin : pins) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }

  Serial.begin(115200);
  xTaskCreatePinnedToCore(motorTask, "motors", 4096, nullptr, 3, nullptr, 1);

  if (WiFi.softAP(ssid, password)) {
    Serial.print("WiFi AP started, IP: ");
    Serial.println(WiFi.softAPIP());
  } else {
    Serial.println("WiFi AP failed, serial control only");
  }

  server.on("/", []() {
    server.sendHeader("Cache-Control", "no-store");
    server.send_P(200, "text/html", PAGE);
  });
  server.on("/virtual-joystick.js", []() {
    server.sendHeader("Cache-Control", "no-store");
    server.send_P(200, "application/javascript", VIRTUAL_JOYSTICK_JS);
  });
  server.on("/arm", handleArm);
  server.on("/drive", handleDrive);
  server.on("/danger", handleDanger);
  server.on("/status", sendState);
  server.on("/disarm", []() {
    portENTER_CRITICAL(&lock);
    webDisarmLocked();
    portEXIT_CRITICAL(&lock);
    sendState();
  });
  server.on("/estop", []() {
    portENTER_CRITICAL(&lock);
    webEstopLocked();
    portEXIT_CRITICAL(&lock);
    Serial.println("EMERGENCY STOP");
    sendState();
  });
  server.on("/reset", []() {
    portENTER_CRITICAL(&lock);
    webResetLocked();
    portEXIT_CRITICAL(&lock);
    sendState();
  });
  server.begin();
}

void loop() {
  server.handleClient();
  checkSerial();

  static unsigned long lastCheck = 0;
  if (millis() - lastCheck >= 500) {
    lastCheck = millis();
    // No phone connected (serial control has sessionId 0 and does not need one)
    if (armed && sessionId != 0 && WiFi.softAPgetStationNum() == 0) {
      portENTER_CRITICAL(&lock);
      disarmLocked();
      portEXIT_CRITICAL(&lock);
    }
  }
  delay(2);
}
