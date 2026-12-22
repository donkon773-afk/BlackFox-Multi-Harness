<#
  BlackFox Multi-Harness: запуск хаба на ПК.
  .\start_hub.ps1              запустить в фоне (лог hub\data\hub.log)
  .\start_hub.ps1 -Stop        остановить
  .\start_hub.ps1 -Console     запустить в этом окне (видно вывод)
  .\start_hub.ps1 -Autostart   ярлык в автозагрузке пользователя
  .\start_hub.ps1 -Pair        отправить адрес и токен на телефоны, подключённые к adb
  .\start_hub.ps1 -Install     собрать APK и установить на подключённые к adb телефоны
  .\start_hub.ps1 -AdbPair 192.168.0.50:37123 -Code 123456
                               один раз: сопряжение с телефоном по «Отладке по Wi-Fi» (Android 11+; порт и код
                               на экране «Сопряжение устройства с кодом»)
  .\start_hub.ps1 -AdbConnect 192.168.0.50:41234
                               подключиться к телефону по Wi-Fi (порт с главного экрана «Отладки по Wi-Fi») и
                               отправить ему адрес и токен ЭТОГО компьютера: он появится в списке устройств
                               приложения. Запускайте на каждом компьютере (ПК, ноутбук), который нужен телефону.
#>
param([switch]$Stop, [switch]$Console, [switch]$Autostart, [switch]$Pair, [switch]$Install,
      [string]$AdbPair, [string]$Code, [string]$AdbConnect)

$Root = $PSScriptRoot
$Hub  = Join-Path $Root 'hub'
$Data = Join-Path $Hub 'data'
New-Item -ItemType Directory -Force $Data | Out-Null

# В PATH первым может стоять нерабочий adb.exe (копия в System32 без своих DLL):
# берём первый, который действительно запускает сервер.
function Find-Adb {
    $all = @(Get-Command adb.exe -All -ErrorAction SilentlyContinue | ForEach-Object Source)
    $all = @($all | Where-Object { $_ -notlike "$env:windir\*" }) + @($all | Where-Object { $_ -like "$env:windir\*" })
    if ($all) { return $all[0] }
    throw 'adb не найден: установите Android Platform Tools.'
}

function Get-HubProcess {
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
        Where-Object { $_.CommandLine -like '*harness_hub.py*' }
}

if ($Stop) {
    $p = Get-HubProcess
    if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; 'Хаб остановлен.' } else { 'Хаб не запущен.' }
    return
}

if ($Autostart) {
    $startup = [Environment]::GetFolderPath('Startup')
    $lnk = Join-Path $startup 'BlackFox Multi-Harness.lnk'
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk)
    $s.TargetPath = 'powershell.exe'
    $s.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $s.WorkingDirectory = $Root
    $s.Save()
    "Ярлык автозагрузки: $lnk"
    return
}

if ($AdbPair) {
    if (-not $Code) { throw 'Для -AdbPair нужен -Code (шестизначный код с экрана телефона).' }
    & (Find-Adb) pair $AdbPair $Code
    if (-not $AdbConnect) { return }
}

if ($AdbConnect) {
    & (Find-Adb) connect $AdbConnect
    $Pair = $true
}

if ($Install) {
    Push-Location (Join-Path $Root 'android')
    & .\gradlew.bat assembleDebug -q
    Pop-Location
    $apk = Join-Path $Root 'android\app\build\outputs\apk\debug\app-debug.apk'
    $adb = Find-Adb
    $devices = (& $adb devices) -split "`n" | Select-Object -Skip 1 | Where-Object { $_ -match '\tdevice' } | ForEach-Object { ($_ -split "`t")[0] }
    foreach ($d in $devices) { "== $d"; & $adb -s $d install -r $apk }
    $Pair = $true
}

$wait = 0
if (-not $Console -and -not (Get-HubProcess)) {
    $py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
    if (-not $py) { $py = (Get-Command python.exe).Source }
    Start-Process -FilePath $py -ArgumentList "`"$Hub\harness_hub.py`"" -WorkingDirectory $Hub -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Data 'hub.log') -RedirectStandardError (Join-Path $Data 'hub.err.log')
    $wait = 20  # новый хаб при первом запуске создаёт ключ владельца: без него сопряжение было бы неполным
}

if ($Console) {
    & python (Join-Path $Hub 'harness_hub.py')
    return
}

$info = & python (Join-Path $Hub 'harness_hub.py') --print-pair --wait $wait | ConvertFrom-Json
"BlackFox Multi-Harness запущен."
$info.urls | ForEach-Object { "  $_" }

if ($Pair) {
    # Домашний адрес первым, остальные (например, Tailscale) — запасные.
    $urls = @($info.urls | Where-Object { $_ -like 'http://192.168.*' }) + @($info.urls | Where-Object { $_ -notlike 'http://192.168.*' })
    $name = [uri]::EscapeDataString($(if ($info.name) { $info.name } else { $env:COMPUTERNAME }))
    $adb = Find-Adb
    $devices = (& $adb devices) -split "`n" | Select-Object -Skip 1 | Where-Object { $_ -match '\tdevice' } | ForEach-Object { ($_ -split "`t")[0] }
    foreach ($d in $devices) {
        # Телефон может быть не в домашней сети: отправляем первый адрес, который отвечает с него самого.
        $url = $urls | Where-Object {
            $u = [uri]$_
            (& $adb -s $d shell "nc -z -w 3 $($u.Host) $($u.Port) 2>/dev/null && echo OK") -match 'OK'
        } | Select-Object -First 1
        if (-not $url) { $url = $urls[0]; "Телефон $d сейчас не видит хаб ни по одному адресу, отправляю $url" }
        $link = "bfharness://pair?url=$url&token=$($info.token)&name=$name"
        & $adb -s $d shell am start -a android.intent.action.VIEW -d "'$link'" ai.blackfox.harness | Out-Null
        "Сопряжение отправлено: $d, адрес $url"
    }
    if (-not $info.owner) {
        'Передан только общий токен: работающий хаб не знает ключа владельца. С телефона нельзя будет разрешать запуск'
        'программ и изменения роутера. Перезапустите хаб (-Stop, затем без параметров) и повторите -Pair.'
    }
    if (-not $devices) { 'Нет телефонов в adb: включите «Отладку по Wi-Fi» и используйте -AdbConnect <IP:порт>.' }
}
