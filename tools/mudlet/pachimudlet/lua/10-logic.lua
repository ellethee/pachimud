-- PachiMudLet: logica pura (nessuna chiamata a Mudlet), cosi' si prova anche con `lua` da riga di comando.
pachimudlet = pachimudlet or {}
local M = {}
pachimudlet.logic = M

-- Le direzioni del GMCP di PachiMud (`Room.Info.exits`) con il numero di uscita di Mudlet e lo
-- scostamento sulla mappa. Sono le sei del server: nord, est, sud, ovest, su, giu'.
M.DIRECTIONS = {
  n = { id = 1, dx = 0, dy = 1, dz = 0 },
  e = { id = 4, dx = 1, dy = 0, dz = 0 },
  s = { id = 6, dx = 0, dy = -1, dz = 0 },
  w = { id = 5, dx = -1, dy = 0, dz = 0 },
  u = { id = 9, dx = 0, dy = 0, dz = 1 },
  d = { id = 10, dx = 0, dy = 0, dz = -1 },
}

-- Ordine in cui si mostrano le uscite.
M.ORDER = { "n", "e", "s", "w", "u", "d" }

-- Nome dell'area quando la zona della stanza e' vuota.
M.DEFAULT_AREA = "PachiMud"

--- Numero da un valore del GMCP (arriva come numero o come stringa); 0 se non lo e'.
function M.number(value)
  return tonumber(value) or 0
end

--- Testo di una barra: `HP 12/30`.
function M.gauge_text(label, current, max)
  return string.format("%s %d/%d", label, M.number(current), M.number(max))
end

--- Uscite in ordine fisso, come lista di lettere: `{"n", "s"}`.
function M.exit_letters(exits)
  local letters = {}
  for _, letter in ipairs(M.ORDER) do
    if type(exits) == "table" and exits[letter] ~= nil then
      letters[#letters + 1] = letter
    end
  end
  return letters
end

--- Riga di stato del personaggio da `gmcp.Char.Status`.
function M.status_line(status)
  if type(status) ~= "table" then return "" end
  local line = string.format("%s  Lv %d  %s gold  XP %s",
    tostring(status.name or "?"), M.number(status.level), tostring(status.gold or 0), tostring(status.xp or 0))
  if M.number(status.next_xp) ~= 0 then
    line = line .. string.format(" (next %d)", M.number(status.next_xp))
  end
  return line
end

--- Riga della stanza da `gmcp.Room.Info`.
function M.room_line(room)
  if type(room) ~= "table" then return "" end
  local exits = table.concat(M.exit_letters(room.exits), " ")
  local zone = (room.area ~= nil and room.area ~= "") and ("  |  " .. room.area) or ""
  return string.format("%s [%s]%s  |  exits: %s",
    tostring(room.name or "?"), tostring(room.num or "?"), zone, exits ~= "" and exits or "none")
end

--- Nome dell'area per una stanza.
function M.area_name(room)
  if type(room.area) == "string" and room.area ~= "" then return room.area end
  return M.DEFAULT_AREA
end

--- La direzione (lettera) con cui da una stanza si arriva a `target`, o nil. Con piu' uscite verso la
--- stessa stanza vince la prima in ordine fisso.
function M.direction_to(exits, target)
  if type(exits) ~= "table" then return nil end
  for _, letter in ipairs(M.ORDER) do
    if exits[letter] ~= nil and tonumber(exits[letter]) == target then return letter end
  end
  return nil
end

--- Coordinate di una stanza che si trova oltre `letter` rispetto a (x, y, z).
function M.neighbour(x, y, z, letter)
  local d = M.DIRECTIONS[letter]
  return x + d.dx, y + d.dy, z + d.dz
end

return M
