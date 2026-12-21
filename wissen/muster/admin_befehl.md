STICHWORTE: befehl, command, admin, adminbefehl, geben, give, teamler, support, log, logging, datenbank, sql, protokoll, rechte, gruppe
## MUSTER: Admin-Befehl mit Datenbank-Log – /giveitem <id> <item> <menge>

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_adminitems'
description 'Admin-Befehl zum Geben von Items mit Protokoll'
version '1.0.0'

shared_script '@es_extended/imports.lua'

server_scripts {
    '@oxmysql/lib/MySQL.lua',
    'config.lua',
    'server.lua'
}

dependencies {
    'es_extended',
    'oxmysql'
}
```

DATEI: config.lua
```lua
Config = {}

Config.Gruppe = 'admin'          -- wer den Befehl benutzen darf
Config.MaxMenge = 100
```

DATEI: server.lua
```lua
ESX.RegisterCommand('giveitem', Config.Gruppe, function(xPlayer, args, showError)
    local ziel = args.ziel
    local item = args.item
    local menge = args.menge

    if menge < 1 or menge > Config.MaxMenge then
        return showError(('Menge muss zwischen 1 und %d liegen.'):format(Config.MaxMenge))
    end
    if not ziel.canCarryItem(item, menge) then
        return showError('Der Spieler kann das nicht tragen (oder das Item existiert nicht).')
    end

    ziel.addInventoryItem(item, menge)
    ziel.showNotification(('Ein Teammitglied hat dir %dx %s gegeben.'):format(menge, item))

    local admin = xPlayer and xPlayer.identifier or 'konsole'
    MySQL.insert('INSERT INTO narco_adminlog (admin, ziel, aktion) VALUES (?, ?, ?)', {
        admin, ziel.identifier, ('giveitem %s %d'):format(item, menge)
    })
end, true, {
    help = 'Gibt einem Spieler ein Item',
    validate = true,
    arguments = {
        { name = 'ziel',  help = 'Spieler-ID', type = 'player' },
        { name = 'item',  help = 'Item-Name',  type = 'string' },
        { name = 'menge', help = 'Anzahl',     type = 'number' },
    }
})
```

DATEI: sql/install.sql
```sql
CREATE TABLE IF NOT EXISTS `narco_adminlog` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `admin` VARCHAR(60) NOT NULL,
  `ziel` VARCHAR(60) NOT NULL,
  `aktion` VARCHAR(255) NOT NULL,
  `zeit` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
);
```

ZUSAMMENFASSUNG: Admins geben mit /giveitem <id> <item> <menge> Items; jede Aktion wird in der Tabelle narco_adminlog gespeichert.
