-- PachiMudLet: liste del GMCP (inventario, equipaggiamento, effetti, gruppo, persone, combattimento, abilita') e righe del pannello.
-- Logica pura (nessuna chiamata a Mudlet): si prova anche con `lua` da riga di comando.
-- Mudlet tiene solo l'ultimo messaggio di ogni tipo (`gmcp.Char.Items.Add` e' l'ultimo oggetto aggiunto),
-- quindi le liste intere si ricostruiscono qui applicando `List`, `Add`, `Update` e `Remove` nell'ordine.
pachimudlet = pachimudlet or {}
local M = {}
pachimudlet.lists = M

--- Messaggio del GMCP applicato a `rows` (array di righe), con `key` il campo che identifica una riga.
--- `List` sostituisce tutto; `Add` aggiunge (o sostituisce se c'e' gia'); `Update` sostituisce; `Remove` toglie.
--- `listed` sono le righe di `List`; `row` la riga di `Add`/`Update`/`Remove`.
function M.apply(rows, event, listed, row, key)
  if event == "List" then
    local fresh = {}
    for _, item in ipairs(type(listed) == "table" and listed or {}) do fresh[#fresh + 1] = item end
    return fresh
  end
  if type(row) ~= "table" or row[key] == nil then return rows end
  for index, current in ipairs(rows) do
    if current[key] == row[key] then
      if event == "Remove" then table.remove(rows, index) else rows[index] = row end
      return rows
    end
  end
  if event == "Add" or event == "Update" then rows[#rows + 1] = row end
  return rows
end

--- Nome di un oggetto, con la condizione se l'oggetto ne ha una: `una spada (75%)`.
function M.item_text(item)
  if type(item) ~= "table" then return "-" end
  local text = tostring(item.name or "?")
  if item.condition ~= nil then text = text .. string.format(" (%d%%)", tonumber(item.condition) or 0) end
  return text
end

--- Un contenitore (`c` tra le lettere di `attrib`, forma IRE).
function M.is_container(item)
  return type(item) == "table" and type(item.attrib) == "string" and string.find(item.attrib, "c", 1, true) ~= nil
end

--- Righe dell'inventario; sotto un contenitore, rientrato, il suo contenuto (`contents[id]`) se se ne conosce uno.
function M.inventory_lines(items, contents)
  local lines = {}
  for _, item in ipairs(items) do
    lines[#lines + 1] = M.item_text(item)
    for _, inside in ipairs(contents and contents[item.id] or {}) do lines[#lines + 1] = "  " .. M.item_text(inside) end
  end
  return lines
end

--- Righe dell'equipaggiamento: `testa: un elmo`; gli slot vuoti si saltano.
function M.equipment_lines(slots)
  local lines = {}
  for _, row in ipairs(slots) do
    if type(row.item) == "table" then lines[#lines + 1] = tostring(row.name or row.slot) .. ": " .. M.item_text(row.item) end
  end
  return lines
end

--- Righe degli effetti attivi; `!` segna quello che sta per finire.
function M.effect_lines(effects)
  local lines = {}
  for _, effect in ipairs(effects) do
    lines[#lines + 1] = tostring(effect.name or effect.id) .. (effect.expiring and " !" or "")
  end
  return lines
end

--- Righe del gruppo da `gmcp.Group.List`: `*` il capo, `(away)` chi e' in un'altra stanza.
function M.group_lines(group)
  local lines = {}
  if type(group) ~= "table" then return lines end
  for _, member in ipairs(type(group.members) == "table" and group.members or {}) do
    lines[#lines + 1] = string.format("%s%s Lv %d  HP %d/%d  MP %d/%d  MV %d/%d%s",
      member.leader and "*" or "", tostring(member.name or "?"), tonumber(member.level) or 0,
      tonumber(member.hp) or 0, tonumber(member.maxhp) or 0, tonumber(member.mp) or 0, tonumber(member.maxmp) or 0,
      tonumber(member.ep) or 0, tonumber(member.maxep) or 0, member.here == false and " (away)" or "")
  end
  return lines
end

--- Righe delle persone nella stanza da `Room.Players`: `fullname` (nome e titolo) se c'e', altrimenti `name`.
function M.player_lines(players)
  local lines = {}
  for _, player in ipairs(players) do lines[#lines + 1] = tostring(player.fullname or player.name or "?") end
  return lines
end

--- Orario e cielo da `World.Clock` e `World.Sky`: `14:00  3 Marzo 2  (afternoon), rain`; una riga sola, vuota se il server non ha mandato nulla.
function M.world_lines(clock, sky)
  local parts = {}
  if type(clock) == "table" and clock.hour ~= nil then
    parts[#parts + 1] = string.format("%02d:00  %d %s %d  (%s)", tonumber(clock.hour) or 0, tonumber(clock.day) or 0,
      tostring(clock.mon or clock.month or ""), tonumber(clock.year) or 0, tostring(clock.phase or ""))
  end
  if type(sky) == "table" and sky.sky ~= nil then parts[#parts + 1] = tostring(sky.sky) end
  return #parts > 0 and { table.concat(parts, ", ") } or {}
end

--- Righe del combattimento da `Combat.Status` (bersaglio e nemici con la salute rimasta) e `Combat.Share` (danno di ciascuno del gruppo).
function M.combat_lines(status, share)
  local lines = {}
  if type(status) == "table" and status.active then
    if type(status.target) == "table" then
      lines[#lines + 1] = string.format("Target: %s %d%%", tostring(status.target.name or "?"), tonumber(status.target.health_percent) or 0)
    end
    for _, enemy in ipairs(type(status.enemies) == "table" and status.enemies or {}) do
      lines[#lines + 1] = string.format("%s %d%%", tostring(enemy.name or "?"), tonumber(enemy.health_percent) or 0)
    end
  end
  for _, member in ipairs(type(share) == "table" and type(share.members) == "table" and share.members or {}) do
    lines[#lines + 1] = string.format("%s: %d dmg (%d%%)", tostring(member.name or "?"), tonumber(member.damage) or 0, tonumber(member.percent) or 0)
  end
  return lines
end

--- Righe di un gruppo di abilita' da `Char.Skills.List` (array paralleli `list` e `learned`): `fireball 85%`.
function M.skill_lines(group)
  local lines = {}
  if type(group) ~= "table" or type(group.list) ~= "table" then return lines end
  for index, name in ipairs(group.list) do
    lines[#lines + 1] = string.format("%s %d%%", tostring(name), tonumber(type(group.learned) == "table" and group.learned[index]) or 0)
  end
  return lines
end

--- Il testo del pannello: un titolo e le righe per ogni sezione che ne ha (`sections` = { {titolo, righe}, ... }).
function M.panel_text(sections)
  local out = {}
  for _, section in ipairs(sections) do
    if #section[2] > 0 then
      out[#out + 1] = string.format("%s (%d)", section[1], #section[2])
      for _, line in ipairs(section[2]) do out[#out + 1] = "  " .. line end
    end
  end
  return table.concat(out, "\n")
end

return M
