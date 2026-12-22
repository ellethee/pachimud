-- Prove di PachiMudLet con un Mudlet finto: `lua5.1 tests/run.lua` dalla cartella del pacchetto.
-- Finto = la mappa in memoria, Geyser che registra cio' che gli si scrive, gmcp riempito a mano.

local failures = 0
local function check(name, got, want)
  if got ~= want then
    failures = failures + 1
    print(string.format("FAIL %s: got %s, want %s", name, tostring(got), tostring(want)))
  end
end

-- ---- Mudlet finto -------------------------------------------------------------------------------
local rooms, areas, exits, coords, handlers, cechoed, border = {}, {}, {}, {}, {}, {}, { top = 0 }
local next_area = 0
gmcp = {}
function roomExists(id) return rooms[id] ~= nil end
function addRoom(id) rooms[id] = { name = "", user = {} }; return true end
function setRoomName(id, name) rooms[id].name = name end
function setRoomArea(id, area) rooms[id].area = area end
function setRoomUserData(id, key, value) rooms[id].user[key] = value end
function setRoomCoordinates(id, x, y, z) coords[id] = { x, y, z } end
function getRoomCoordinates(id) return coords[id][1], coords[id][2], coords[id][3] end
function setExit(from, to, dir)
  assert(rooms[from] and rooms[to], "setExit verso una stanza che non esiste")
  exits[from .. ">" .. to] = dir
end
function getAreaTable() return areas end
function addAreaName(name) next_area = next_area + 1; areas[name] = next_area; return next_area end
function updateMap() end
local packages, uninstalled = { "echo", "generic_mapper" }, {}
function getPackages() return packages end
function uninstallPackage(name) uninstalled[#uninstalled + 1] = name end
function table.contains(list, value) for _, item in ipairs(list) do if item == value then return true end end return false end
function centerview(id) rooms.centered = id end
function setBorderTop(px) border.top = px end
function cecho(text) cechoed[#cechoed + 1] = text end
function registerNamedEventHandler(user, name, event, fn) handlers[user .. "/" .. name] = { event, fn } end
function deregisterNamedHandler(user, name) handlers[user .. "/" .. name] = nil end
local sent, consoles, fitted = {}, {}, 0
function sendGMCP(text) sent[#sent + 1] = text end

local function widget(extra)
  local w = { text = nil, hidden = false }
  function w:setStyleSheet() end
  function w:echo(text) self.text = text end
  function w:hide() self.hidden = true end
  function w:type_delete() self.deleted = true end
  function w:setValue(cur, max, text) self.cur, self.max, self.text = cur, max, text end
  function w:connectToBorder(edge) self.border = edge end
  if extra then extra(w) end
  return w
end
Adjustable = { Container = { new = function(_, cfg) return widget() end } }
local timers, mapwidget = {}, 0
function tempTimer(_, fn) timers[#timers + 1] = fn end
function openMapWidget() mapwidget = mapwidget + 1 end
Geyser = {
  Container = { new = function(_, cfg) return widget() end },
  Label = { new = function(_, cfg) return widget() end },
  MiniConsole = { new = function(_, cfg)
    local w = widget(function(c)
      c.text = ""
      function c:echo(text) self.text = self.text .. text end
      function c:clear() self.text = "" end
    end)
    consoles[cfg.name] = w
    return w
  end },
  Gauge = { new = function(_, cfg) return widget(function(w) w.front = widget(); w.back = widget() end) end },
}

local function load(name) dofile("lua/" .. name) end

-- ---- compatibilita' con Mudlet senza le funzioni di accessibilita' ------------------------------------
load("05-compat.lua")
check("Label:setAccessibleName definita se manca", type(Geyser.Label.setAccessibleName), "function")
check("Label:setAccessibleRole definita se manca", type(Geyser.Label.setAccessibleRole), "function")
local own = function() return "mio" end
Geyser.Label.setAccessibleName = own
load("05-compat.lua")
check("quella di Mudlet non si tocca", Geyser.Label.setAccessibleName, own)

-- ---- logica pura ---------------------------------------------------------------------------------
load("10-logic.lua")
local logic = pachimudlet.logic
check("gauge_text", logic.gauge_text("HP", 12, 30), "HP 12/30")
check("gauge_text stringhe", logic.gauge_text("MP", "5", "9"), "MP 5/9")
check("exit_letters ordine", table.concat(logic.exit_letters({ d = 1, n = 2, w = 3 }), ""), "nwd")
check("exit_letters vuote", #logic.exit_letters(nil), 0)
check("status", logic.status_line({ name = "Ada", level = 5, gold = 120, xp = 900, next_xp = 100 }),
  "Ada  Lv 5  120 gold  XP 900 (next 100)")
check("status senza next", logic.status_line({ name = "Ada", level = 5, gold = 0, xp = 0, next_xp = 0 }),
  "Ada  Lv 5  0 gold  XP 0")
check("status con esperienza oltre il livello", logic.status_line({ name = "Ada", level = 5, gold = 0, xp = 110, next_xp = -10 }),
  "Ada  Lv 5  0 gold  XP 110 (next -10)")
check("room", logic.room_line({ name = "Piazza", num = 3001, area = "Inizio", exits = { s = 3002, n = 3003 } }),
  "Piazza [3001]  |  Inizio  |  exits: n s")
check("room senza uscite", logic.room_line({ name = "Cella", num = 1, area = "", exits = {} }),
  "Cella [1]  |  exits: none")
check("direction_to", logic.direction_to({ n = 7, s = 9 }, 9), "s")
check("direction_to assente", logic.direction_to({ n = 7 }, 9), nil)
check("area_name vuota", logic.area_name({ area = "" }), "PachiMud")
local x, y, z = logic.neighbour(2, 2, 2, "w")
check("neighbour", x .. "," .. y .. "," .. z, "1,2,2")

-- ---- mappa ---------------------------------------------------------------------------------------
load("20-mapper.lua")
check("si dichiara uno script di mapping", mudlet.mapper_script, true)
timers[1]()  -- un attimo dopo il caricamento: senza l'interfaccia di serie apre la mappa
check("apre la mappa", mapwidget, 1)
packages = { "echo", "mudlet-base-ui" }
timers[1]()
check("non la apre se c'e' l'interfaccia di serie", mapwidget, 1)
packages = { "echo", "generic_mapper" }
check("toglie il mapper generico", table.concat(uninstalled, ","), "generic_mapper")
check("e lo dice", #cechoed, 1)
packages = { "echo" }
pachimudlet.map.retire_generic_mapper()
check("senza mapper generico non fa nulla", #uninstalled, 1)
cechoed = {}
local function enter(info) gmcp.Room = { Info = info }; pachimudlet.map.on_room() end

enter({ num = 1, name = "Piazza", area = "Inizio", environment = "city", exits = { n = 2 } })
check("stanza 1 creata", rooms[1].name, "Piazza")
check("stanza 1 coordinate", table.concat(coords[1], ","), "0,0,0")
check("uscita verso stanza che non c'e' ancora", exits["1>2"], nil)

enter({ num = 2, name = "Strada", area = "Inizio", environment = "field", exits = { s = 1, e = 3 } })
check("stanza 2 a nord della 1", table.concat(coords[2], ","), "0,1,0")
check("uscita 1>2 completata", exits["1>2"], 1)
check("uscita 2>1", exits["2>1"], 6)
check("stessa area", rooms[2].area, rooms[1].area)
check("terreno", rooms[2].user.environment, "field")
check("centrata", rooms.centered, 2)

enter({ num = 3, name = "Bosco", area = "Foresta", environment = "forest", exits = { w = 2 } })
check("altra zona: area nuova", rooms[3].area ~= rooms[1].area, true)
check("altra zona: parte da zero", table.concat(coords[3], ","), "0,0,0")
check("uscita 2>3 completata", exits["2>3"], 4)

enter({ num = 1, name = "Piazza", area = "Inizio", environment = "city", exits = { n = 2 } })
check("rivisitata: coordinate invariate", table.concat(coords[1], ","), "0,0,0")
enter({ num = 9, name = "Torre", area = "Inizio", environment = "city", exits = {} })
check("senza uscita nota parte da zero", table.concat(coords[9], ","), "0,0,0")

-- ---- barra ---------------------------------------------------------------------------------------
gmcp.Char = {
  Vitals = { hp = 10, maxhp = 20, mp = 3, maxmp = 0, ep = 7, maxep = 7 },
  Status = { name = "Ada", level = 2, gold = 5, xp = 10, next_xp = 90 },
}
load("30-ui.lua")
local ui = pachimudlet.ui
local bars = ui.root
check("le barre sono nel contenitore spostabile", bars ~= nil and not bars.deleted, true)
check("hp", ui.hp.text, "HP 10/20")
check("hp valore", ui.hp.cur, 10)
check("mp con massimo 0 non divide per zero", ui.mp.max, 1)
check("stato", ui.status.text, "Ada  Lv 2  5 gold  XP 10 (next 90)")
check("stanza", ui.room.text, "Torre [9]  |  Inizio  |  exits: none")
check("gestore dei vitali", handlers["PachiMudLet/vitals"][1], "gmcp.Char.Vitals")
check("gestore della mappa", handlers["PachiMudLet/map"][1], "gmcp.Room.Info")

gmcp.Char.Vitals = { hp = 1, maxhp = 20, mp = 3, maxmp = 3, ep = 0, maxep = 7 }
ui.on_vitals()
check("hp aggiornati", ui.hp.text, "HP 1/20")

-- ---- liste del GMCP ------------------------------------------------------------------------------
load("15-lists.lua")
local lists = pachimudlet.lists
local rows = lists.apply({}, "List", { { id = 1, name = "una spada" }, { id = 2, name = "un pane" } }, nil, "id")
check("List: righe", #rows, 2)
rows = lists.apply(rows, "Add", nil, { id = 3, name = "una torcia" }, "id")
check("Add", #rows, 3)
rows = lists.apply(rows, "Update", nil, { id = 2, name = "un pane", condition = 40 }, "id")
check("Update sostituisce", rows[2].condition, 40)
rows = lists.apply(rows, "Update", nil, { id = 9, name = "nuovo" }, "id")
check("Update di una riga che non c'era la aggiunge", #rows, 4)
rows = lists.apply(rows, "Remove", nil, { id = 1, name = "una spada" }, "id")
check("Remove", #rows, 3)
check("Remove: resta la prima in ordine", rows[1].id, 2)
check("riga senza chiave si ignora", #lists.apply(rows, "Add", nil, { name = "x" }, "id"), 3)
check("item_text con condizione", lists.item_text({ name = "una spada", condition = 75 }), "una spada (75%)")
check("equipaggiamento: slot vuoti saltati", table.concat(lists.equipment_lines({
  { slot = "head", name = "testa", item = { name = "un elmo" } }, { slot = "wield", name = "arma" } }), "|"), "testa: un elmo")
check("effetti", table.concat(lists.effect_lines({ { id = "sanctuary", name = "santuario", expiring = true }, { id = "bless" } }), "|"),
  "santuario !|bless")
check("gruppo", lists.group_lines({ members = { { name = "Ada", level = 5, hp = 1, maxhp = 2, mp = 3, maxmp = 4, ep = 5, maxep = 6,
  leader = true, here = false } } })[1], "*Ada Lv 5  HP 1/2  MP 3/4  MV 5/6 (away)")
check("pannello salta le sezioni vuote", lists.panel_text({ { "A", {} }, { "B", { "x" } } }), "B (1)\n  x")

-- ---- finestre ------------------------------------------------------------------------------------
load("35-window.lua")
local win = pachimudlet.window.open("prova", "Prova", "left", "20%", "100%")
check("finestra: contenitore e console", win.box ~= nil and consoles.prova == win.console, true)
win.console:echo("x")
pachimudlet.window.close(win)
check("finestra chiusa: contenitore tolto", win.box.deleted, true)
pachimudlet.window.close(nil)  -- senza finestra non fa nulla
Adjustable.Container.Attached = { left = { prova = true } }
ui.fit()
check("le barre si adattano ai pannelli a sinistra", bars.border, "left")

load("40-panel.lua")
local panel = pachimudlet.panel
local function text() return consoles.pachimudletPanel.text end
check("chiede i pacchetti", sent[1], 'Core.Supports.Add ["Char.Items 1", "Char.Equipment 1", "Char.Effects 1", "Group.List 1", '
  .. '"Room.Players 1", "World.Clock 1", "World.Sky 1", "Combat.Status 1", "Combat.Share 1"]')
check("chiede le liste intere", table.concat(sent, ",", 2), "Char.Items.Inv,Char.Equipment.Get,Char.Effects.Get,Group.List.Get,"
  .. "Room.Players.Get,World.Clock.Get,World.Sky.Get,Combat.Status.Get,Combat.Share.Get,Char.Skills.Get")
check("alla comparsa del personaggio richiede di nuovo", handlers["PachiMudLet/panel:enter"][1], "gmcp.Char.Name")
check("gestore dell'inventario", handlers["PachiMudLet/panel:gmcp.Char.Items.Add"][1], "gmcp.Char.Items.Add")
sent = {}
gmcp.Char.Items = { List = { location = "inv", items = { { id = 1, name = "una spada" }, { id = 4, name = "un sacco", attrib = "ct" } } } }
panel.on_event("gmcp.Char.Items.List")
check("inventario nella finestra", text(), "Inventory (2)\n  una spada\n  un sacco\n")
check("chiede il contenuto dei contenitori", table.concat(sent, ","), "Char.Items.Contents 4")
gmcp.Char.Items.List = { location = "rep4", items = { { id = 8, name = "una mela" } } }
panel.on_event("gmcp.Char.Items.List")
check("contenuto sotto il contenitore", text(), "Inventory (3)\n  una spada\n  un sacco\n    una mela\n")
gmcp.Char.Items.Add = { location = "room", item = { id = 7, name = "un sasso" } }
panel.on_event("gmcp.Char.Items.Add")
check("gli oggetti a terra non entrano nell'inventario", #panel.inventory, 2)
gmcp.Char.Items.Remove = { location = "inv", item = { id = 4, name = "un sacco" } }
panel.on_event("gmcp.Char.Items.Remove")
check("contenitore tolto col suo contenuto", text(), "Inventory (1)\n  una spada\n")
gmcp.Char.Items.Remove = { location = "inv", item = { id = 1, name = "una spada" } }
panel.on_event("gmcp.Char.Items.Remove")
check("inventario svuotato", text(), "\n")
gmcp.Group = { List = { leader = "Ada", members = { { name = "Ada", level = 1, leader = true, here = true } } } }
panel.on_event("gmcp.Group.List")
check("gruppo nella finestra", text(), "Group (1)\n  *Ada Lv 1  HP 0/0  MP 0/0  MV 0/0\n")
gmcp.Group.List = { members = {} }
panel.on_event("gmcp.Group.List")
check("fuori dal gruppo la sezione sparisce", text(), "\n")
panel.on_event("gmcp.Char.Effects.Add")  -- senza messaggio non fa nulla

gmcp.Room = { Players = { { name = "Bea", fullname = "Bea la Saggia" } } }
panel.on_event("gmcp.Room.Players")
check("persone nella stanza", text(), "Here (1)\n  Bea la Saggia\n")
gmcp.Room.AddPlayer = { name = "Carlo", fullname = "Carlo" }
panel.on_event("gmcp.Room.AddPlayer")
check("chi arriva", #panel.players, 2)
gmcp.Room.RemovePlayer = "Bea"
panel.on_event("gmcp.Room.RemovePlayer")
check("chi parte (il messaggio e' una stringa)", text(), "Here (1)\n  Carlo\n")
gmcp.Room.Players = {}
panel.on_event("gmcp.Room.Players")

gmcp.World = { Clock = { hour = 14, day = 3, month = 3, mon = "Marzo", year = 2, phase = "afternoon" } }
panel.on_event("gmcp.World.Clock")
check("orario", text(), "Time (1)\n  14:00  3 Marzo 2  (afternoon)\n")
gmcp.World.Sky = { sky = "rain" }
panel.on_event("gmcp.World.Sky")
check("orario e cielo", text(), "Time (1)\n  14:00  3 Marzo 2  (afternoon), rain\n")

gmcp.Combat = { Status = { active = true, target = { id = 5, name = "un lupo", health_percent = 60 },
  enemies = { { id = 5, name = "un lupo", health_percent = 60 } } },
  Share = { members = { { name = "Ada", damage = 12, percent = 100 } } } }
panel.on_event("gmcp.Combat.Status")
panel.on_event("gmcp.Combat.Share")
check("combattimento", string.match(text(), "Combat %(3%)\n  Target: un lupo 60%%\n  un lupo 60%%\n  Ada: 12 dmg %(100%%%)\n") ~= nil, true)
gmcp.Combat.Status = { active = false }
gmcp.Combat.Share = { members = {} }
panel.on_event("gmcp.Combat.Status")
panel.on_event("gmcp.Combat.Share")
check("fuori dal combattimento la sezione sparisce", string.find(text(), "Combat", 1, true), nil)

sent = {}
gmcp.Char.Skills = { Groups = { { id = "spell", name = "Magie" }, { id = "skill", name = "Abilita" } } }
panel.on_event("gmcp.Char.Skills.Groups")
check("chiede ogni gruppo di abilita'", table.concat(sent, "|"), 'Char.Skills.Get {"group": "spell"}|Char.Skills.Get {"group": "skill"}')
gmcp.Char.Skills.List = { group = "spell", list = { "fireball", "armor" }, learned = { 85, 40 }, ids = { "fireball", "armor" } }
panel.on_event("gmcp.Char.Skills.List")
check("magie nella finestra", string.match(text(), "Magie %(2%)\n  fireball 85%%\n  armor 40%%\n") ~= nil, true)

sent = {}
panel.on_protocol("sysProtocolEnabled", "MXP")
check("altro protocollo: niente richieste", #sent, 0)
panel.on_protocol("sysProtocolEnabled", "GMCP")
check("GMCP riattivato: richieste ripetute", #sent, 11)

-- ---- chat ----------------------------------------------------------------------------------------
sent = {}
load("50-chat.lua")
local chat = pachimudlet.chat
check("chiede la chat", sent[1], 'Core.Supports.Add ["Comm.Channel 1"]')
check("finestra chiusa finche' non arriva una riga", consoles.pachimudletChat, nil)
gmcp.Comm = { Channel = { Text = { talker = "Bea", channel = "gossip", text = "Bea gossips 'ciao'" } } }
packages = { "echo", "mudlet-base-ui" }
chat.on_text()
check("con l'interfaccia di serie la chat e' la sua", consoles.pachimudletChat, nil)
packages = { "echo" }
chat.on_text()
chat.on_text()
check("righe di chat", consoles.pachimudletChat.text, "Bea gossips 'ciao'\nBea gossips 'ciao'\n")
gmcp.Comm.Channel.Text = { channel = "gossip" }
chat.on_text()
check("riga senza testo ignorata", consoles.pachimudletChat.text, "Bea gossips 'ciao'\nBea gossips 'ciao'\n")
sent = {}
chat.on_protocol("sysProtocolEnabled", "GMCP")
check("chat: GMCP riattivato", #sent, 1)

ui.on_uninstall("sysUninstallPackage", "AltroPacchetto")
check("altro pacchetto: le barre restano", bars.deleted, nil)
ui.on_uninstall("sysUninstallPackage", "PachiMudLet")
check("disinstallato: contenitore tolto (e con lui il bordo)", bars.deleted, true)
panel.on_uninstall("sysUninstallPackage", "PachiMudLet")
chat.on_uninstall("sysUninstallPackage", "PachiMudLet")
check("disinstallato: finestre chiuse", panel.window == nil and chat.window == nil, true)
check("disinstallato: gestori tolti", next(handlers), nil)

if failures > 0 then
  print(failures .. " prove fallite")
  os.exit(1)
end
print("tutte le prove passano")
