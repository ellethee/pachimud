-- PachiMudLet: barra in alto con punti ferita, mana, movimento, stato del personaggio e della stanza.
pachimudlet = pachimudlet or {}
pachimudlet.ui = pachimudlet.ui or {}
local M = pachimudlet.ui
local logic = pachimudlet.logic

-- Altezze in pixel: tre barre, riga di stato, riga della stanza.
M.GAUGE_HEIGHT = 22
M.LINE_HEIGHT = 21
M.HEIGHT = M.GAUGE_HEIGHT + 2 * M.LINE_HEIGHT

local LINE_STYLE = "background-color: #1b1b1b; padding-left: 6px;"
local TEXT_COLOR = "#e0e0e0"

--- Barra a colori: `x` e `width` in percentuale della finestra.
local function make_gauge(name, x, width, color)
  local gauge = Geyser.Gauge:new({ name = name, x = x, y = 0, width = width, height = M.GAUGE_HEIGHT }, M.root)
  gauge.front:setStyleSheet("background-color: " .. color .. "; border: 1px solid #000;")
  gauge.back:setStyleSheet("background-color: #2b2b2b; border: 1px solid #000;")
  gauge:setValue(0, 1, "")
  return gauge
end

--- Riga di testo sotto le barre; `y` in pixel.
local function make_line(name, y)
  local label = Geyser.Label:new({ name = name, x = 0, y = y, width = "100%", height = M.LINE_HEIGHT }, M.root)
  label:setStyleSheet(LINE_STYLE)
  return label
end

--- Costruisce la barra una volta sola (un nuovo salvataggio dello script non la raddoppia).
function M.build()
  if M.root then return end
  M.root = Geyser.Container:new({ name = "pachimudletTop", x = 0, y = 0, width = "100%", height = M.HEIGHT })
  M.hp = make_gauge("pachimudletHp", "0%", "33%", "#a31515")
  M.mp = make_gauge("pachimudletMp", "33%", "34%", "#1f4fa8")
  M.mv = make_gauge("pachimudletMv", "67%", "33%", "#a88a1f")
  M.status = make_line("pachimudletStatus", M.GAUGE_HEIGHT)
  M.room = make_line("pachimudletRoom", M.GAUGE_HEIGHT + M.LINE_HEIGHT)
  setBorderTop(M.HEIGHT)
end

--- Aggiorna una barra con un valore e il suo massimo.
local function set_gauge(gauge, label, current, max)
  max = logic.number(max)
  gauge:setValue(logic.number(current), max > 0 and max or 1, logic.gauge_text(label, current, max))
end

--- Evento `gmcp.Char.Vitals`.
function M.on_vitals()
  local v = gmcp and gmcp.Char and gmcp.Char.Vitals
  if type(v) ~= "table" then return end
  set_gauge(M.hp, "HP", v.hp, v.maxhp)
  set_gauge(M.mp, "MP", v.mp, v.maxmp)
  set_gauge(M.mv, "MV", v.ep, v.maxep)
end

--- Evento `gmcp.Char.Status`.
function M.on_status()
  local line = logic.status_line(gmcp and gmcp.Char and gmcp.Char.Status)
  if line ~= "" then M.status:echo(line, TEXT_COLOR, "l") end
end

--- Evento `gmcp.Room.Info`.
function M.on_room()
  local line = logic.room_line(gmcp and gmcp.Room and gmcp.Room.Info)
  if line ~= "" then M.room:echo(line, TEXT_COLOR, "l") end
end

--- Ridisegna tutto con quello che il server ha gia' mandato (dopo un'installazione a gioco aperto).
function M.refresh()
  M.on_vitals()
  M.on_status()
  M.on_room()
end

-- Nomi con cui questo pacchetto registra i suoi gestori degli eventi (ui.lua e mapper.lua).
M.HANDLERS = { "vitals", "status", "room", "map", "retire_load", "retire_install", "uninstall" }

--- Evento `sysUninstallPackage`: toglie la barra e i gestori, e restituisce lo spazio alla finestra.
function M.on_uninstall(_, package)
  if package ~= "PachiMudLet" or not M.root then return end
  for _, name in ipairs(M.HANDLERS) do deregisterNamedHandler("PachiMudLet", name) end
  M.root:hide()
  setBorderTop(0)
  M.root = nil
end

M.build()
registerNamedEventHandler("PachiMudLet", "vitals", "gmcp.Char.Vitals", "pachimudlet.ui.on_vitals")
registerNamedEventHandler("PachiMudLet", "status", "gmcp.Char.Status", "pachimudlet.ui.on_status")
registerNamedEventHandler("PachiMudLet", "room", "gmcp.Room.Info", "pachimudlet.ui.on_room")
registerNamedEventHandler("PachiMudLet", "uninstall", "sysUninstallPackage", "pachimudlet.ui.on_uninstall")
M.refresh()
cecho("<green>[PachiMudLet]<r> caricato: barra e mappa si riempiono con il GMCP del gioco.\n")
if openMapWidget then openMapWidget() end
