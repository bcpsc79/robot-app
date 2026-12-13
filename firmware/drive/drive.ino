#include <WiFi.h>
#include <WebServer.h>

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
const unsigned long WEB_TIMEOUT_MS = 300;      // Web page sends every 100 ms
const unsigned long SERIAL_TIMEOUT_MS = 1000;  // One serial "move" lasts this long
const unsigned long LOST_LINK_MS = 2000;       // Silence this long = disarm
const unsigned long REVERSE_PAUSE_MS = 200;    // Pause at zero before changing direction
const unsigned long DANGER_IDLE_MS = 30000;    // Unused danger mode switches itself off
const int DEADZONE = 10;                       // Joystick percent treated as zero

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

  if (armed && silent > LOST_LINK_MS) {
    disarmLocked();
  } else if (armed && silent > cmdTimeout) {
    cmdSpeed = 0;
    cmdSteer = 0;
    needNeutral = true;
  }
  if (dangerMode && now - lastMoveAt > DANGER_IDLE_MS) dangerMode = false;

  bool cut = estopLatched;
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
  TickType_t wake = xTaskGetTickCount();
  for (;;) {
    updateMotors();
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(LOOP_MS));
  }
}

// ================= WEB PAGE =================
const char PAGE[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>Robot Drive</title>
<style>
body{text-align:center;background:#f2f2f2;font-family:Arial;padding:10px;user-select:none;-webkit-user-select:none;}
body.danger{background:#5a0000;color:#fff;}
button{font-size:16px;font-weight:bold;padding:14px 22px;margin:6px;border:none;border-radius:10px;touch-action:none;}
#estop{background:red;color:#fff;font-size:22px;width:90%;padding:20px;}
#dangerBtn{background:#ff9800;color:#000;}
canvas{background:#ddd;border-radius:10px;touch-action:none;margin:8px;}
#state{font-size:20px;font-weight:bold;}
</style>
</head>
<body>
<button id="estop">EMERGENCY STOP</button>
<div id="state">DISARMED</div>
<div>
<button id="arm">ARM</button>
<button id="disarm">DISARM</button>
<button id="reset">RESET E-STOP</button>
</div>
<div><button id="dangerBtn">HOLD 2s: DANGER MODE</button></div>
<div>
<canvas id="speed" width="120" height="260"></canvas>
<canvas id="steer" width="260" height="120"></canvas>
</div>
<div>Speed <span id="sp">0</span>% | Steer <span id="st">0</span>%</div>

<script>
const $=id=>document.getElementById(id);
let sid=0,seq=0,busy=false,state='disarmed';
const value={speed:0,steer:0};

function show(s){
  state=s;
  const names={estop:'E-STOP ACTIVE',disarmed:'DISARMED',armed:'ARMED',danger:'DANGER MODE',offline:'NO CONNECTION'};
  $('state').innerText=names[s]||s;
  document.body.className=s==='danger'?'danger':'';
  $('dangerBtn').innerText=s==='danger'?'DANGER OFF':'HOLD 2s: DANGER MODE';
}

async function call(url){
  const abort=new AbortController();
  const timer=setTimeout(()=>abort.abort(),250);
  try{
    const r=await fetch(url,{signal:abort.signal,cache:'no-store'});
    return await r.text();
  }catch(e){return null;}
  finally{clearTimeout(timer);}
}

// Heartbeat: always send, even when the value is zero. One request at a time.
setInterval(async()=>{
  if(busy) return;
  busy=true;
  const r=sid
    ? await call(`/drive?sid=${sid}&seq=${++seq}&speed=${value.speed}&steer=${value.steer}`)
    : await call('/status');
  show(r===null?'offline':r);
  busy=false;
},100);

function joystick(name,vertical){
  const c=$(name),g=c.getContext('2d');
  const half=vertical?c.height/2:c.width/2,range=half-30;
  let pointer=null;
  function draw(){
    g.clearRect(0,0,c.width,c.height);
    const offset=value[name]/100*range;
    g.beginPath();
    g.arc(c.width/2+(vertical?0:offset),c.height/2-(vertical?offset:0),28,0,Math.PI*2);
    g.fillStyle=vertical?'#4CAF50':'#2196F3';
    g.fill();
    $(vertical?'sp':'st').innerText=value[name];
  }
  function move(e){
    const r=c.getBoundingClientRect();
    const d=vertical?half-(e.clientY-r.top):(e.clientX-r.left)-half;
    value[name]=Math.round(Math.max(-1,Math.min(1,d/range))*100);
    draw();
  }
  function release(){pointer=null;value[name]=0;draw();}
  c.addEventListener('pointerdown',e=>{pointer=e.pointerId;c.setPointerCapture(pointer);move(e);});
  c.addEventListener('pointermove',e=>{if(e.pointerId===pointer)move(e);});
  ['pointerup','pointercancel','lostpointercapture'].forEach(n=>c.addEventListener(n,release));
  draw();
}
joystick('speed',true);
joystick('steer',false);

$('estop').addEventListener('pointerdown',()=>{show('estop');call('/estop');});
$('reset').onclick=()=>call('/reset');
$('arm').onclick=async()=>{
  const r=await call('/arm');
  if(r && r!=='estop'){sid=r;seq=0;}
};
$('disarm').onclick=()=>{sid=0;call('/disarm');};

// Danger mode needs a deliberate 2 second hold. Turning it off is one tap.
let hold=null;
$('dangerBtn').addEventListener('pointerdown',()=>{
  if(state==='danger'){call(`/danger?sid=${sid}&on=0`);return;}
  hold=setTimeout(()=>call(`/danger?sid=${sid}&on=1`),2000);
});
['pointerup','pointerleave','pointercancel'].forEach(n=>$('dangerBtn').addEventListener(n,()=>clearTimeout(hold)));

// Leaving the page stops and disarms
function leave(){
  if(!sid) return;
  sid=0;
  fetch('/disarm',{keepalive:true});
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)leave();});
window.addEventListener('pagehide',leave);
</script>
</body>
</html>
)rawliteral";

// ================= WEB HANDLERS =================
void sendState() {
  server.send(200, "text/plain", stateText());
}

bool fromController() {
  return armed && server.hasArg("sid") &&
         strtoul(server.arg("sid").c_str(), nullptr, 10) == sessionId;
}

// Newest ARM takes over; the previous page is ignored from then on
void handleArm() {
  if (estopLatched) {
    sendState();
    return;
  }
  portENTER_CRITICAL(&lock);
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
      int speed = server.arg("speed").toInt();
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
  } else if (cmd.startsWith("move ") && cmd.indexOf(',') != -1) {
    if (!armed || sessionId != 0) {
      Serial.println("Type 'arm' first");
      return;
    }
    int comma = cmd.indexOf(',');
    portENTER_CRITICAL(&lock);
    commandLocked(cmd.substring(5, comma).toInt(), cmd.substring(comma + 1).toInt());
    portEXIT_CRITICAL(&lock);
  } else {
    Serial.println("Commands: arm | move <speed%,steer%> | stop | estop | reset | status");
    return;
  }
  Serial.println(stateText());
}

void checkSerial() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (line.length() > 0) runSerialCommand(line);
      line = "";
    } else if (line.length() < 32) {
      line += c;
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

  WiFi.softAP(ssid, password);
  Serial.print("WiFi AP started, IP: ");
  Serial.println(WiFi.softAPIP());

  server.on("/", []() { server.send_P(200, "text/html", PAGE); });
  server.on("/arm", handleArm);
  server.on("/drive", handleDrive);
  server.on("/danger", handleDanger);
  server.on("/status", sendState);
  server.on("/disarm", []() {
    portENTER_CRITICAL(&lock);
    disarmLocked();
    portEXIT_CRITICAL(&lock);
    sendState();
  });
  server.on("/estop", []() {
    portENTER_CRITICAL(&lock);
    estopLocked();
    portEXIT_CRITICAL(&lock);
    Serial.println("EMERGENCY STOP");
    sendState();
  });
  server.on("/reset", []() {
    portENTER_CRITICAL(&lock);
    estopLatched = false;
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
