-- PachiMudLet: finestra con gruppo, effetti, equipaggiamento e inventario, da `Char.Items`, `Char.Equipment`,
-- `Char.Effects` e `Group.List`. Questi pacchetti il server li manda solo a chi li chiede (`docs/gmcp.md`):
-- qui si chiedono con `Core.Supports.Add` e si ripete la richiesta quando il GMCP si riattiva.
pachimudlet = pachimudlet or {}
pachimudlet.panel = pachimudlet.panel or {}
local M = pachimudlet.panel
local lists = pachimudlet.lists

M.WINDOW = "PachiMudLet"
-- Pacchetti da chiedere al server, e le richieste che ne fanno arrivare subito la lista intera.
M.SUPPORTS = '["Char.Items 1", "Char.Equipment 1", "Char.Effects 1", "Group.List 1"]'
M.REQUESTS = { "Char.Items.Inv", "Char.Equipment.Get", "Char.Effects.Get", "Group.List.Get" }
-- Gli eventi di Mudlet che il pannello ascolta (si registrano e si tolgono con questi nomi).
M.EVENTS = {
  "gmcp.Char.Items.List", "gmcp.Char.Items.Add", "gmcp.Char.Items.Update", "gmcp.Char.Items.Remove",
  "gmcp.Char.Equipment.List", "gmcp.Char.Equipment.Update",
  "gmcp.Char.Effects.List", "gmcp.Char.Effects.Add", "gmcp.Char.Effects.Update", "gmcp.Char.Effects.Remove",
  "gmcp.Group.List",
}

-- Le liste intere, ricostruite dai messaggi. Sopravvivono al ricaricamento dello script.
M.inventory = M.inventory or {}
M.slots = M.slots or {}
M.effects = M.effects or {}
M.group = M.group or nil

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
  if not M.window_open then
    openUserWindow(M.WINDOW, false, true, "right")
    setUserWindowTitle(M.WINDOW, "PachiMudLet")
    M.window_open = true
  end
  clearUserWindow(M.WINDOW)
  echo(M.WINDOW, lists.panel_text({
    { "Group", lists.group_lines(M.group) },
    { "Effects", lists.effect_lines(M.effects) },
    { "Equipment", lists.equipment_lines(M.slots) },
    { "Inventory", lists.inventory_lines(M.inventory) },
  }) .. "\n")
end

--- Applica un messaggio GMCP alla lista che gli corrisponde.
function M.on_event(event)
  local package, kind = string.match(event, "^gmcp%.(.+)%.(%a+)$")
  local data = package and message(package, kind)
  if type(data) ~= "table" then return end
  if package == "Char.Items" then
    if data.location ~= "inv" then return end
    M.inventory = lists.apply(M.inventory, kind, data.items, data.item, "id")
  elseif package == "Char.Equipment" then
    M.slots = lists.apply(M.slots, kind, data.slots, data, "slot")
  elseif package == "Char.Effects" then
    M.effects = lists.apply(M.effects, kind, data.effects, data, "id")
  elseif package == "Group" then
    M.group = data
  end
  M.draw()
end

--- Chiede i pacchetti al server e ne fa mandare le liste intere.
function M.subscribe()
  sendGMCP("Core.Supports.Add " .. M.SUPPORTS)
  for _, request in ipairs(M.REQUESTS) do sendGMCP(request) end
end

--- Evento `sysProtocolEnabled`: il GMCP si e' attivato (connessione o riconnessione), Mudlet ha rimandato i suoi
--- `Core.Supports.Set` e i nostri pacchetti vanno chiesti di nuovo.
function M.on_protocol(_, protocol)
  if protocol == "GMCP" then M.subscribe() end
end

--- Evento `sysUninstallPackage`: toglie gli ascoltatori e nasconde la finestra.
function M.on_uninstall(_, package)
  if package ~= "PachiMudLet" then return end
  for _, event in ipairs(M.EVENTS) do deregisterNamedHandler("PachiMudLet", "panel:" .. event) end
  deregisterNamedHandler("PachiMudLet", "panel:protocol")
  deregisterNamedHandler("PachiMudLet", "panel:uninstall")
  if M.window_open then hideWindow(M.WINDOW) end
  M.window_open = false
end

for _, event in ipairs(M.EVENTS) do
  registerNamedEventHandler("PachiMudLet", "panel:" .. event, event, "pachimudlet.panel.on_event")
end
registerNamedEventHandler("PachiMudLet", "panel:protocol", "sysProtocolEnabled", "pachimudlet.panel.on_protocol")
registerNamedEventHandler("PachiMudLet", "panel:uninstall", "sysUninstallPackage", "pachimudlet.panel.on_uninstall")
M.subscribe()
