<#
  BlackFox Router — окно управления роутером на ПК.
  .\router_app.ps1            поднять хаб (если не запущен) и открыть окно «Роутер» как приложение
  .\router_app.ps1 -Shortcut  ещё и положить ярлык «BlackFox Router» на рабочий стол
  Нужна библиотека протокола роутера:  python -m pip install -r hub\requirements-router.txt
#>
param([switch]$Shortcut)

$Root = $PSScriptRoot
$Py = (Get-Command python -ErrorAction Stop).Source

& $Py -c "import tplinkrouterc6u" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Warning 'Нет библиотеки протокола роутера. Установите: python -m pip install -r hub\requirements-router.txt'
}

$running = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -like '*harness_hub.py*' }
if (-not $running) {
    & (Join-Path $Root 'start_hub.ps1')
}

# В адресе — билет на один вход, а не ключ владельца: адрес виден в списке процессов и остаётся в журнале браузера.
$url = & $Py (Join-Path $Root 'hub\harness_hub.py') --router-url --wait 20
if (-not $url) {
    # ярлык запускает скрипт без окна: без сообщения щелчок выглядел бы так, будто ничего не случилось
    $text = 'Хаб BlackFox не ответил, поэтому окно «Роутер» не открыто. Подождите минуту и попробуйте снова.'
    [void](New-Object -ComObject WScript.Shell).Popup($text, 30, 'BlackFox Router', 48)
    throw $text
}

# Edge или Chrome в режиме приложения: своё окно без вкладок и адресной строки.
$browser = $null
foreach ($exe in 'msedge.exe', 'chrome.exe') {
    $reg = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$exe" -ErrorAction SilentlyContinue
    if ($reg -and (Test-Path $reg.'(default)')) { $browser = $reg.'(default)'; break }
}
$profileDir = Join-Path $Root 'hub\data\router-window'
$bargs = @("--app=$url", "--user-data-dir=$profileDir", '--window-size=1100,820')

if ($Shortcut) {
    $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'BlackFox Router.lnk'
    $sh = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $sh.TargetPath = (Get-Command powershell.exe).Source
    $sh.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $sh.WorkingDirectory = $Root
    $sh.Description = 'BlackFox Router: управление роутером и запросы ИИ'
    $sh.Save()
    Write-Host "Ярлык: $lnk"
}

if ($browser) { Start-Process $browser -ArgumentList $bargs }
else { Start-Process $url }
