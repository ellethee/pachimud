-- PachiMudLet: finestre di testo (pannello e chat). Ognuna e' una MiniConsole dentro un contenitore spostabile di Mudlet:
-- si trascina dal bordo, col tasto destro si aggancia a un altro bordo, si blocca o si riduce, e Mudlet ricorda la posizione.
-- (Le finestre "utente" agganciate a destra, invece, finiscono strette e chiuse sotto l'interfaccia di serie.)
pachimudlet = pachimudlet or {}
pachimudlet.window = pachimudlet.window or {}
local M = pachimudlet.window

--- Apre la finestra `name` agganciata al bordo `edge` (`left` o `right`) con `width` (percentuale della finestra, es. `"22%"`) e `height`.
--- Ritorna `{ box = contenitore, console = MiniConsole }`: si scrive con `console:echo(testo)` e si svuota con `console:clear()`.
function M.open(name, title, edge, width, height)
  local box = Adjustable.Container:new({
    name = name .. "Box", titleText = title, padding = 2, attached = edge, x = edge == "right" and ("-" .. width) or 0, y = 0, width = width, height = height,
  })
  local console = Geyser.MiniConsole:new({ name = name, x = 0, y = 0, width = "100%", height = "100%", color = "black" }, box)
  if console.enableAutoWrap then console:enableAutoWrap() end  -- le righe lunghe vanno a capo alla larghezza della finestra
  if pachimudlet.ui then pachimudlet.ui.fit() end
  return { box = box, console = console }
end

--- Chiude la finestra e restituisce lo spazio che occupava.
function M.close(window)
  if not window then return end
  window.box:type_delete()
  window.box:hide()
end
