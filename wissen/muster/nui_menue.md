STICHWORTE: nui, html, ui, menü, menue, menu, oberfläche, tablet, fenster, anzeige, interface, panel, app, dashboard
## MUSTER: NUI-Menü – eigenes HTML-Fenster mit Daten vom Server (Narco-Design)

Ablauf: Taste/Befehl → Client holt Daten per Server-Callback → SendNUIMessage → HTML zeigt an →
Schließen per ESC oder Knopf → NUI-Callback → SetNuiFocus(false, false).
Im HTML immer textContent statt innerHTML für Daten (Schutz vor eingeschleustem HTML).

DATEI: fxmanifest.lua
```lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'narco_tablet'
description 'Persönliches Tablet mit Spielerdaten'
version '1.0.0'

shared_scripts {
    '@es_extended/imports.lua',
    'config.lua'
}

client_script 'client.lua'
server_script 'server.lua'

ui_page 'html/index.html'

files {
    'html/index.html',
    'html/style.css',
    'html/script.js'
}

dependency 'es_extended'
```

DATEI: config.lua
```lua
Config = {}

Config.Befehl = 'tablet'
Config.Taste = 'F7'
Config.Titel = 'Narco Nation'
```

DATEI: client.lua
```lua
local offen = false

local function oeffnen()
    if offen then return end
    ESX.TriggerServerCallback('narco_tablet:getDaten', function(daten)
        if not daten then return end
        offen = true
        SetNuiFocus(true, true)
        SendNUIMessage({ action = 'oeffnen', titel = Config.Titel, daten = daten })
    end)
end

local function schliessen()
    offen = false
    SetNuiFocus(false, false)
    SendNUIMessage({ action = 'schliessen' })
end

RegisterCommand(Config.Befehl, oeffnen, false)
RegisterKeyMapping(Config.Befehl, 'Tablet öffnen', 'keyboard', Config.Taste)

RegisterNUICallback('schliessen', function(_, cb)
    schliessen()
    cb('ok')
end)

AddEventHandler('onResourceStop', function(res)
    if res == GetCurrentResourceName() and offen then
        SetNuiFocus(false, false)
    end
end)
```

DATEI: server.lua
```lua
ESX.RegisterServerCallback('narco_tablet:getDaten', function(source, cb)
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return cb(nil) end

    local job = xPlayer.getJob()
    cb({
        name = xPlayer.getName(),
        job = ('%s – %s'):format(job.label, job.grade_label),
        bar = xPlayer.getMoney(),
        bank = xPlayer.getAccount('bank').money,
    })
end)
```

DATEI: html/index.html
```html
<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="UTF-8">
    <link rel="stylesheet" href="style.css">
</head>
<body>
    <div id="tablet" class="versteckt">
        <div class="kopf">
            <h1 id="titel">Narco Nation</h1>
            <button id="zu" type="button" aria-label="Schließen">✕</button>
        </div>
        <div class="zeile"><span>Name</span><b id="name"></b></div>
        <div class="zeile"><span>Job</span><b id="job"></b></div>
        <div class="zeile"><span>Bargeld</span><b id="bar"></b></div>
        <div class="zeile"><span>Bank</span><b id="bank"></b></div>
    </div>
    <script src="script.js"></script>
</body>
</html>
```

DATEI: html/style.css
```css
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Segoe UI', sans-serif; background: transparent; overflow: hidden; }
.versteckt { display: none !important; }
#tablet {
    position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
    width: 420px; padding: 24px; display: flex; flex-direction: column; gap: 12px;
    background: rgba(12, 8, 24, 0.95); color: #fff; border-radius: 10px;
    border-top: 3px solid #8b5cf6; box-shadow: 0 10px 40px rgba(0, 0, 0, 0.6);
}
.kopf { display: flex; justify-content: space-between; align-items: center; }
h1 { font-size: 20px; color: #c4b5fd; letter-spacing: 1px; }
#zu { background: none; border: 0; color: #aaa; font-size: 18px; cursor: pointer; }
#zu:hover { color: #fff; }
.zeile { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid rgba(139, 92, 246, 0.2); }
.zeile span { color: #a1a1aa; }
```

DATEI: html/script.js
```js
const tablet = document.getElementById('tablet');

function setze(id, wert) {
    document.getElementById(id).textContent = wert;
}

window.addEventListener('message', (event) => {
    const d = event.data;
    if (d.action === 'oeffnen') {
        setze('titel', d.titel);
        setze('name', d.daten.name);
        setze('job', d.daten.job);
        setze('bar', d.daten.bar.toLocaleString('de-DE') + ' $');
        setze('bank', d.daten.bank.toLocaleString('de-DE') + ' $');
        tablet.classList.remove('versteckt');
    } else if (d.action === 'schliessen') {
        tablet.classList.add('versteckt');
    }
});

function schliessen() {
    tablet.classList.add('versteckt');
    fetch(`https://${GetParentResourceName()}/schliessen`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({})
    });
}

document.getElementById('zu').addEventListener('click', schliessen);
document.addEventListener('keyup', (e) => { if (e.key === 'Escape') schliessen(); });
```

ZUSAMMENFASSUNG: Mit F7 oder /tablet öffnet sich ein Tablet im Narco-Design mit Name, Job, Bargeld und Bankguthaben; ESC oder ✕ schließt es.
