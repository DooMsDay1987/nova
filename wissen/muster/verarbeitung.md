STICHWORTE: verarbeiten, verarbeitung, herstellen, craften, umwandeln, pressen, kochen, produzieren, saft, verpacken, drogen, labor, mischen, zutaten
## MUSTER: Verarbeitung – Item A wird an einem Punkt in Item B umgewandelt (zweistufig, gegen Cheats)

Wichtig: Der Server merkt sich den START und prüft beim FERTIG, ob genug Zeit vergangen ist.
So kann ein Cheater die Verarbeitung nicht überspringen.

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_saftpresse'
description 'Äpfel zu Apfelsaft verarbeiten'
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

Config.Punkt = vector3(2433.2, 4969.4, 42.3)    -- Beispielkoordinaten, anpassen
Config.Radius = 1.5
Config.Dauer = 8000                              -- ms pro Durchgang
Config.Szenario = 'PROP_HUMAN_BBQ'

Config.Eingabe = { item = 'apple', menge = 3 }
Config.Ausgabe = { item = 'apfelsaft', menge = 1 }

Config.Text = {
    Hilfe = 'Drücke ~INPUT_CONTEXT~ um Äpfel zu pressen',
    Fehlt = 'Du brauchst 3 Äpfel.',
    Voll = 'Du kannst nichts mehr tragen.',
    Erfolg = 'Du hast eine Flasche Apfelsaft hergestellt.',
    Abbruch = 'Verarbeitung abgebrochen.',
}
```

DATEI: client.lua
```lua
local beschaeftigt = false

CreateThread(function()
    while true do
        local schlaf = 1000
        if not beschaeftigt then
            local dist = #(GetEntityCoords(PlayerPedId()) - Config.Punkt)
            if dist < 15.0 then
                schlaf = 0
                DrawMarker(1, Config.Punkt.x, Config.Punkt.y, Config.Punkt.z - 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                    1.2, 1.2, 0.4, 140, 90, 255, 120, false, false, 2, false, nil, nil, false)
                if dist < Config.Radius then
                    ESX.ShowHelpNotification(Config.Text.Hilfe)
                    if IsControlJustReleased(0, 38) then
                        TriggerServerEvent('narco_saftpresse:server:start')   -- Server prüft Items
                    end
                end
            end
        end
        Wait(schlaf)
    end
end)

-- Der Server erlaubt den Start
RegisterNetEvent('narco_saftpresse:client:start', function()
    beschaeftigt = true
    local ped = PlayerPedId()
    TaskStartScenarioInPlace(ped, Config.Szenario, 0, true)

    local ende = GetGameTimer() + Config.Dauer
    local abgebrochen = false
    while GetGameTimer() < ende do
        Wait(0)
        DisableControlAction(0, 24, true)    -- nicht schießen
        if #(GetEntityCoords(ped) - Config.Punkt) > Config.Radius + 1.0 then
            abgebrochen = true
            break
        end
    end

    ClearPedTasks(ped)
    if abgebrochen then
        TriggerServerEvent('narco_saftpresse:server:abbruch')
        ESX.ShowNotification(Config.Text.Abbruch)
    else
        TriggerServerEvent('narco_saftpresse:server:fertig')
    end
    beschaeftigt = false
end)
```

DATEI: server.lua
```lua
local laufend = {}   -- [src] = Startzeit

local function inReichweite(src)
    return #(GetEntityCoords(GetPlayerPed(src)) - Config.Punkt) <= Config.Radius + 3.0
end

local function hatGenug(xPlayer)
    local item = xPlayer.getInventoryItem(Config.Eingabe.item)
    return item ~= nil and item.count >= Config.Eingabe.menge
end

RegisterNetEvent('narco_saftpresse:server:start', function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer or laufend[src] or not inReichweite(src) then return end

    if not hatGenug(xPlayer) then
        xPlayer.showNotification(Config.Text.Fehlt)
        return
    end

    laufend[src] = os.time()
    TriggerClientEvent('narco_saftpresse:client:start', src)
end)

RegisterNetEvent('narco_saftpresse:server:fertig', function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local start = laufend[src]
    laufend[src] = nil
    if not xPlayer or not start then return end

    -- zu schnell fertig = Cheat
    if os.time() - start < math.floor(Config.Dauer / 1000) - 1 then return end
    if not inReichweite(src) or not hatGenug(xPlayer) then return end

    if not xPlayer.canCarryItem(Config.Ausgabe.item, Config.Ausgabe.menge) then
        xPlayer.showNotification(Config.Text.Voll)
        return
    end

    xPlayer.removeInventoryItem(Config.Eingabe.item, Config.Eingabe.menge)
    xPlayer.addInventoryItem(Config.Ausgabe.item, Config.Ausgabe.menge)
    xPlayer.showNotification(Config.Text.Erfolg)
end)

RegisterNetEvent('narco_saftpresse:server:abbruch', function()
    laufend[source] = nil
end)

AddEventHandler('playerDropped', function()
    laufend[source] = nil
end)
```

ZUSAMMENFASSUNG: An der Saftpresse werden 3 Äpfel in 8 Sekunden zu Apfelsaft verarbeitet; der Server prüft Start, Dauer, Entfernung und Items.
