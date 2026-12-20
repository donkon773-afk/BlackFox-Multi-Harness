<#
  Изучение приложения управления роутером на телефоне (TP-Link Tether и др.) через отладку по adb.
  Только чтение: ничего не ставит на телефон и не меняет в нём.

  .\tools\tether_probe.ps1                      все телефоны из adb devices
  .\tools\tether_probe.ps1 -Serial 192.168.0.50:41234
  .\tools\tether_probe.ps1 -Package com.tplink.tether -Logcat 60   ещё 60 с журнала приложения, пока вы им пользуетесь

  Итог в research\tether\<телефон>\<версия>\ : APK (base + split), dumpsys, report.md (формы API, протоколы,
  облачные адреса). Папка research\ не попадает в git: это чужой код, держим его только у себя.
#>
param([string]$Serial, [string]$Package, [int]$Logcat = 0)

$Root = Split-Path $PSScriptRoot -Parent
$all = @(Get-Command adb.exe -All -ErrorAction SilentlyContinue | ForEach-Object Source)
$adb = @($all | Where-Object { $_ -notlike "$env:windir\*" }) + @($all | Where-Object { $_ -like "$env:windir\*" }) | Select-Object -First 1
if (-not $adb) { throw 'adb не найден: установите Android Platform Tools.' }

$serials = if ($Serial) { @($Serial) } else {
    & $adb devices | Select-String '\tdevice$' | ForEach-Object { ($_ -split "`t")[0] }
}
if (-not $serials) { throw 'Нет телефонов в adb devices. Подключите по USB или: .\start_hub.ps1 -AdbConnect <IP:порт>' }

foreach ($s in $serials) {
    $model = (& $adb -s $s shell getprop ro.product.model).Trim()
    Write-Host "== $s ($model)"
    $pkgs = if ($Package) { @($Package) } else {
        & $adb -s $s shell pm list packages | ForEach-Object { $_ -replace '^package:', '' } |
            Where-Object { $_ -match 'tether|tplink|deco|aginet|tapo' }
    }
    if (-not $pkgs) { Write-Warning "  приложений TP-Link не найдено"; continue }
    foreach ($p in $pkgs) {
        $info = & $adb -s $s shell dumpsys package $p
        $ver = (($info | Select-String 'versionName=([^\s]+)' | Select-Object -First 1).Matches.Groups[1].Value)
        if (-not $ver) { $ver = 'unknown' }
        $dir = Join-Path $Root "research\tether\$($model -replace '[^\w\-]','_')\$p-$ver"
        New-Item -ItemType Directory -Force $dir | Out-Null
        $info | Set-Content -Encoding utf8 (Join-Path $dir 'dumpsys.txt')
        $paths = & $adb -s $s shell pm path $p | ForEach-Object { $_ -replace '^package:', '' }
        foreach ($ap in $paths) {
            $name = Split-Path $ap -Leaf
            & $adb -s $s pull $ap (Join-Path $dir $name) | Out-Null
        }
        Write-Host "  $p $ver -> $dir ($($paths.Count) apk)"
        & python -I (Join-Path $PSScriptRoot 'apk_scan.py') $dir
        if ($Logcat -gt 0) {
            $appPid = (& $adb -s $s shell pidof $p).Trim()
            if ($appPid) {
                Write-Host "  журнал $Logcat с: пользуйтесь приложением на телефоне…"
                $job = Start-Job { param($a, $s, $id) & $a -s $s logcat --pid=$id } -ArgumentList $adb, $s, $appPid
                Start-Sleep -Seconds $Logcat
                Stop-Job $job; Receive-Job $job | Set-Content -Encoding utf8 (Join-Path $dir 'logcat.txt'); Remove-Job $job
            } else { Write-Warning "  $p не запущено: откройте его на телефоне и повторите с -Logcat" }
        }
    }
}
