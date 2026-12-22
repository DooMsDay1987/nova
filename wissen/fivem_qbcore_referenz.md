# QBCore – Grundfunktionen (qb-core, NICHT ESX)

QBCore ist ein anderes Framework als ESX. Ein Script nutzt entweder ESX (xPlayer) oder QBCore (Player) –
beides nie mischen. Die Funktionen unten gelten nur für QBCore.

```lua
-- Am Anfang jeder Datei (client und server)
local QBCore = exports['qb-core']:GetCoreObject()
```

## QBCore: Spieler, Geld, Job (serverseitig)

```lua
local Player = QBCore.Functions.GetPlayer(source)
if not Player then return end

Player.Functions.AddMoney('cash', 500, 'grund')        -- Konten: 'cash', 'bank', 'crypto'
Player.Functions.RemoveMoney('bank', 100, 'grund')
local bar = Player.Functions.GetMoney('cash')

local job = Player.PlayerData.job.name                  -- z.B. 'police'
local rang = Player.PlayerData.job.grade.level
local id = Player.PlayerData.citizenid
```

## QBCore: Items und benutzbare Items (QBCore.Functions.CreateUseableItem)

Items stehen in `qb-core/shared/items.lua` (QBCore.Shared.Items) – nicht in einer Datenbank-Tabelle.
Benutzbar macht man ein Item serverseitig mit `QBCore.Functions.CreateUseableItem` (Schreibweise „Useable“).

```lua
-- server.lua
QBCore.Functions.CreateUseableItem('bandage', function(source, item)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    if Player.Functions.RemoveItem(item.name, 1, item.slot) then
        TriggerClientEvent('beispiel:client:heilen', source)
    end
end)

Player.Functions.AddItem('bandage', 1)
local vorhanden = Player.Functions.GetItemByName('bandage')
```

## QBCore: Befehle, Callbacks, Benachrichtigungen

```lua
-- server: Befehl (letzter Parameter = benötigte Berechtigung, z.B. 'admin')
QBCore.Commands.Add('heal', 'Spieler heilen', {}, false, function(source, args)
    TriggerClientEvent('beispiel:client:heilen', source)
end, 'admin')

-- server: Callback
QBCore.Functions.CreateCallback('beispiel:geld', function(source, cb)
    local Player = QBCore.Functions.GetPlayer(source)
    cb(Player and Player.Functions.GetMoney('cash') or 0)
end)

-- client: Callback abfragen
QBCore.Functions.TriggerCallback('beispiel:geld', function(bar)
    print(bar)
end)

-- Benachrichtigung
QBCore.Functions.Notify('Gespeichert', 'success', 5000)                -- client
TriggerClientEvent('QBCore:Notify', source, 'Kein Geld', 'error')     -- server

-- client: eigene Spielerdaten
local daten = QBCore.Functions.GetPlayerData()
RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function() end)
```
