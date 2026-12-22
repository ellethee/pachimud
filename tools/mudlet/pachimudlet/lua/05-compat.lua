-- PachiMudLet: compatibilita' con Mudlet piu' vecchi dell'interfaccia di serie. L'ultimo `mudlet-base-ui` chiama funzioni di
-- accessibilita' di Geyser.Label che Mudlet 5.0.1 non ha: l'errore blocca le sue barre (resta un solo blocco verde senza etichetta).
-- Dove mancano si definiscono vuote (non servono a nulla senza uno screen reader); dove ci sono non si tocca niente.
for _, name in ipairs({ "setAccessibleName", "setAccessibleRole" }) do
  if Geyser and Geyser.Label and not Geyser.Label[name] then Geyser.Label[name] = function() end end
end
