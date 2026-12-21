STICHWORTE: fahrzeug, auto, garage, jobfahrzeug, dienstwagen, spawnen, ausparken, einparken, polizei, police, ambulance, mechanic, firmenwagen, wagen, job
## MUSTER: Job-Fahrzeuge – Dienstwagen je nach Rang ausparken und wieder einparken

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_dienstwagen'
description 'Dienstfahrzeuge für Jobs'
version '1.0.0'

shared_scripts {
    '@es_extended/imports.lua',
    'config.lua'
}

client_script 'client.lua'
server_script 'server.lua'

dependencies {
    'es_extended',
    'esx_context'
}
```

DATEI: config.lua
```lua
Config = {}

Config.Job = 'police'
Config.Ausparken = vector3(454.6, -1017.4, 28.4)          -- Beispielkoordinaten, anpassen
Config.Spawn = { coords = vector3(438.4, -1018.3, 27.7), heading = 90.0 }
Config.Einparken = vector3(462.7, -1014.6, 28.1)
Config.Radius = 2.0

Config.Fahrzeuge = {
    { modell = 'police',  label = 'Streifenwagen',     minGrade = 0 },
    { modell = 'police3', label = 'Interceptor',       minGrade = 2 },
}

Config.Text = {
    Ausparken = 'Drücke ~INPUT_CONTEXT~ für Dienstfahrzeuge',
    Einparken = 'Drücke ~INPUT_CONTEXT~ um das Fahrzeug abzustellen',
    Titel = 'Dienstfahrzeuge',
    Kein = 'Dafür hast du nicht den nötigen Rang.',
    Belegt = 'Der Ausparkplatz ist belegt.',
}
```

DATEI: client.lua
```lua
local dienstwagen = {}   -- Kennzeichen der selbst ausgeparkten Wagen

local function hatJob()
    local job = ESX.GetPlayerData().job
    return job ~= nil and job.name == Config.Job
end

local function ausparken(index)
    ESX.TriggerServerCallback('narco_dienstwagen:darfAusparken', function(erlaubt, kennzeichen)
        if not erlaubt then
            ESX.ShowNotification(Config.Text.Kein)
            return
        end
        if not ESX.Game.IsSpawnPointClear(Config.Spawn.coords, 3.0) then
            ESX.ShowNotification(Config.Text.Belegt)
            return
        end
        local daten = Config.Fahrzeuge[index]
        ESX.Game.SpawnVehicle(daten.modell, Config.Spawn.coords, Config.Spawn.heading, function(fahrzeug)
            SetVehicleNumberPlateText(fahrzeug, kennzeichen)
            TaskWarpPedIntoVehicle(PlayerPedId(), fahrzeug, -1)
            dienstwagen[kennzeichen] = true
            -- TODO: Schlüssel über narco_garage geben (Export-Parameter in narco_garage nachsehen)
        end)
    end, index)
end

local function menueOeffnen()
    local grade = ESX.GetPlayerData().job.grade
    local elemente = { { unselectable = true, icon = 'fas fa-car', title = Config.Text.Titel } }
    for i, f in ipairs(Config.Fahrzeuge) do
        if grade >= f.minGrade then
            elemente[#elemente + 1] = { icon = 'fas fa-car-side', title = f.label, value = i }
        end
    end
    ESX.OpenContext('right', elemente, function(menu, element)
        ESX.CloseContext()
        if element.value then ausparken(element.value) end
    end)
end

CreateThread(function()
    while true do
        local schlaf = 1000
        if hatJob() then
            local ped = PlayerPedId()
            local coords = GetEntityCoords(ped)
            local fahrzeug = GetVehiclePedIsIn(ped, false)

            if fahrzeug == 0 and #(coords - Config.Ausparken) < Config.Radius then
                schlaf = 0
                ESX.ShowHelpNotification(Config.Text.Ausparken)
                if IsControlJustReleased(0, 38) then menueOeffnen() end
            elseif fahrzeug ~= 0 and #(coords - Config.Einparken) < 5.0 then
                local kennzeichen = ESX.Math.Trim(GetVehicleNumberPlateText(fahrzeug))
                if dienstwagen[kennzeichen] then
                    schlaf = 0
                    ESX.ShowHelpNotification(Config.Text.Einparken)
                    if IsControlJustReleased(0, 38) then
                        dienstwagen[kennzeichen] = nil
                        TaskLeaveVehicle(ped, fahrzeug, 0)
                        Wait(1500)
                        ESX.Game.DeleteVehicle(fahrzeug)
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
ESX.RegisterServerCallback('narco_dienstwagen:darfAusparken', function(source, cb, index)
    local xPlayer = ESX.GetPlayerFromId(source)
    local daten = Config.Fahrzeuge[tonumber(index) or 0]
    if not xPlayer or not daten then return cb(false) end

    local job = xPlayer.getJob()
    if job.name ~= Config.Job or job.grade < daten.minGrade then return cb(false) end
    if #(GetEntityCoords(GetPlayerPed(source)) - Config.Ausparken) > Config.Radius + 3.0 then return cb(false) end

    local kennzeichen = ('DIENST%02d'):format(math.random(0, 99))
    cb(true, kennzeichen)
end)
```

ZUSAMMENFASSUNG: Spieler mit dem passenden Job parken am Marker Dienstwagen je nach Rang aus und stellen sie am Einparkpunkt wieder ab; der Server prüft Job, Rang und Entfernung.
