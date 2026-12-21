STICHWORTE: geldwäsche, geldwaesche, waschen, schwarzgeld, black_money, waschanlage, gebühr, umtauschen, wechseln, geld
## MUSTER: Geldwäsche – Schwarzgeld gegen Gebühr in Bargeld tauschen (Auswahl über esx_context)

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_geldwaesche'
description 'Schwarzgeld waschen'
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

Config.Punkt = vector3(1122.3, -3194.6, -40.4)  -- Beispielkoordinaten, anpassen
Config.Radius = 1.5
Config.Gebuehr = 0.20                            -- 20 %
Config.Pakete = { 1000, 5000, 10000, 25000 }     -- auswählbare Beträge
Config.Cooldown = 30                             -- Sekunden pro Spieler
Config.Dauer = 5000

Config.Text = {
    Hilfe = 'Drücke ~INPUT_CONTEXT~ um Geld zu waschen',
    Titel = 'Geldwäsche',
    Zuwenig = 'Du hast nicht genug Schwarzgeld.',
    Warten = 'Die Maschinen laufen noch. Warte kurz.',
    Erfolg = 'Du hast %s $ gewaschen und %s $ erhalten.',
}
```

DATEI: client.lua
```lua
local beschaeftigt = false

local function menueOeffnen()
    local elemente = {
        { unselectable = true, icon = 'fas fa-sack-dollar', title = Config.Text.Titel },
    }
    for i, betrag in ipairs(Config.Pakete) do
        local auszahlung = math.floor(betrag * (1 - Config.Gebuehr))
        elemente[#elemente + 1] = {
            icon = 'fas fa-money-bill',
            title = ('%s $ waschen'):format(betrag),
            description = ('Du erhältst %s $'):format(auszahlung),
            value = i,
        }
    end

    ESX.OpenContext('right', elemente, function(menu, element)
        ESX.CloseContext()
        if not element.value or beschaeftigt then return end
        beschaeftigt = true
        local ped = PlayerPedId()
        TaskStartScenarioInPlace(ped, 'PROP_HUMAN_PARKING_METER', 0, true)
        Wait(Config.Dauer)
        ClearPedTasks(ped)
        TriggerServerEvent('narco_geldwaesche:server:waschen', element.value)  -- nur den Index senden
        beschaeftigt = false
    end)
end

CreateThread(function()
    while true do
        local schlaf = 1000
        local dist = #(GetEntityCoords(PlayerPedId()) - Config.Punkt)
        if dist < 10.0 and not beschaeftigt then
            schlaf = 0
            DrawMarker(29, Config.Punkt.x, Config.Punkt.y, Config.Punkt.z, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                0.6, 0.6, 0.6, 140, 90, 255, 160, true, true, 2, false, nil, nil, false)
            if dist < Config.Radius then
                ESX.ShowHelpNotification(Config.Text.Hilfe)
                if IsControlJustReleased(0, 38) then
                    menueOeffnen()
                end
            end
        end
        Wait(schlaf)
    end
end)
```

DATEI: server.lua
```lua
local letzteWaesche = {}

RegisterNetEvent('narco_geldwaesche:server:waschen', function(index)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- Betrag kommt aus der Server-Config, nie vom Client
    local betrag = Config.Pakete[tonumber(index) or 0]
    if not betrag then return end

    local jetzt = os.time()
    if letzteWaesche[src] and jetzt - letzteWaesche[src] < Config.Cooldown then
        xPlayer.showNotification(Config.Text.Warten)
        return
    end

    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Punkt) > Config.Radius + 3.0 then return end

    if xPlayer.getAccount('black_money').money < betrag then
        xPlayer.showNotification(Config.Text.Zuwenig)
        return
    end

    local auszahlung = math.floor(betrag * (1 - Config.Gebuehr))
    letzteWaesche[src] = jetzt
    xPlayer.removeAccountMoney('black_money', betrag, 'Geldwäsche')
    xPlayer.addMoney(auszahlung, 'Geldwäsche')
    xPlayer.showNotification(Config.Text.Erfolg:format(betrag, auszahlung))
end)

AddEventHandler('playerDropped', function()
    letzteWaesche[source] = nil
end)
```

ZUSAMMENFASSUNG: Am Waschpunkt wählt der Spieler einen Betrag; der Server zieht das Schwarzgeld ab und zahlt 80 % als Bargeld aus (Cooldown 30 Sekunden).
