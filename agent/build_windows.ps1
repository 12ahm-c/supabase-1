$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $apiBaseUrl = $env:AGENT_API_BASE_URL
    if ([string]::IsNullOrWhiteSpace($apiBaseUrl)) {
        $apiBaseUrl = 'http://localhost:8000/v1'
    }
    if ($apiBaseUrl -notmatch '^https://|^http://(localhost|127\.0\.0\.1)(:|/)') {
        throw 'AGENT_API_BASE_URL must use HTTPS, except for an explicit local development URL.'
    }

    $buildDir = Join-Path $PSScriptRoot 'build'
    $distDir = Join-Path $PSScriptRoot 'dist'
    $configPath = Join-Path $buildDir 'agent-config.json'
    $buildConfigModule = Join-Path $buildDir 'agent_build_config.py'
    $downloadDir = Join-Path $PSScriptRoot '..\frontend\public\downloads'
    $installerVersion = '1.0.16'
    $packageDir = Join-Path $buildDir "SmartPCTechnicianSetup-$installerVersion"
    $installerScript = Join-Path $PSScriptRoot 'installer\SmartPCTechnicianSetup.iss'
    $installerCompiler = Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'
    $installerOutput = Join-Path $downloadDir "SmartPCTechnicianSetup-$installerVersion.exe"
    New-Item -ItemType Directory -Force -Path $buildDir, $downloadDir | Out-Null
    if (Test-Path -LiteralPath $packageDir) {
        $resolvedBuildDir = (Resolve-Path -LiteralPath $buildDir).Path.TrimEnd('\') + '\'
        $resolvedPackageDir = (Resolve-Path -LiteralPath $packageDir).Path
        if (-not $resolvedPackageDir.StartsWith($resolvedBuildDir, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw 'Refusing to clean the installer package outside the build directory.'
        }
        Remove-Item -LiteralPath $resolvedPackageDir -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $packageDir | Out-Null

    $normalizedApiBaseUrl = $apiBaseUrl.TrimEnd('/')
    @{ apiBaseUrl = $normalizedApiBaseUrl } |
        ConvertTo-Json |
        Set-Content -LiteralPath $configPath -Encoding utf8
    $apiLiteral = ConvertTo-Json -InputObject $normalizedApiBaseUrl -Compress
    $versionLiteral = ConvertTo-Json -InputObject $installerVersion -Compress
    Set-Content -LiteralPath $buildConfigModule -Value "API_BASE_URL = $apiLiteral`nAGENT_VERSION = $versionLiteral" -Encoding utf8
    if (-not (Test-Path -LiteralPath $installerScript)) { throw 'Inno Setup script is missing.' }
    if (-not (Test-Path -LiteralPath $installerCompiler)) { throw 'Inno Setup 6 is required to build the single-file Windows installer.' }

    & .\.venv\Scripts\python.exe -c "import psutil; print('psutil build dependency:', psutil.__version__)"
    if ($LASTEXITCODE -ne 0) { throw 'Required dependency psutil is missing. Run pip install -r requirements-build.txt.' }

    & .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --noupx --name SmartPCTechnicianSetup --paths src --paths $buildDir src/setup_ui/bootstrap.py
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }

    $onedirDist = Join-Path $distDir 'SmartPCTechnicianSetup'
    $setupExe = Join-Path $onedirDist 'SmartPCTechnicianSetup.exe'
    $runtimeDir = Join-Path $onedirDist '_internal'
    if (-not (Test-Path -LiteralPath $setupExe)) { throw 'PyInstaller did not produce the setup executable.' }
    if (-not (Test-Path -LiteralPath $runtimeDir)) { throw 'PyInstaller did not produce its onedir runtime folder.' }
    Copy-Item -LiteralPath $setupExe -Destination (Join-Path $packageDir 'SmartPCTechnicianSetup.exe') -Force
    $packageRuntimeDir = Join-Path $packageDir '_internal'
    New-Item -ItemType Directory -Force -Path $packageRuntimeDir | Out-Null
    Copy-Item -Path (Join-Path $runtimeDir '*') -Destination $packageRuntimeDir -Recurse -Force
    Copy-Item -LiteralPath $configPath -Destination (Join-Path $packageDir 'agent-config.json') -Force
    $buildId = (Get-FileHash -LiteralPath (Join-Path $packageDir 'SmartPCTechnicianSetup.exe') -Algorithm SHA256).Hash.Substring(0, 16).ToLowerInvariant()
    $smoke = Start-Process -FilePath (Join-Path $packageDir 'SmartPCTechnicianSetup.exe') -ArgumentList '--smoke-test' -WorkingDirectory $packageDir -WindowStyle Hidden -PassThru
    if (-not $smoke.WaitForExit(30000)) { $smoke.Kill(); throw 'Packaged startup and metric collection smoke test timed out.' }
    if ($smoke.ExitCode -ne 0) { throw "Packaged startup and metric collection smoke test failed: $($smoke.ExitCode)." }

    & $installerCompiler "/DAppVersion=$installerVersion" "/DAppBuildId=$buildId" $installerScript
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed to build the Windows installer.' }
    if (-not (Test-Path -LiteralPath $installerOutput)) { throw 'Inno Setup did not produce the single-file installer.' }

    Write-Host "Windows installer ready: $installerOutput"
    Write-Host 'Download it, then open it from the browser Downloads list to see the setup wizard.'
}
finally {
    Pop-Location
}
