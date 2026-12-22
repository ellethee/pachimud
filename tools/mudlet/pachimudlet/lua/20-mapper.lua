-- PachiMudLet: mappa automatica da `gmcp.Room.Info` con la mappa di Mudlet.
-- Una stanza nuova prende le coordinate della stanza da cui arrivi, spostate nella direzione presa;
-- se arrivi da un'altra zona o senza un'uscita nota (teletrasporto) parte da (0, 0, 0) nella sua area.
-- shortcut: due stanze possono finire alle stesse coordinate (labirinti, uscite che non tornano indietro);
-- si sposta a mano con l'editor della mappa di Mudlet.
pachimudlet = pachimudlet or {}
pachimudlet.map = pachimudlet.map or {}
local M = pachimudlet.map
local logic = pachimudlet.logic

-- Mudlet mostra «Nessun script di mapping trovato» se nessuno script si dichiara un mapper (lo faceva quello generico, che qui si toglie).
mudlet = mudlet or {}
mudlet.mapper_script = true

-- Ultima stanza vista: { vnum, area, exits }. Sopravvive al ricaricamento dello script.
M.last = M.last or nil
-- Uscite verso stanze che non esistono ancora: waiting[destinazione] = { { from, direzione }, ... }.
M.waiting = M.waiting or {}

--- Toglie il mapper generico di Mudlet (c'e' di serie in ogni profilo): questo pacchetto disegna la mappa da solo, e quello, appena si apre la
--- mappa e non ha un prompt, scrive "Prompt not auto-detected", manda `look` e mostra la sua guida. Si prova subito, a profilo caricato (i
--- pacchetti di serie possono arrivare dopo il nostro) e a ogni pacchetto installato (il profilo puo' rimetterlo).
function M.retire_generic_mapper()
  if table.contains(getPackages(), "generic_mapper") then
    uninstallPackage("generic_mapper")
    cecho("<green>[PachiMudLet]<r> tolto il mapper generico di Mudlet: la mappa si disegna da sola, non serve «start mapping».\n")
  end
end
M.retire_generic_mapper()
registerNamedEventHandler("PachiMudLet", "retire_load", "sysLoadEvent", "pachimudlet.map.retire_generic_mapper")
registerNamedEventHandler("PachiMudLet", "retire_install", "sysInstallPackage", "pachimudlet.map.retire_generic_mapper")

--- Apre il widget della mappa, a meno che l'interfaccia di serie di Mudlet (`mudlet-base-ui`) non ne abbia gia' uno: un profilo ha un solo
--- widget della mappa, e con due quello dell'interfaccia di serie resta vuoto. Si decide un attimo dopo il caricamento: in un profilo nuovo
--- i pacchetti di serie arrivano dopo il nostro.
function M.open_widget()
  if openMapWidget and not table.contains(getPackages(), "mudlet-base-ui") then openMapWidget() end
end
tempTimer(1, M.open_widget)

--- Numero dell'area con questo nome, creandola se serve.
local function area_id(name)
  local known = getAreaTable()
  if known[name] then return known[name] end
  return addAreaName(name)
end

--- Mette la stanza appena creata accanto a quella da cui si arriva.
local function place(vnum, area, exits_of_last)
  local x, y, z = 0, 0, 0
  local last = M.last
  if last and last.area == area then
    local letter = logic.direction_to(exits_of_last, vnum)
    if letter then
      local lx, ly, lz = getRoomCoordinates(last.vnum)
      x, y, z = logic.neighbour(lx, ly, lz, letter)
    end
  end
  setRoomCoordinates(vnum, x, y, z)
end

--- Collega la stanza alle destinazioni che esistono; le altre aspettano che nascano.
local function link_exits(vnum, exits)
  for letter, target in pairs(exits) do
    local direction = logic.DIRECTIONS[letter]
    target = tonumber(target)
    if direction and target then
      if roomExists(target) then
        setExit(vnum, target, direction.id)
      else
        local list = M.waiting[target] or {}
        list[#list + 1] = { vnum, direction.id }
        M.waiting[target] = list
      end
    end
  end
end

--- Completa le uscite che puntavano a una stanza appena nata.
local function flush_waiting(vnum)
  for _, pending in ipairs(M.waiting[vnum] or {}) do
    setExit(pending[1], vnum, pending[2])
  end
  M.waiting[vnum] = nil
end

--- Evento `gmcp.Room.Info`: crea o aggiorna la stanza e centra la mappa.
function M.on_room()
  local info = gmcp and gmcp.Room and gmcp.Room.Info
  local vnum = type(info) == "table" and tonumber(info.num) or nil
  if not vnum then return end
  local exits = type(info.exits) == "table" and info.exits or {}
  local area = area_id(logic.area_name(info))
  if not area then return end
  if not roomExists(vnum) then
    addRoom(vnum)
    place(vnum, area, M.last and M.last.exits)
    flush_waiting(vnum)
  end
  setRoomName(vnum, tostring(info.name or ""))
  setRoomArea(vnum, area)
  setRoomUserData(vnum, "environment", tostring(info.environment or ""))
  link_exits(vnum, exits)
  M.last = { vnum = vnum, area = area, exits = exits }
  updateMap()
  centerview(vnum)
end

registerNamedEventHandler("PachiMudLet", "map", "gmcp.Room.Info", "pachimudlet.map.on_room")
