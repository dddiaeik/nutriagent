param(
    [ValidateSet('Install','MOCK','Qwen3','Qwen35')][string]$Mode = 'MOCK',
    [string]$PythonExe
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'source'
$windows = [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT
$venv = Join-Path $source '.venv'
$python = Join-Path $venv $(if ($windows) { 'Scripts/python.exe' } else { 'bin/python' })
$requirements = Join-Path $source 'requirements.txt'
$marker = Join-Path $venv '.nutriagent-requirements'
$locationMarker = Join-Path $venv '.nutriagent-location'

function Test-PythonVersion([string]$Exe, [string[]]$Prefix = @()) {
    try {
        $version = & $Exe @Prefix -c 'import sys; print(sys.version.split()[0])' 2>$null
        return ($LASTEXITCODE -eq 0 -and ($version | Select-Object -Last 1) -eq '3.11.9')
    } catch {
        return $false
    }
}

function Find-BasePython {
    if ($PythonExe) {
        $exe = (Resolve-Path -LiteralPath $PythonExe).ProviderPath
        if (!(Test-PythonVersion $exe)) { throw 'The supplied -PythonExe must point to Python 3.11.9.' }
        return @{ Exe = $exe; Prefix = @() }
    }

    $launcher = if ($windows) { 'py.exe' } else { 'py' }
    foreach ($command in Get-Command $launcher -CommandType Application -All -ErrorAction SilentlyContinue) {
        if (Test-PythonVersion $command.Source @('-3.11')) {
            return @{ Exe = $command.Source; Prefix = @('-3.11') }
        }
    }

    $candidates = @()
    if ($windows) {
        foreach ($key in @('HKCU:\Software\Python\PythonCore\3.11\InstallPath',
                           'HKLM:\Software\Python\PythonCore\3.11\InstallPath',
                           'HKLM:\Software\WOW6432Node\Python\PythonCore\3.11\InstallPath')) {
            if (!(Test-Path -LiteralPath $key)) { continue }
            $entry = Get-Item -LiteralPath $key
            $registeredExe = $entry.GetValue('ExecutablePath')
            $registeredDir = $entry.GetValue('')
            if ($registeredExe) { $candidates += [string]$registeredExe }
            if ($registeredDir) { $candidates += (Join-Path $registeredDir 'python.exe') }
        }
        if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe') }
        foreach ($folder in @($env:ProgramW6432, $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
            if ($folder) { $candidates += (Join-Path $folder 'Python311\python.exe') }
        }
        $pyenvRoots = @($env:PYENV, $env:PYENV_ROOT, $env:PYENV_HOME)
        if ($env:USERPROFILE) { $pyenvRoots += (Join-Path $env:USERPROFILE '.pyenv\pyenv-win') }
        foreach ($folder in $pyenvRoots) {
            if ($folder) { $candidates += (Join-Path $folder 'versions\3.11.9\python.exe') }
        }
    }
    $names = if ($windows) { @('python.exe', 'python3.11.exe', 'python3.exe') } else { @('python3.11', 'python', 'python3') }
    $candidates += @(Get-Command $names -CommandType Application -All -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Source })
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if ($candidate -and $candidate -notlike '*\Microsoft\WindowsApps\*' -and
            (Test-Path -LiteralPath $candidate -PathType Leaf) -and (Test-PythonVersion $candidate)) {
            return @{ Exe = $candidate; Prefix = @() }
        }
    }
    throw 'Python 3.11.9 was not found. If already installed, supply its full path with -PythonExe. Otherwise install it from python.org.'
}

try {
    if (!(Test-Path -LiteralPath $requirements -PathType Leaf) -or
        !(Test-Path -LiteralPath (Join-Path $source 'app.py') -PathType Leaf)) {
        throw 'Extract the entire ZIP and keep the launcher beside its source folder.'
    }
    if ((Test-Path -LiteralPath $locationMarker -PathType Leaf) -and
        (Get-Content -LiteralPath $locationMarker -Raw).TrimEnd("`r", "`n") -ne $source) {
        throw 'This virtual environment was created in a different folder. Rename source/.venv and rerun the installer.'
    }
    if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
        $base = Find-BasePython
        $prefix = $base.Prefix
        & $base.Exe @prefix -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed. Use an extracted folder you can write to.' }
    }
    if (!(Test-PythonVersion $python)) {
        throw 'The existing source/.venv needs Python 3.11.9. Rename that folder and retry.'
    }
    if (!(Test-Path -LiteralPath $locationMarker -PathType Leaf)) {
        Set-Content -LiteralPath $locationMarker -Value $source -Encoding UTF8
    }
    $digest = (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash
    $installedDigest = if (Test-Path -LiteralPath $marker) { (Get-Content -LiteralPath $marker -Raw).Trim() }
    if ($installedDigest -ne $digest) {
        & $python -m pip install --disable-pip-version-check -r $requirements
        if ($LASTEXITCODE -ne 0) { throw 'Package installation failed. Check your internet connection and retry Install-NutriAgent.cmd.' }
        & $python -m pip check
        if ($LASTEXITCODE -ne 0) { throw 'Package verification failed. Rename source/.venv and retry the installer.' }
        Set-Content -LiteralPath $marker -Value $digest -Encoding ASCII
    }
    if ($Mode -eq 'Install') {
        Write-Host 'Installation complete. Run Start-MOCK.cmd for the offline demo.'
        exit 0
    }

    $env:NUTRIAGENT_MODE = 'MOCK'
    $env:NUTRIAGENT_MODEL = 'qwen3:8b'
    $env:NUTRIAGENT_TOOL_ARCHITECTURE = 'SPLIT'
    if ($Mode -ne 'MOCK') {
        $ollama = Get-Command ollama -CommandType Application -ErrorAction SilentlyContinue
        if (!$ollama) { throw 'Ollama was not found. Install or open Ollama, or use Start-MOCK.cmd.' }
        if ($Mode -eq 'Qwen35') { $env:NUTRIAGENT_MODEL = 'qwen3.5:9b-q4_K_M' }
        $models = & $ollama.Source list
        if ($LASTEXITCODE -ne 0) { throw 'Cannot connect to Ollama. Start the Ollama app and retry.' }
        if (!($models | Where-Object { ($_ -split '\s+')[0] -eq $env:NUTRIAGENT_MODEL })) {
            throw "Model $env:NUTRIAGENT_MODEL is not installed. Prepare it separately or use Start-MOCK.cmd."
        }
        $env:NUTRIAGENT_MODE = 'OLLAMA'
    }
    Push-Location -LiteralPath $source
    try {
        & $python -m streamlit run app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false
        if ($LASTEXITCODE -ne 0) { throw 'Streamlit did not start. See the preceding message and the setup guide.' }
    } finally {
        Pop-Location
    }
} catch {
    Write-Host ("NutriAgent: " + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
