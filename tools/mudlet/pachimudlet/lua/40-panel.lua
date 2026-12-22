-- PachiMudLet: finestra con orario e cielo, persone nella stanza, combattimento, gruppo, effetti, abilita', equipaggiamento
-- e inventario (con il contenuto dei contenitori), da `World.*`, `Room.Players`, `Combat.*`, `Group.List`, `Char.Effects`,
-- `Char.Skills`, `Char.Equipment` e `Char.Items`. Questi pacchetti il server li manda solo a chi li chiede (`docs/gmcp.md`):
-- qui si chiedono con `Core.Supports.Add` e si ripete la richiesta quando il GMCP si riattiva.
pachimudlet = pachimudlet or {}
pachimudlet.panel = pachimudlet.panel or {}
local M = pachimudlet.panel
local lists = pachimudlet.lists

M.WINDOW = "PachiMudLet"
local window = pachimudlet.window
-- Pacchetti da chiedere al server, e le richieste che ne fanno arrivare subito la lista intera.
M.SUPPORTS = '["Char.Items 1", "Char.Equipment 1", "Char.Effects 1", "Group.List 1", "Room.Players 1", "World.Clock 1", "World.Sky 1", '
  .. '"Combat.Status 1", "Combat.Share 1"]'
M.REQUESTS = {
  "Char.Items.Inv", "Char.Equipment.Get", "Char.Effects.Get", "Group.List.Get", "Room.Players.Get", "World.Clock.Get", "World.Sky.Get",
  "Combat.Status.Get", "Combat.Share.Get", "Char.Skills.Get",
}
-- Gli eventi di Mudlet che il pannello ascolta (si registrano e si tolgono con questi nomi).
M.EVENTS = {
  "gmcp.Char.Items.List", "gmcp.Char.Items.Add", "gmcp.Char.Items.Update", "gmcp.Char.Items.Remove",
  "gmcp.Char.Equipment.List", "gmcp.Char.Equipment.Update",
  "gmcp.Char.Effects.List", "gmcp.Char.Effects.Add", "gmcp.Char.Effects.Update", "gmcp.Char.Effects.Remove",
  "gmcp.Group.List", "gmcp.Room.Players", "gmcp.Room.AddPlayer", "gmcp.Room.RemovePlayer",
  "gmcp.World.Clock", "gmcp.World.Sky", "gmcp.Combat.Status", "gmcp.Combat.Share",
  "gmcp.Char.Skills.Groups", "gmcp.Char.Skills.List",
}

-- Le liste intere, ricostruite dai messaggi. Sopravvivono al ricaricamento dello script.
M.inventory = M.inventory or {}
M.slots = M.slots or {}
M.effects = M.effects or {}
M.group = M.group or nil
M.players = M.players or {}
M.contents = M.contents or {}      -- id del contenitore -> oggetti che contiene
M.skill_groups = M.skill_groups or {}  -- [{id, name}] nell'ordine del server
M.skills = M.skills or {}          -- id del gruppo -> `Char.Skills.List`

--- Il messaggio GMCP di un evento: `gmcp.Char.Items.Add` -> la tabella `gmcp.Char.Items.Add`; nil se non c'e'.
local function message(package, kind)
  local node = gmcp
  for part in string.gmatch(package .. "." .. kind, "[^.]+") do
    if type(node) ~= "table" then return nil end
    node = node[part]
  end
  return node
end

--- Ridisegna la finestra con lo stato attuale.
function M.draw()
  M.window = M.window or window.open("pachimudletPanel", M.WINDOW, "left", "22%", "100%")
  M.window.console:clear()
  local sections = {
    { "Time", lists.world_lines(M.clock, M.sky) },
    { "Here", lists.player_lines(M.players) },
    { "Combat", lists.combat_lines(M.combat, M.share) },
    { "Group", lists.group_lines(M.group) },
    { "Effects", lists.effect_lines(M.effects) },
  }
  for _, group in ipairs(M.skill_groups) do
    sections[#sections + 1] = { tostring(group.name or group.id), lists.skill_lines(M.skills[group.id]) }
  end
  sections[#sections + 1] = { "Equipment", lists.equipment_lines(M.slots) }
  sections[#sections + 1] = { "Inventory", lists.inventory_lines(M.inventory, M.contents) }
  M.window.console:echo(lists.panel_text(sections) .. "\n")
end

--- Chiede il contenuto dei contenitori tra `items`: il server non lo aggiorna da solo, si chiede di nuovo a ogni cambio dell'inventario.
local function request_contents(items)
  for _, item in ipairs(items) do
    if lists.is_container(item) then sendGMCP("Char.Items.Contents " .. item.id) end
  end
end

--- `Char.Items`: l'inventario (`inv`) e il contenuto di un contenitore (`rep<id>`); gli oggetti a terra non entrano.
local function apply_items(kind, data)
  if data.location == "inv" then
    M.inventory = lists.apply(M.inventory, kind, data.items, data.item, "id")
    if kind == "Remove" then
      if type(data.item) == "table" then M.contents[data.item.id] = nil end
    else
      request_contents(kind == "List" and M.inventory or { data.item })
    end
    return
  end
  local container = tonumber(string.match(tostring(data.location), "^rep(%d+)$"))
  if container then M.contents[container] = lists.apply(M.contents[container] or {}, kind, data.items, data.item, "id") end
end

--- Chi arriva o parte: `Room.AddPlayer` e `Room.RemovePlayer "nome"` valgono come `Add` e `Remove` sulla lista di `Room.Players`.
local PLAYER_EVENTS = { Players = "List", AddPlayer = "Add", RemovePlayer = "Remove" }

--- Come si applica ogni pacchetto: per nome del pacchetto, con il tipo di messaggio e i suoi dati.
local APPLY = {
  ["Char.Items"] = apply_items,
  ["Char.Equipment"] = function(kind, data) M.slots = lists.apply(M.slots, kind, data.slots, data, "slot") end,
  ["Char.Effects"] = function(kind, data) M.effects = lists.apply(M.effects, kind, data.effects, data, "id") end,
  ["Group"] = function(_, data) M.group = data end,
  ["Room"] = function(kind, data)
    local row = type(data) == "string" and { name = data } or data
    M.players = lists.apply(M.players, PLAYER_EVENTS[kind], data, row, "name")
  end,
  ["World"] = function(kind, data) if kind == "Clock" then M.clock = data else M.sky = data end end,
  ["Combat"] = function(kind, data) if kind == "Status" then M.combat = data else M.share = data end end,
  ["Char.Skills"] = function(kind, data)
    if kind == "Groups" then
      M.skill_groups = data
      for _, group in ipairs(data) do sendGMCP('Char.Skills.Get {"group": "' .. tostring(group.id) .. '"}') end
    else
      M.skills[data.group] = data
    end
  end,
}

--- Applica un messaggio GMCP alla lista che gli corrisponde.
function M.on_event(event)
  local package, kind = string.match(event, "^gmcp%.(.+)%.(%a+)$")
  local data = package and message(package, kind)
  local apply = APPLY[package]
  if apply == nil or data == nil or (type(data) ~= "table" and type(data) ~= "string") then return end
  apply(kind, data)
  M.draw()
end

--- Chiede i pacchetti al server e ne fa mandare le liste intere. Si ripete quando il personaggio entra in gioco (`gmcp.Char.Name`):
--- le richieste fatte prima del login, come `Char.Skills.Get`, il server non le ha potute servire.
function M.subscribe()
  sendGMCP("Core.Supports.Add " .. M.SUPPORTS)
  for _, request in ipairs(M.REQUESTS) do sendGMCP(request) end
end

--- Evento `sysProtocolEnabled`: il GMCP si e' attivato (connessione o riconnessione), Mudlet ha rimandato i suoi
--- `Core.Supports.Set` e i nostri pacchetti vanno chiesti di nuovo.
function M.on_protocol(_, protocol)
  if protocol == "GMCP" then M.subscribe() end
end

--- Evento `sysUninstallPackage`: toglie gli ascoltatori e chiude la finestra.
function M.on_uninstall(_, package)
  if package ~= "PachiMudLet" then return end
  for _, event in ipairs(M.EVENTS) do deregisterNamedHandler("PachiMudLet", "panel:" .. event) end
  deregisterNamedHandler("PachiMudLet", "panel:enter")
  deregisterNamedHandler("PachiMudLet", "panel:protocol")
  deregisterNamedHandler("PachiMudLet", "panel:uninstall")
  window.close(M.window)
  M.window = nil
end

for _, event in ipairs(M.EVENTS) do
  registerNamedEventHandler("PachiMudLet", "panel:" .. event, event, "pachimudlet.panel.on_event")
end
registerNamedEventHandler("PachiMudLet", "panel:enter", "gmcp.Char.Name", "pachimudlet.panel.subscribe")
registerNamedEventHandler("PachiMudLet", "panel:protocol", "sysProtocolEnabled", "pachimudlet.panel.on_protocol")
registerNamedEventHandler("PachiMudLet", "panel:uninstall", "sysUninstallPackage", "pachimudlet.panel.on_uninstall")
M.subscribe()
