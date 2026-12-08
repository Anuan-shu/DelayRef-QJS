param(
    [string]$Label = 'candidate',
    [string]$Source = 'quickjs-master',
    [int]$Jobs = 2
)
$ErrorActionPreference = 'Stop'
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
    # Rebuild so objects cannot silently retain flags from a previous build.
    & $makePath -B "-j$Jobs" qjs.exe CONFIG_WIN32=y CROSS_PREFIX= 2>&1 | Tee-Object -FilePath (Join-Path $destination 'build.log')
    if ($LASTEXITCODE -ne 0) { throw "Build failed: $LASTEXITCODE" }
    Copy-Item -LiteralPath (Join-Path $sourceDir 'qjs.exe') -Destination (Join-Path $destination 'qjs.exe')
    $metadata = [ordered]@{
        label = $Label
        source = $sourceDir
        version = (Get-Content -LiteralPath 'VERSION' -Raw).Trim()
        gcc = (& $gccPath --version | Select-Object -First 1)
        command = "make -B -j$Jobs qjs.exe CONFIG_WIN32=y CROSS_PREFIX="
        built_at_utc = [DateTime]::UtcNow.ToString('o')
        binary_sha256 = (Get-FileHash -LiteralPath (Join-Path $destination 'qjs.exe') -Algorithm SHA256).Hash.ToLower()
        sources = @(Get-ChildItem -LiteralPath $sourceDir -Recurse -File | Where-Object { $_.Extension -in '.c','.h' -or $_.Name -in 'Makefile','VERSION' } | ForEach-Object {
            @{ path = $_.FullName.Substring($sourceDir.Length + 1).Replace('\','/'); sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower() }
        })
    }
    $metadata | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $destination 'build.json') -Encoding utf8
} finally { Pop-Location }
Write-Output "Saved build: $destination"
