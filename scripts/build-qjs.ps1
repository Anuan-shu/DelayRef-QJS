param(
    [string]$Label = 'candidate',
    [string]$Source = 'quickjs-master',
    [int]$Jobs = 2,
    [switch]$ObjectRcTrace,
    [switch]$DeferredRc
)
$ErrorActionPreference = 'Stop'
if (-not $PSBoundParameters.ContainsKey('Label')) {
    if ($DeferredRc) { $Label += '-deferred-rc' }
    if ($ObjectRcTrace) { $Label += '-rc-trace' }
}
if ($Label -notmatch '^[A-Za-z0-9_-]+$') { throw 'Label must contain only ASCII letters, numbers, underscore or dash.' }
$projectDir = Split-Path -Parent $PSScriptRoot
$sourceDir = (Resolve-Path -LiteralPath (Join-Path $projectDir $Source)).Path
$destination = Join-Path $projectDir "build\$Label"
if (Test-Path -LiteralPath (Join-Path $destination 'qjs.exe')) { throw "Build label already exists: $Label. Choose a new label." }
$makePath = (Get-Command make -ErrorAction Stop).Source
$gccPath = (Get-Command gcc -ErrorAction Stop).Source
$toolchainDir = Split-Path -Parent $gccPath
$env:PATH = "$toolchainDir;$env:PATH"
New-Item -ItemType Directory -Path $destination -Force | Out-Null
Push-Location $sourceDir
try {
    # 强制重新编译，避免目标文件沿用上一次构建的编译开关。
    $makeArgs = @('-B', "-j$Jobs", 'qjs.exe', 'CONFIG_WIN32=y', 'CROSS_PREFIX=')
    if ($DeferredRc) {
        $makeArgs += '--eval=qjs.exe: CFLAGS += -DCONFIG_DEFERRED_RC'
    }
    if ($ObjectRcTrace) {
        # 为 qjs.exe 及其依赖追加编译选项，保留 Makefile 中的原有设置。
        $makeArgs += '--eval=qjs.exe: CFLAGS += -DCONFIG_OBJECT_RC_TRACE'
    }
    & $makePath @makeArgs 2>&1 | Tee-Object -FilePath (Join-Path $destination 'build.log')
    if ($LASTEXITCODE -ne 0) { throw "Build failed: $LASTEXITCODE" }
    Copy-Item -LiteralPath (Join-Path $sourceDir 'qjs.exe') -Destination (Join-Path $destination 'qjs.exe')
    $metadata = [ordered]@{
        label = $Label
        deferred_rc = $DeferredRc.IsPresent
        object_rc_trace = $ObjectRcTrace.IsPresent
        source = $sourceDir
        version = (Get-Content -LiteralPath 'VERSION' -Raw).Trim()
        gcc = (& $gccPath --version | Select-Object -First 1)
        command = 'make ' + (($makeArgs | ForEach-Object { if ($_ -match ' ') { '"' + $_ + '"' } else { $_ } }) -join ' ')
        built_at_utc = [DateTime]::UtcNow.ToString('o')
        binary_sha256 = (Get-FileHash -LiteralPath (Join-Path $destination 'qjs.exe') -Algorithm SHA256).Hash.ToLower()
        sources = @(Get-ChildItem -LiteralPath $sourceDir -Recurse -File | Where-Object { $_.Extension -in '.c','.h' -or $_.Name -in 'Makefile','VERSION' } | ForEach-Object {
            @{ path = $_.FullName.Substring($sourceDir.Length + 1).Replace('\','/'); sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower() }
        })
    }
    $metadata | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $destination 'build.json') -Encoding utf8
} finally { Pop-Location }
Write-Output "Saved build: $destination"
