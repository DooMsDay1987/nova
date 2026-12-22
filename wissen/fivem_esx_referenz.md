# FiveM / ESX Legacy – Grundregeln

- Lua 5.4: im Manifest `lua54 'yes'`. `Wait(ms)` und `CreateThread(fn)` statt `Citizen.Wait` / `Citizen.CreateThread` (beides geht, kurz ist üblich).
- ESX Legacy laden: im Manifest `shared_script '@es_extended/imports.lua'` → danach ist `ESX` überall verfügbar.
  Alternativ in der Datei: `local ESX = exports['es_extended']:getSharedObject()`.
  NICHT verwenden (in ESX Legacy entfernt): `TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)`.
- Datenbank: oxmysql. Im Manifest `server_script '@oxmysql/lib/MySQL.lua'`. Immer Parameter `?` statt Strings zusammenzubauen.
- Event-Namen mit Resource-Präfix: `'narco_beispiel:server:kaufen'`, `'narco_beispiel:client:oeffnen'`.
- Dem Client nie vertrauen: Preise, Belohnungen, Mengen, Job- und Entfernungsprüfungen gehören auf den Server.
- Schleifen immer mit `Wait`; weit weg vom Ziel lange warten (z.B. 1000 ms), nur in der Nähe `Wait(0)`.

## fxmanifest.lua Vorlage

```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

description 'Beschreibung'
version '1.0.0'

shared_scripts {
    '@es_extended/imports.lua',
    'config.lua'
}

client_scripts {
    'client.lua'
}

server_scripts {
    '@oxmysql/lib/MySQL.lua',
    'server.lua'
}

-- nur wenn NUI benutzt wird:
-- ui_page 'html/index.html'
-- files { 'html/index.html', 'html/style.css', 'html/script.js' }

dependencies {
    'es_extended',
    'oxmysql'
}
```

## config.lua Muster

```lua
Config = {}

Config.Position = vector3(215.76, -810.12, 30.73)
Config.Heading = 160.0
Config.Preis = 500
Config.Job = 'police'          -- nil = für alle
Config.Blip = { sprite = 1, farbe = 3, groesse = 0.8, name = 'Beispiel' }
```

## Server: Spieler (xPlayer)

```lua
local xPlayer = ESX.GetPlayerFromId(source)
if not xPlayer then return end

xPlayer.identifier                       -- z.B. 'char1:abc...'
xPlayer.getName()
xPlayer.getGroup()                       -- 'user', 'admin' ...
xPlayer.getJob()                         -- { name, label, grade, grade_name, grade_label, grade_salary }
xPlayer.job.name

-- Bargeld
xPlayer.getMoney()
xPlayer.addMoney(100, 'Grund')
xPlayer.removeMoney(100, 'Grund')

-- Konten: 'money', 'bank', 'black_money'
xPlayer.getAccount('bank').money
xPlayer.addAccountMoney('bank', 100, 'Grund')
xPlayer.removeAccountMoney('black_money', 100, 'Grund')

-- Items
local item = xPlayer.getInventoryItem('bread')   -- item.count
xPlayer.canCarryItem('bread', 2)
xPlayer.addInventoryItem('bread', 2)
xPlayer.removeInventoryItem('bread', 1)

-- Waffen
xPlayer.addWeapon('WEAPON_PISTOL', 50)
xPlayer.hasWeapon('WEAPON_PISTOL')

xPlayer.showNotification('Text')
xPlayer.setJob('police', 0)
```

Alle Spieler: `ESX.GetExtendedPlayers()` oder gefiltert `ESX.GetExtendedPlayers('job', 'police')`.
Spieler über Identifier: `ESX.GetPlayerFromIdentifier(identifier)`.

## Server: Events, Callbacks, Befehle, Items

```lua
-- Event vom Client empfangen
RegisterNetEvent('narco_beispiel:server:kaufen', function(anzahl)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end
    anzahl = tonumber(anzahl)
    if not anzahl or anzahl < 1 or anzahl > 10 then return end

    -- Entfernung serverseitig prüfen (OneSync)
    local coords = GetEntityCoords(GetPlayerPed(src))
    if #(coords - Config.Position) > 5.0 then return end

    local preis = Config.Preis * anzahl
    if xPlayer.getMoney() < preis then
        xPlayer.showNotification('Du hast nicht genug Geld.')
        return
    end
    xPlayer.removeMoney(preis, 'Kauf')
    xPlayer.addInventoryItem('bread', anzahl)
end)

-- Server → Client
TriggerClientEvent('narco_beispiel:client:update', src, daten)   -- -1 = alle Spieler

-- Callback (Client fragt Daten an)
ESX.RegisterServerCallback('narco_beispiel:getDaten', function(source, cb, argument)
    local xPlayer = ESX.GetPlayerFromId(source)
    cb({ geld = xPlayer.getMoney() })
end)

-- Befehl mit Rechten
ESX.RegisterCommand('beispiel', 'admin', function(xPlayer, args, showError)
    args.ziel.showNotification('Hallo!')
end, false, { help = 'Beschreibung', arguments = {
    { name = 'ziel', help = 'Spieler-ID', type = 'player' }
}})

-- Einfacher Befehl ohne ESX
RegisterCommand('test', function(source, args, rawCommand) end, false)
```

## Benutzbares Item registrieren (ESX.RegisterUsableItem)

Nur serverseitig (server.lua). Das Item muss in der Datenbank-Tabelle `items` existieren. Beim Benutzen im Inventar
ruft ESX die Funktion mit der Server-ID des Spielers auf.

```lua
-- server.lua
ESX.RegisterUsableItem('bandage', function(source)
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return end
    xPlayer.removeInventoryItem('bandage', 1)
    TriggerClientEvent('narco_beispiel:client:heilen', source)
end)
```

```sql
INSERT INTO items (name, label, weight) VALUES ('bandage', 'Verband', 1);
```

## Client: ESX

```lua
-- Spielerdaten
local daten = ESX.GetPlayerData()        -- daten.job.name
RegisterNetEvent('esx:playerLoaded', function(xPlayer, isNew, skin)
    ESX.PlayerData = xPlayer
end)
RegisterNetEvent('esx:setJob', function(job)
    ESX.PlayerData.job = job
end)

-- Server-Callback aufrufen
ESX.TriggerServerCallback('narco_beispiel:getDaten', function(ergebnis)
    print(ergebnis.geld)
end, 'argument')

-- An den Server senden
TriggerServerEvent('narco_beispiel:server:kaufen', 2)

-- Benachrichtigungen
ESX.ShowNotification('Text')
ESX.ShowHelpNotification('Drücke ~INPUT_CONTEXT~ zum Kaufen')

-- Fahrzeug spawnen
ESX.Game.SpawnVehicle('adder', vector3(x, y, z), heading, function(fahrzeug)
    TaskWarpPedIntoVehicle(PlayerPedId(), fahrzeug, -1)
end)

local spieler, entfernung = ESX.Game.GetClosestPlayer()   -- spieler == -1 wenn keiner
```

Menüs: `ESX.OpenContext` (esx_context) oder ox_lib (`lib.registerContext`, `lib.showContext`, `lib.progressBar`, `lib.notify`) – nur benutzen, wenn die Resource auf dem Server vorhanden ist; ox_lib braucht `shared_script '@ox_lib/init.lua'`.

## Client: Marker und Interaktion (Schleife)

```lua
CreateThread(function()
    while true do
        local schlaf = 1000
        local coords = GetEntityCoords(PlayerPedId())
        local dist = #(coords - Config.Position)

        if dist < 20.0 then
            schlaf = 0
            DrawMarker(1, Config.Position.x, Config.Position.y, Config.Position.z - 1.0,
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.5, 1.5, 0.5,
                0, 150, 255, 120, false, false, 2, false, nil, nil, false)

            if dist < 1.5 then
                ESX.ShowHelpNotification('Drücke ~INPUT_CONTEXT~ zum Interagieren')
                if IsControlJustReleased(0, 38) then   -- 38 = E
                    TriggerServerEvent('narco_beispiel:server:kaufen', 1)
                end
            end
        end
        Wait(schlaf)
    end
end)
```

## Client: Blip

```lua
local blip = AddBlipForCoord(Config.Position.x, Config.Position.y, Config.Position.z)
SetBlipSprite(blip, Config.Blip.sprite)
SetBlipColour(blip, Config.Blip.farbe)
SetBlipScale(blip, Config.Blip.groesse)
SetBlipAsShortRange(blip, true)
BeginTextCommandSetBlipName('STRING')
AddTextComponentSubstringPlayerName(Config.Blip.name)
EndTextCommandSetBlipName(blip)
```

## Client: NPC (Ped) spawnen

```lua
local modell = joaat('s_m_m_security_01')   -- oder GetHashKey('...') / `s_m_m_security_01`
RequestModel(modell)
while not HasModelLoaded(modell) do Wait(10) end

local ped = CreatePed(4, modell, Config.Position.x, Config.Position.y, Config.Position.z - 1.0, Config.Heading, false, true)
FreezeEntityPosition(ped, true)
SetEntityInvincible(ped, true)
SetBlockingOfNonTemporaryEvents(ped, true)
TaskStartScenarioInPlace(ped, 'WORLD_HUMAN_CLIPBOARD', 0, true)
SetModelAsNoLongerNeeded(modell)
```

## Client: Animationen

```lua
local dict = 'mp_common'
RequestAnimDict(dict)
while not HasAnimDictLoaded(dict) do Wait(10) end
TaskPlayAnim(PlayerPedId(), dict, 'givetake1_a', 8.0, -8.0, 2000, 49, 0, false, false, false)
-- Flags: 0 normal, 1 Schleife, 48/49 nur Oberkörper + bewegbar
ClearPedTasks(PlayerPedId())
RemoveAnimDict(dict)
```

## Häufige Natives (Client)

```lua
PlayerPedId()
GetEntityCoords(entity)                          -- vector3
SetEntityCoords(entity, x, y, z, false, false, false, false)
GetEntityHeading(entity) / SetEntityHeading(entity, heading)
GetVehiclePedIsIn(ped, false)                    -- 0 wenn kein Fahrzeug
IsPedInAnyVehicle(ped, false)
GetEntityHealth(ped) / SetEntityHealth(ped, 200)
SetEntityHealth(ped, GetEntityMaxHealth(ped))     -- heilen (volles Leben)
SetEntityInvincible(ped, true)                   -- unverwundbar / Godmode (false = wieder verwundbar)
SetPlayerInvincible(PlayerId(), true)            -- Spieler unverwundbar (Player-ID statt Ped)
SetPedArmour(ped, 100) / GetPedArmour(ped)
DeleteEntity(entity) / DoesEntityExist(entity)
IsControlJustReleased(0, 38)                     -- 38 = E, 47 = G, 74 = H, 246 = Y/Z
DisableControlAction(0, 24, true)                -- 24 = Angriff
SetNuiFocus(true, true)
SendNUIMessage({ action = 'oeffnen', daten = daten })
RegisterNUICallback('schliessen', function(data, cb)
    SetNuiFocus(false, false)
    cb('ok')
end)
GetPlayerServerId(PlayerId())                    -- eigene Server-ID
NetworkGetNetworkIdFromEntity(entity) / NetworkGetEntityFromNetworkId(netId)
```

## Fahrzeug abschließen und aufschließen (Natives)

Die Native zum Abschließen heißt `SetVehicleDoorsLocked(fahrzeug, 2)`, zum Aufschließen `SetVehicleDoorsLocked(fahrzeug, 1)`. Den aktuellen Zustand liefert `GetVehicleDoorLockStatus(fahrzeug)`.

```lua
-- Client: Fahrzeug des Spielers (true = auch das zuletzt benutzte)
local veh = GetVehiclePedIsIn(PlayerPedId(), true)
local status = GetVehicleDoorLockStatus(veh)    -- 1 = offen, 2 = abgeschlossen
if status == 2 then
    SetVehicleDoorsLocked(veh, 1)               -- aufschließen
else
    SetVehicleDoorsLocked(veh, 2)               -- abschließen
end
SetVehicleDoorsLockedForAllPlayers(veh, true)   -- für alle Spieler sperren
-- Server (OneSync): SetVehicleDoorsLocked(veh, 2) gibt es auch serverseitig
```

## Häufige Natives (Server)

```lua
GetPlayerPed(src)                                -- Ped eines Spielers (OneSync)
GetEntityCoords(GetPlayerPed(src))
GetPlayerName(src)
GetPlayers()                                     -- Liste der Server-IDs (Strings)
DropPlayer(src, 'Grund')
GetPlayerIdentifierByType(src, 'license')
```

## NUI (HTML) Muster

```js
// html/script.js
window.addEventListener('message', (e) => {
  if (e.data.action === 'oeffnen') document.body.style.display = 'block';
});
function schliessen() {
  document.body.style.display = 'none';
  fetch(`https://${GetParentResourceName()}/schliessen`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({})
  });
}
document.addEventListener('keyup', (e) => { if (e.key === 'Escape') schliessen(); });
```

## Datenbank (oxmysql)

```lua
-- synchron in Threads/Events (await)
local zeilen = MySQL.query.await('SELECT * FROM users WHERE identifier = ?', { xPlayer.identifier })
local zeile  = MySQL.single.await('SELECT money FROM users WHERE identifier = ? LIMIT 1', { id })
local wert   = MySQL.scalar.await('SELECT COUNT(*) FROM owned_vehicles WHERE owner = ?', { id })
local neueId = MySQL.insert.await('INSERT INTO narco_log (identifier, aktion) VALUES (?, ?)', { id, 'kauf' })
local anzahl = MySQL.update.await('UPDATE users SET job = ? WHERE identifier = ?', { 'police', id })

-- asynchron mit Callback
MySQL.query('SELECT * FROM items', {}, function(ergebnis) end)
```

Tabellen in `sql/install.sql` anlegen:

```sql
CREATE TABLE IF NOT EXISTS `narco_beispiel` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `identifier` VARCHAR(60) NOT NULL,
  `wert` INT NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`)
);
```

## Objekte (Props) spawnen und aufheben

Props, die man aufsammeln kann, spawnt der Client lokal (nur für sich sichtbar). Der Server merkt sich pro Spieler
und Punkt, wann zuletzt gesammelt wurde, und prüft Entfernung und Cooldown.

```lua
-- config.lua
Config.Prop = 'prop_paper_bag_small'   -- Prop-Name anpassen (z.B. aus der Plebmasters Forge)
Config.Respawn = 60                    -- Sekunden, bis ein Punkt wieder etwas hat

-- client.lua
local objekte = {}                     -- [index] = entity

local function spawnObjekt(i)
    local p = Config.Punkte[i]
    local modell = joaat(Config.Prop)
    RequestModel(modell)
    while not HasModelLoaded(modell) do Wait(10) end
    local obj = CreateObject(modell, p.x, p.y, p.z, false, false, false)   -- false = nur lokal
    PlaceObjectOnGroundProperly(obj)
    FreezeEntityPosition(obj, true)
    SetModelAsNoLongerNeeded(modell)
    objekte[i] = obj
end

-- beim Aufheben
local function aufheben(i)
    if objekte[i] and DoesEntityExist(objekte[i]) then
        DeleteObject(objekte[i])
    end
    objekte[i] = nil
    TriggerServerEvent('narco_beispiel:server:aufheben', i)   -- nur den Index senden, Server prüft
    SetTimeout(Config.Respawn * 1000, function() spawnObjekt(i) end)
end

-- beim Stoppen der Resource aufräumen
AddEventHandler('onResourceStop', function(res)
    if res ~= GetCurrentResourceName() then return end
    for _, obj in pairs(objekte) do
        if DoesEntityExist(obj) then DeleteObject(obj) end
    end
end)

-- server.lua
local gesammelt = {}                   -- [src] = { [index] = os.time() }

RegisterNetEvent('narco_beispiel:server:aufheben', function(i)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local punkt = Config.Punkte[tonumber(i) or 0]
    if not xPlayer or not punkt then return end

    gesammelt[src] = gesammelt[src] or {}
    local jetzt = os.time()
    if gesammelt[src][i] and jetzt - gesammelt[src][i] < Config.Respawn then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - punkt) > 3.0 then return end
    if not xPlayer.canCarryItem(Config.Item, 1) then return end

    gesammelt[src][i] = jetzt
    xPlayer.addInventoryItem(Config.Item, 1)
end)

AddEventHandler('playerDropped', function() gesammelt[source] = nil end)
```

## ox_lib: Callbacks (lib.callback) im Vergleich zu ESX-Callbacks

Beide holen Daten zwischen Client und Server. ESX-Callbacks gehören zu es_extended und arbeiten nur mit
Rückruf-Funktion. lib.callback gehört zu ox_lib (braucht `shared_script '@ox_lib/init.lua'`), kann mit
`await` wie eine normale Funktion warten, geht auch vom Server zum Client und hat eine eingebaute Sperre
gegen Spam (zweiter Parameter `delay` in ms, `false` = keine).

```lua
-- SERVER: registrieren – der Rückgabewert geht an den Client
lib.callback.register('narco_beispiel:getGeld', function(source, argument)
    local xPlayer = ESX.GetPlayerFromId(source)
    return xPlayer and xPlayer.getMoney() or 0
end)

-- CLIENT: warten, bis die Antwort da ist (nur innerhalb eines Threads/Events)
local geld = lib.callback.await('narco_beispiel:getGeld', false, 'argument')

-- CLIENT: asynchron mit Rückruf
lib.callback('narco_beispiel:getGeld', false, function(geld)
    print(geld)
end, 'argument')

-- SERVER → CLIENT: Client registriert, Server fragt einen Spieler
lib.callback.register('narco_beispiel:getPosition', function() return GetEntityCoords(PlayerPedId()) end) -- client
local pos = lib.callback.await('narco_beispiel:getPosition', spielerId)                                     -- server
```

Gleiches mit ESX: Server `ESX.RegisterServerCallback(name, function(source, cb, ...) cb(wert) end)`,
Client `ESX.TriggerServerCallback(name, function(wert) end, ...)`.

## Geld und Konten (xPlayer, serverseitig)

```lua
local xPlayer = ESX.GetPlayerFromId(source)
local bar   = xPlayer.getMoney()                      -- Bargeld (Konto 'money')
local bank  = xPlayer.getAccount('bank').money
local black = xPlayer.getAccount('black_money').money
xPlayer.addMoney(100, 'Grund')        xPlayer.removeMoney(100, 'Grund')
xPlayer.addAccountMoney('bank', 500, 'Grund')   xPlayer.removeAccountMoney('bank', 500, 'Grund')
```

## Häufige Fehler und ihre Ursache

- `attempt to index a nil value (field 'PlayerData')` oder `(field 'job')`: Der Client greift auf
  `ESX.PlayerData` zu, bevor der Spieler geladen ist (oder `ESX` ist nicht importiert). Lösung:
  `'@es_extended/imports.lua'` in `shared_scripts`, Daten erst nach `esx:playerLoaded` benutzen bzw. vorher
  warten: `while not ESX.IsPlayerLoaded() do Wait(200) end`, und `ESX.PlayerData` dort setzen.
- `attempt to index a nil value (local 'xPlayer')`: `ESX.GetPlayerFromId(source)` lieferte nil (Spieler weg
  oder falsche ID) – immer `if not xPlayer then return end` prüfen.
- `No such export ... in resource ox_lib`/`lib is nil`: `@ox_lib/init.lua` fehlt im Manifest oder ox_lib
  startet nach der Resource (in server.cfg vorher `ensure ox_lib`).
- `attempt to call a nil value (field 'RegisterUsableItem')`: Script läuft clientseitig – Items werden nur
  auf dem Server registriert.
- `attempt to call a nil value (field 'GetPlayerFromId')` (oder `'RegisterCommand'`, `'RegisterUsableItem'`): Das
  `ESX`-Objekt ist leer – meist fehlt `'@es_extended/imports.lua'` in `shared_scripts`, es_extended startet nach der
  Resource (in server.cfg `ensure es_extended` vorher), oder die Funktion wird im **Client** aufgerufen
  (`GetPlayerFromId` gibt es nur auf dem Server).
- Veraltet: `TriggerEvent('esx:getSharedObject', ...)` gibt es in ESX Legacy nicht mehr – stattdessen
  `'@es_extended/imports.lua'`.

## NUI öffnen und schließen (Maus-Fokus)

Eine NUI (HTML-Menü) öffnet man im **Client**: Fokus setzen und eine Nachricht an die Seite schicken.
`SetNuiFocus(hatFokus, hatMaus)` – das zweite `true` zeigt den Mauszeiger. Ohne `files`-Eintrag im fxmanifest lädt die Seite nicht.

```lua
-- client.lua
RegisterCommand('meinmenu', function()
    SetNuiFocus(true, true)                                  -- Tastatur + Maus ans Menü
    SendNUIMessage({ action = 'oeffnen', daten = { name = 'Test' } })
end, false)

RegisterNUICallback('schliessen', function(data, cb)        -- vom HTML per fetch aufgerufen
    SetNuiFocus(false, false)
    cb('ok')
end)
```

```lua
-- fxmanifest.lua
ui_page 'html/index.html'
files { 'html/index.html', 'html/style.css', 'html/script.js' }
```

Im HTML reagiert `window.addEventListener('message', …)` auf `action`. Zum Schließen schickt die Seite per `fetch`
einen POST an `https://<resource-name>/schliessen` (Name über `GetParentResourceName()`), siehe „NUI (HTML) Muster“.

## Fahrzeug serverseitig spawnen (OneSync)

Mit OneSync kann der Server Fahrzeuge selbst erzeugen – sicherer als ein Client-Event, weil der Client es nicht
fälschen kann.

```lua
-- server.lua
local function fahrzeugSpawnen(src, modell, coords, heading)
    local veh = CreateVehicleServerSetter(joaat(modell), 'automobile', coords.x, coords.y, coords.z, heading)
    while not DoesEntityExist(veh) do Wait(0) end
    SetPedIntoVehicle(GetPlayerPed(src), veh, -1)            -- Spieler auf den Fahrersitz
    return NetworkGetNetworkIdFromEntity(veh)                -- Netz-ID, falls der Client damit weiterarbeiten soll
end

ESX.RegisterCommand('auto', 'admin', function(xPlayer, args, showError)
    local ped = GetPlayerPed(xPlayer.source)
    fahrzeugSpawnen(xPlayer.source, args.modell or 'adder', GetEntityCoords(ped), GetEntityHeading(ped))
end, false, { help = 'Fahrzeug spawnen', arguments = { { name = 'modell', help = 'Modellname', type = 'string' } } })
```

Typ für `CreateVehicleServerSetter`: 'automobile', 'bike', 'boat', 'heli', 'plane', 'trailer', 'train'.
Clientseitig gibt es `ESX.Game.SpawnVehicle(modell, coords, heading, function(fahrzeug) … end)`.

## Befehl nur für Admins (ESX)

```lua
-- server.lua – ESX prüft die Gruppe selbst ('admin', 'superadmin' …)
ESX.RegisterCommand('heilen', 'admin', function(xPlayer, args, showError)
    args.ziel.triggerEvent('esx_basicneeds:healPlayer')
    xPlayer.showNotification('Spieler geheilt.')
end, false, { help = 'Spieler heilen', arguments = { { name = 'ziel', help = 'Spieler-ID', type = 'player' } } })
```

Ohne ESX-Helfer: `RegisterCommand` und darin `if xPlayer.getGroup() ~= 'admin' then return end`.
Die Gruppe steht in der Tabelle `users` (Spalte `group`) und wird z.B. mit `/setgroup ID admin` gesetzt.

## Script-Arten im fxmanifest: client_script, server_script, shared_script

- `client_script(s)` läuft nur im Spiel des Spielers: Natives für Ped, Fahrzeug, Kamera, NUI, Marker, Tasten.
- `server_script(s)` läuft nur auf dem Server: Datenbank (oxmysql), xPlayer/Geld, Rechte, Speichern.
- `shared_script(s)` wird auf **beiden** Seiten geladen – für `Config`, Übersetzungen und kleine Hilfsfunktionen.
  Im Code unterscheidet `IsDuplicityVersion()` (true = Server), auf welcher Seite er gerade läuft.
- Imports wie `'@es_extended/imports.lua'` und `'@ox_lib/init.lua'` gehören in `shared_scripts`.

## Benachrichtigungen

```lua
-- ESX
xPlayer.showNotification('Gespeichert')                       -- server
ESX.ShowNotification('Gespeichert')                           -- client
-- ox_lib (braucht '@ox_lib/init.lua')
lib.notify({ title = 'Garage', description = 'Fahrzeug eingeparkt', type = 'success' })            -- client
TriggerClientEvent('ox_lib:notify', source, { title = 'Garage', description = 'Eingeparkt', type = 'success' })  -- server
```
`type`: 'inform', 'success', 'warning', 'error'.
