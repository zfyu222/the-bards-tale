param([ValidateSet('install','uninstall')][string]$Action,[switch]$NoLaunch,[string]$ManifestPath='PATCH_MANIFEST.json')
$ErrorActionPreference='Stop'
try {
    $root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    function Within([string]$base,[string]$relative) {
        if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[/\\])\.\.([/\\]|$)|:') { throw '无效文件路径。' }
        $p=[IO.Path]::GetFullPath((Join-Path $base $relative))
        if (!$p.StartsWith($base.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw '无效文件路径。' }
        return $p
    }
    function Digest($p) {
        if(Test-Path -LiteralPath $p -PathType Leaf) {
            $stream=[IO.File]::OpenRead($p);$algorithm=[Security.Cryptography.SHA256]::Create()
            try { return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant() }
            finally { $stream.Dispose();$algorithm.Dispose() }
        };return $null
    }
    function PublishFile($temporary,$target) {
        if ([IO.File]::Exists($target)) { [IO.File]::Replace($temporary,$target,[NullString]::Value) }
        else { [IO.File]::Move($temporary,$target) }
    }
    function SaveState($value) {
        $temporary=Within $stateDir 'state.tmp'
        $value|ConvertTo-Json -Depth 12|Set-Content -LiteralPath $temporary -Encoding UTF8
        PublishFile $temporary $statePath
    }
    function CopyChecked($source,$target,$hash) {
        $null=New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target)
        if ((Digest $target) -eq $hash) { return }
        $temporary=Join-Path (Split-Path -Parent $target) ([IO.Path]::GetRandomFileName())
        try {
            Copy-Item -LiteralPath $source -Destination $temporary
            if ((Digest $temporary) -ne $hash) { throw '文件写入失败。' }
            PublishFile $temporary $target
        } finally { if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) } }
    }
    $config=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'config.json') -Raw -Encoding UTF8|ConvertFrom-Json
    $exeHash = Digest (Within $root $config.exe)
    $edition = $null
    $steamAppId = $config.steam_app_id
    $strictOriginals = $config.strict_original_hashes
    $knownLegacy = $config.legacy
    if (!$exeHash -or $exeHash -ne $config.exe_sha256) {
        $editions = @($config.editions | Where-Object { $_.exe_sha256 -eq $exeHash -and $exeHash })
        if ($editions.Count -ne 1) { throw '请将补丁解压到受支持版本的游戏目录。' }
        $edition = $editions[0]
        $steamAppId = $edition.steam_app_id
        $strictOriginals = $true
        $knownLegacy = $edition.legacy
    }
    if (@(Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($config.exe)) -ErrorAction SilentlyContinue).Count) { throw '请先退出游戏，再运行脚本。' }
    $stateDir=Within $root '.zfy-localization';$statePath=Within $stateDir 'state.json'
    $null=New-Item -ItemType Directory -Force -Path $stateDir
    $lock=[IO.File]::Open((Within $stateDir 'operation.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::Write,[IO.FileShare]::None)
    $state=$null;if(Test-Path -LiteralPath $statePath) { $state=Get-Content -LiteralPath $statePath -Raw -Encoding UTF8|ConvertFrom-Json }
    $manifest=Get-Content -LiteralPath (Within $root $ManifestPath) -Raw -Encoding UTF8|ConvertFrom-Json
    $legacyHashes=@{};foreach($known in $knownLegacy) { $legacyHashes[($known.path+'|'+$known.sha256)]=$true }
    $originalPaths=@{};foreach($known in $config.originals) { $originalPaths[$known.path]=$known.sha256 }
    if ($edition) {
        $overrides = @{}
        foreach ($file in $edition.files) {
            if ($overrides.ContainsKey($file.path)) { throw '版本载荷包含重复路径。' }
            $overrides[$file.path] = $file
        }
        foreach ($original in $edition.originals) { $originalPaths[$original.path]=$original.sha256 }
        $manifest.files = @(foreach ($file in $manifest.files) {
            if ($overrides.ContainsKey($file.path)) {
                $overrides[$file.path]
                $overrides.Remove($file.path)
            } else { $file }
        })
        if ($overrides.Count) { throw '版本载荷包含未知路径。' }
    }
    if ($Action -eq 'install') {
        if($state -and $state.status -notin @('installed','installing','uninstalled')) { throw '无法识别当前汉化安装状态。' }
        $newPaths=@{}
        foreach($file in $manifest.files) {
            if((Digest (Within $root $file.archive_path)) -ne $file.sha256) { throw '补丁文件不完整，请重新解压。' }
            $target=Within $root $file.path
            if($newPaths.ContainsKey($target)) { throw '升级清单包含重复的文件路径。' }
            $newPaths[$target]=$file
        }
        $keep=@{}
        foreach($path in $config.preserve_on_retire) { $keep[(Within $root $path)]=$true }
        $oldPaths=@{}
        if($state -and $state.status -ne 'uninstalled') {
            foreach($r in $state.records) {
                $target=Within $root $r.path
                if(!$newPaths.ContainsKey($target) -and $keep.ContainsKey($target)) { continue }
                $current=Digest $target
                if($current -and $current -notin @($r.installed,$r.previous,$r.original)) {
                    throw "文件已被其他程序修改：$($r.path)"
                }
                if($r.original -and (Digest (Within $stateDir ('original/'+$r.path))) -ne $r.original) {
                    throw '还原文件不完整。'
                }
                if(!$newPaths.ContainsKey($target) -and $r.restore_steam) {
                    throw '旧版的部分文件需要先由 Steam 验证游戏文件完整性。'
                }
                $oldPaths[$target]=$r
            }
        }
        if ($strictOriginals) {
            foreach ($file in $manifest.files) {
                $target=Within $root $file.path
                if ($oldPaths.ContainsKey($target)) { continue }
                $prior=Digest $target
                if ($prior -ne $originalPaths[$file.path]) {
                    throw "游戏文件与支持的版本不匹配：$($file.path)"
                }
            }
        }
        $records=[Collections.Generic.List[object]]::new()
        foreach($file in $manifest.files) {
            $target=Within $root $file.path
            $prior=Digest $target
            $old=$oldPaths[$target]
            if($old) { $original=$old.original; $restoreSteam=$old.restore_steam }
            else {
                $legacy=$legacyHashes.ContainsKey($file.path+'|'+$prior)
                $original=$prior
                if($legacy) { $original=$null }
                elseif($prior) { CopyChecked $target (Within $stateDir ('original/'+$file.path)) $prior }
                $restoreSteam=$legacy -and $originalPaths.ContainsKey($file.path)
            }
            $records.Add([pscustomobject]@{path=$file.path;original=$original;installed=$file.sha256;previous=$prior;restore_steam=$restoreSteam})
        }
        $retired=foreach($target in $oldPaths.Keys) {
            if(!$newPaths.ContainsKey($target)) {
                $r=$oldPaths[$target]
                [pscustomobject]@{path=$r.path;original=$r.original;installed=$r.original;previous=(Digest $target);restore_steam=$false}
            }
        }
        # Record the complete transition before any game files change.
        SaveState @{status='installing';records=@($records.ToArray())+@($retired | Where-Object { $_ })}
        foreach($file in $manifest.files) {
            CopyChecked (Within $root $file.archive_path) (Within $root $file.path) $file.sha256
        }
        foreach($r in $retired) {
            $target=Within $root $r.path
            if($r.original) { CopyChecked (Within $stateDir ('original/'+$r.path)) $target $r.original }
            elseif([IO.File]::Exists($target)) { [IO.File]::Delete($target) }
        }
        SaveState @{status='installed';records=$records.ToArray()}
        Write-Host '汉化安装完成，可以启动游戏。'
    } else {
        if(!$state -or $state.status -eq 'uninstalled') {
            # Legacy root-extraction packages have no installer state.
            $records=@();foreach($file in $manifest.files) {
                $prior=Digest (Within $root $file.path);if(!$prior) { continue }
                $knownMatch=$legacyHashes.ContainsKey($file.path+'|'+$prior)
                if(!$knownMatch) { continue }
                $records+=@{path=$file.path;original=$null;installed=$prior;restore_steam=$originalPaths.ContainsKey($file.path)}
            }
            $state=@{status='installed';records=$records}
        }
        foreach($r in $state.records) {
            $current=Digest (Within $root $r.path)
            if($current -and $current -ne $r.installed -and $current -ne $r.original -and $current -ne $r.previous) { throw '文件已被其他程序修改，暂未卸载。' }
            if($r.original -and (Digest (Within $stateDir ('original/'+$r.path))) -ne $r.original) { throw '还原文件不完整。' }
        }
        if (!$steamAppId -and @($state.records | Where-Object restore_steam).Count) {
            throw '缺少对应版本的原件，无法还原。'
        }
        $steam=$false
        foreach($r in $state.records) {
            $target=Within $root $r.path
            if($r.original) { CopyChecked (Within $stateDir ('original/'+$r.path)) $target $r.original }
            elseif($r.restore_steam) { $steam=$true }
            elseif(Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Force }
        }
        $null=New-Item -ItemType Directory -Force -Path $stateDir
        $state.status='uninstalled';SaveState $state
        if($steam) {
            if(!$steamAppId -or "$steamAppId" -notmatch '^\d+$') { throw '缺少游戏恢复信息。' }
            if(!$NoLaunch) { Start-Process ('steam://validate/'+$steamAppId) -WindowStyle Hidden }
            Write-Host '汉化已停用，Steam 正在恢复游戏文件。'
        } else { Write-Host '汉化卸载完成。' }
        if($NoLaunch) { Write-Output ('STEAM_RESTORE='+$steam) }
    }
} catch { Write-Host $_.Exception.Message;exit 1 }
finally { if($lock) { $lock.Dispose() } }
