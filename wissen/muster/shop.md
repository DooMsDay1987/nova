STICHWORTE: shop, laden, kaufen, verkaufen, händler, haendler, npc, ped, store, kiosk, angebot, preis, artikel
## MUSTER: Shop mit NPC – Artikel kaufen (Bar oder Bank) über esx_context

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_kiosk'
description 'Kiosk mit Verkäufer-NPC'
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

Config.Ped = {
    modell = 'mp_m_shopkeep_01',
    position = vector3(24.47, -1346.62, 29.5),    -- Beispielkoordinaten, anpassen
    heading = 271.0,
}
Config.Radius = 2.0

Config.Artikel = {
    { item = 'bread',  label = 'Brot',   preis = 5 },
    { item = 'water',  label = 'Wasser', preis = 3 },
}

Config.Blip = { sprite = 52, farbe = 2, groesse = 0.7, name = 'Kiosk' }

Config.Text = {
    Hilfe = 'Drücke ~INPUT_CONTEXT~ um einzukaufen',
    Titel = 'Kiosk',
    Zuwenig = 'Du hast nicht genug Geld.',
    Voll = 'Du kannst nichts mehr tragen.',
    Gekauft = 'Du hast %s für %s $ gekauft.',
}
```

DATEI: client.lua
```lua
local ped

CreateThread(function()
    local p = Config.Ped.position
    local blip = AddBlipForCoord(p.x, p.y, p.z)
    SetBlipSprite(blip, Config.Blip.sprite)
    SetBlipColour(blip, Config.Blip.farbe)
    SetBlipScale(blip, Config.Blip.groesse)
    SetBlipAsShortRange(blip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentSubstringPlayerName(Config.Blip.name)
    EndTextCommandSetBlipName(blip)

    local modell = joaat(Config.Ped.modell)
    RequestModel(modell)
    while not HasModelLoaded(modell) do Wait(10) end
    ped = CreatePed(4, modell, p.x, p.y, p.z - 1.0, Config.Ped.heading, false, true)
    FreezeEntityPosition(ped, true)
    SetEntityInvincible(ped, true)
    SetBlockingOfNonTemporaryEvents(ped, true)
    SetModelAsNoLongerNeeded(modell)
end)

local function shopOeffnen()
    local elemente = {
        { unselectable = true, icon = 'fas fa-store', title = Config.Text.Titel },
    }
    for i, a in ipairs(Config.Artikel) do
        elemente[#elemente + 1] = {
            icon = 'fas fa-basket-shopping',
            title = a.label,
            description = ('%s $ – Bar'):format(a.preis),
            value = { index = i, zahlart = 'money' },
        }
        elemente[#elemente + 1] = {
            icon = 'fas fa-credit-card',
            title = a.label,
            description = ('%s $ – Bankkarte'):format(a.preis),
            value = { index = i, zahlart = 'bank' },
        }
    end

    ESX.OpenContext('right', elemente, function(menu, element)
        if element.value then
            TriggerServerEvent('narco_kiosk:server:kaufen', element.value.index, element.value.zahlart)
        end
    end)
end

CreateThread(function()
    while true do
        local schlaf = 1000
        local dist = #(GetEntityCoords(PlayerPedId()) - Config.Ped.position)
        if dist < Config.Radius then
            schlaf = 0
            ESX.ShowHelpNotification(Config.Text.Hilfe)
            if IsControlJustReleased(0, 38) then
                shopOeffnen()
            end
        end
        Wait(schlaf)
    end
end)

AddEventHandler('onResourceStop', function(res)
    if res == GetCurrentResourceName() and ped and DoesEntityExist(ped) then
        DeleteEntity(ped)
    end
end)
```

DATEI: server.lua
```lua
local letzterKauf = {}

RegisterNetEvent('narco_kiosk:server:kaufen', function(index, zahlart)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- Artikel und Preis nur aus der Server-Config
    local artikel = Config.Artikel[tonumber(index) or 0]
    if not artikel then return end
    if zahlart ~= 'money' and zahlart ~= 'bank' then return end

    -- kurzer Schutz gegen Spam
    local jetzt = os.time()
    if letzterKauf[src] and jetzt - letzterKauf[src] < 1 then return end
    letzterKauf[src] = jetzt

    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Ped.position) > Config.Radius + 3.0 then return end

    local guthaben = zahlart == 'bank' and xPlayer.getAccount('bank').money or xPlayer.getMoney()
    if guthaben < artikel.preis then
        xPlayer.showNotification(Config.Text.Zuwenig)
        return
    end
    if not xPlayer.canCarryItem(artikel.item, 1) then
        xPlayer.showNotification(Config.Text.Voll)
        return
    end

    if zahlart == 'bank' then
        xPlayer.removeAccountMoney('bank', artikel.preis, 'Kiosk')
        -- TODO: Buchung zusätzlich in narco_bank anzeigen (Export in narco_bank nachsehen)
    else
        xPlayer.removeMoney(artikel.preis, 'Kiosk')
    end
    xPlayer.addInventoryItem(artikel.item, 1)
    xPlayer.showNotification(Config.Text.Gekauft:format(artikel.label, artikel.preis))
end)

AddEventHandler('playerDropped', function()
    letzterKauf[source] = nil
end)
```

ZUSAMMENFASSUNG: Ein Verkäufer-NPC mit Blip verkauft Artikel aus der Config; bezahlt wird bar oder per Bank, Preise und Prüfungen laufen auf dem Server.
