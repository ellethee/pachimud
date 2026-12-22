-- PachiMudLet: finestra della chat. Ogni riga di canale (`say`, `tell`, `gossip`...) arriva anche da `Comm.Channel.Text`
-- e qui si raccoglie, senza il resto del testo del gioco. L'interfaccia di serie di Mudlet (`mudlet-base-ui`) ha gia' la sua
-- sezione CHAT che legge lo stesso pacchetto: con quella la finestra non si apre. Il pacchetto si chiede con `Core.Supports.Add`.
pachimudlet = pachimudlet or {}
pachimudlet.chat = pachimudlet.chat or {}
local M = pachimudlet.chat
local window = pachimudlet.window

M.WINDOW = "PachiMudLet Chat"

--- Evento `gmcp.Comm.Channel.Text`: aggiunge la riga letta dal giocatore, nella finestra (aperta alla prima riga).
function M.on_text()
  local message = gmcp and gmcp.Comm and gmcp.Comm.Channel and gmcp.Comm.Channel.Text
  if type(message) ~= "table" or message.text == nil or table.contains(getPackages(), "mudlet-base-ui") then return end
  M.window = M.window or window.open("pachimudletChat", M.WINDOW, "right", "22%", "100%")
  M.window.console:echo(tostring(message.text) .. "\n")
end

--- Chiede la chat al server (anche la lista dei canali arriva: la finestra la ignora).
function M.subscribe()
  sendGMCP('Core.Supports.Add ["Comm.Channel 1"]')
end

--- Evento `sysProtocolEnabled`: il GMCP si e' (ri)attivato, il pacchetto va chiesto di nuovo.
function M.on_protocol(_, protocol)
  if protocol == "GMCP" then M.subscribe() end
end

--- Evento `sysUninstallPackage`: toglie i gestori e chiude la finestra.
function M.on_uninstall(_, package)
  if package ~= "PachiMudLet" then return end
  for _, name in ipairs({ "chat:text", "chat:protocol", "chat:uninstall" }) do deregisterNamedHandler("PachiMudLet", name) end
  window.close(M.window)
  M.window = nil
end

registerNamedEventHandler("PachiMudLet", "chat:text", "gmcp.Comm.Channel.Text", "pachimudlet.chat.on_text")
registerNamedEventHandler("PachiMudLet", "chat:protocol", "sysProtocolEnabled", "pachimudlet.chat.on_protocol")
registerNamedEventHandler("PachiMudLet", "chat:uninstall", "sysUninstallPackage", "pachimudlet.chat.on_uninstall")
M.subscribe()
