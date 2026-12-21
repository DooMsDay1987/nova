STICHWORTE: item, benutzen, verwenden, usable, useable, essen, trinken, verband, heilen, medikament, weste, schutzweste, effekt, konsumieren
## MUSTER: Benutzbares Item – Item benutzen, Animation, Effekt (z.B. Verband heilt)

Ablauf: Server registriert das Item, prüft und entfernt es, dann spielt der Client Animation und Effekt.
Das Item muss in qs-inventory als useable = true eingetragen sein.

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_verband'
description 'Verband benutzen heilt den Spieler'
version '1.0.0'

shared_scripts {
    '@es_extended/imports.lua',
    'config.lua'
}

client_script 'client.lua'
server_script 'server.lua'

dependency 'es_extended'
```

DATEI: config.lua
```lua
Config = {}

Config.Item = 'bandage'
Config.Heilung = 40            -- Lebenspunkte (Ped-Gesundheit geht von 100 bis 200)
Config.Dauer = 4000
Config.Cooldown = 10

Config.Anim = { dict = 'missheistdockssetup1clipboard@idle_a', name = 'idle_a' }

Config.Text = {
    Benutzt = 'Du hast dich verbunden.',
    Warten = 'Du kannst noch keinen weiteren Verband benutzen.',
}
```

DATEI: client.lua
```lua
RegisterNetEvent('narco_verband:client:benutzen', function()
    local ped = PlayerPedId()
    RequestAnimDict(Config.Anim.dict)
    while not HasAnimDictLoaded(Config.Anim.dict) do Wait(10) end

    TaskPlayAnim(ped, Config.Anim.dict, Config.Anim.name, 8.0, -8.0, Config.Dauer, 49, 0, false, false, false)
    Wait(Config.Dauer)
    ClearPedTasks(ped)
    RemoveAnimDict(Config.Anim.dict)

    local neu = math.min(GetEntityMaxHealth(ped), GetEntityHealth(ped) + Config.Heilung)
    SetEntityHealth(ped, neu)
    ESX.ShowNotification(Config.Text.Benutzt)
end)
```

DATEI: server.lua
```lua
local letzteNutzung = {}

ESX.RegisterUsableItem(Config.Item, function(source)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    local jetzt = os.time()
    if letzteNutzung[src] and jetzt - letzteNutzung[src] < Config.Cooldown then
        xPlayer.showNotification(Config.Text.Warten)
        return
    end

    local item = xPlayer.getInventoryItem(Config.Item)
    if not item or item.count < 1 then return end

    letzteNutzung[src] = jetzt
    xPlayer.removeInventoryItem(Config.Item, 1)
    TriggerClientEvent('narco_verband:client:benutzen', src)
end)

AddEventHandler('playerDropped', function()
    letzteNutzung[source] = nil
end)
```

ZUSAMMENFASSUNG: Wird der Verband im Inventar benutzt, entfernt der Server ihn und der Spieler heilt sich nach einer kurzen Animation um 40 Lebenspunkte.
