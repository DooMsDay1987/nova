STICHWORTE: sammeln, farmen, pflücken, ernten, sammelpunkt, marker, abbauen, aufsammeln, plantage, feld
## MUSTER: Sammelpunkt – Spieler sammeln an Markern ein Item (optional nur für einen Job)

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_apfel'
description 'Apfelplantage – Äpfel sammeln'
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

Config.Job = nil                 -- nil = jeder darf sammeln, z.B. 'farmer' = nur dieser Job
Config.MinGrade = 0
Config.Item = 'apple'
Config.Menge = { min = 1, max = 3 }
Config.Dauer = 5000              -- Sammelzeit in ms
Config.Cooldown = 6              -- Sekunden pro Spieler (mindestens Dauer)
Config.Radius = 2.0

Config.Punkte = {                -- Beispielkoordinaten, anpassen
    vector3(2316.5, 4995.3, 42.3),
    vector3(2324.1, 5004.8, 42.6),
}

Config.Blip = { sprite = 285, farbe = 2, groesse = 0.8, name = 'Apfelplantage' }

Config.Text = {
    Hilfe = 'Drücke ~INPUT_CONTEXT~ zum Äpfel sammeln',
    Erfolg = 'Du hast %d Äpfel gesammelt.',
    Voll = 'Du kannst nichts mehr tragen.',
    Warten = 'Die Bäume brauchen noch einen Moment.',
}
```

DATEI: client.lua
```lua
local sammelt = false

local function hatJob()
    if not Config.Job then return true end
    local job = ESX.GetPlayerData().job
    return job ~= nil and job.name == Config.Job and job.grade >= Config.MinGrade
end

CreateThread(function()
    local p = Config.Punkte[1]
    local blip = AddBlipForCoord(p.x, p.y, p.z)
    SetBlipSprite(blip, Config.Blip.sprite)
    SetBlipColour(blip, Config.Blip.farbe)
    SetBlipScale(blip, Config.Blip.groesse)
    SetBlipAsShortRange(blip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentSubstringPlayerName(Config.Blip.name)
    EndTextCommandSetBlipName(blip)
end)

local function sammeln()
    sammelt = true
    local ped = PlayerPedId()
    TaskStartScenarioInPlace(ped, 'WORLD_HUMAN_GARDENER_PLANT', 0, true)
    Wait(Config.Dauer)
    ClearPedTasks(ped)
    TriggerServerEvent('narco_apfel:server:sammeln')   -- Server prüft und gibt die Items
    sammelt = false
end

CreateThread(function()
    while true do
        local schlaf = 1000
        if not sammelt and hatJob() then
            local coords = GetEntityCoords(PlayerPedId())
            for _, punkt in ipairs(Config.Punkte) do
                local dist = #(coords - punkt)
                if dist < 15.0 then
                    schlaf = 0
                    DrawMarker(2, punkt.x, punkt.y, punkt.z, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                        0.3, 0.3, 0.3, 120, 200, 80, 150, true, true, 2, false, nil, nil, false)
                    if dist < Config.Radius then
                        ESX.ShowHelpNotification(Config.Text.Hilfe)
                        if IsControlJustReleased(0, 38) then
                            sammeln()
                        end
                    end
                end
            end
        end
        Wait(schlaf)
    end
end)
```

DATEI: server.lua
```lua
local letzteAktion = {}

RegisterNetEvent('narco_apfel:server:sammeln', function()
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- 1. Job prüfen
    if Config.Job then
        local job = xPlayer.getJob()
        if job.name ~= Config.Job or job.grade < Config.MinGrade then return end
    end

    -- 2. Cooldown prüfen (gegen Spam/Exploits)
    local jetzt = os.time()
    if letzteAktion[src] and jetzt - letzteAktion[src] < Config.Cooldown then
        xPlayer.showNotification(Config.Text.Warten)
        return
    end

    -- 3. Entfernung prüfen
    local coords = GetEntityCoords(GetPlayerPed(src))
    local nahe = false
    for _, punkt in ipairs(Config.Punkte) do
        if #(coords - punkt) <= Config.Radius + 3.0 then
            nahe = true
            break
        end
    end
    if not nahe then return end

    -- 4. Platz im Inventar prüfen, dann geben
    local menge = math.random(Config.Menge.min, Config.Menge.max)
    if not xPlayer.canCarryItem(Config.Item, menge) then
        xPlayer.showNotification(Config.Text.Voll)
        return
    end

    letzteAktion[src] = jetzt
    xPlayer.addInventoryItem(Config.Item, menge)
    xPlayer.showNotification(Config.Text.Erfolg:format(menge))
end)

AddEventHandler('playerDropped', function()
    letzteAktion[source] = nil
end)
```

DATEI: install/qs_items.lua
```lua
-- In qs-inventory/shared/items.lua eintragen (Aufbau mit vorhandenen Items vergleichen):
['apple'] = {
    name = 'apple', label = 'Apfel', weight = 100, type = 'item', image = 'apple.png',
    unique = false, useable = false, shouldClose = true, description = 'Frisch gepflückt'
},
```

ZUSAMMENFASSUNG: Spieler können an den Sammelpunkten mit E Äpfel sammeln; der Server prüft Job, Cooldown, Entfernung und Inventarplatz.
