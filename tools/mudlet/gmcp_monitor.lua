--[[
GMCP Monitor per Mudlet 5.x

Mostra in una finestra separata ogni pacchetto GMCP ricevuto dal MUD (RX) e,
quando possibile, quelli inviati da Mudlet tramite sendGMCP() (TX).

Installazione:
  1. Mudlet -> Script Editor (icona "Scripts" nella barra a sinistra).
  2. "+" per aggiungere un nuovo script, dagli un nome (es. "GMCP Monitor").
  3. Incolla tutto questo file nell'editor a destra e premi "Save Item"/Ctrl+S.
  4. Connettiti al mud: appena arriva il primo pacchetto GMCP si apre la
     finestra "GMCP Monitor".

Nota su TX: sendGMCP() intercetta solo i GMCP inviati da script Lua (i tuoi
o quelli di un package). I pacchetti che Mudlet invia automaticamente in fase
di negoziazione del protocollo (es. Core.Hello, Core.Supports.Set) partono
dal codice C++ interno del client, non passano da sendGMCP(), quindi non
compaiono qui. Per vedere anche quelli, usa la Debug Console nativa di
Mudlet (menu principale -> "Debug Console" / spunta "Enable GMCP" nelle
impostazioni dei protocolli di gioco).
--]]

local WINDOW_NAME = "GMCPMonitor"

local function ensureWindow()
  if gmcpMonitorWindowReady then
    return
  end
  openUserWindow(WINDOW_NAME)
  setUserWindowTitle(WINDOW_NAME, "GMCP Monitor")
  resizeWindow(WINDOW_NAME, 700, 450)
  gmcpMonitorWindowReady = true
end

local function logLine(direction, name, body)
  ensureWindow()
  local ts = os.date("%H:%M:%S")
  local tag = (direction == "RX") and "<green>RX<r>" or "<yellow>TX<r>"
  cecho(WINDOW_NAME, string.format("<light_grey>[%s]<r> %s <cyan>%s<r> %s\n", ts, tag, name, body))
end

-- Risolve "gmcp.Char.Vitals" nella tabella globale gmcp.Char.Vitals
local function resolveGmcpPath(dottedPath)
  local value = gmcp
  for key in dottedPath:gmatch("[^%.]+") do
    if type(value) ~= "table" then
      return nil
    end
    value = value[key]
  end
  return value
end

-- --- RICEZIONE: un solo handler generico cattura OGNI pacchetto GMCP in arrivo ---
local function onAnyGmcpEvent(_, origEvent)
  -- origEvent è del tipo "gmcp.Char.Vitals"; togliamo il prefisso "gmcp."
  local name = origEvent:gsub("^gmcp%.", "")
  local data = resolveGmcpPath(name)
  local ok, json = pcall(yajl.to_string, data)
  logLine("RX", name, ok and json or tostring(data))
end

if gmcpMonitorHandlerId then
  killAnonymousEventHandler(gmcpMonitorHandlerId)
end
gmcpMonitorHandlerId = registerAnonymousEventHandler("gmcp", onAnyGmcpEvent)

-- --- INVIO: logga ogni GMCP inviato al server tramite sendGMCP() ---
if not gmcpMonitorOrigSendGMCP then
  gmcpMonitorOrigSendGMCP = sendGMCP
end

function sendGMCP(message)
  logLine("TX", "", message)
  return gmcpMonitorOrigSendGMCP(message)
end

cecho("<light_grey>[GMCP Monitor] installato: la finestra si apre al primo pacchetto GMCP.\n")
