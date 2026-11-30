param([ValidateSet('Install','MOCK','Qwen3','Qwen35')][string]$Mode = 'MOCK')

$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'source'
$windows = [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT
$venv = Join-Path $source '.venv'
$python = Join-Path $venv $(if ($windows) { 'Scripts/python.exe' } else { 'bin/python' })
$requirements = Join-Path $source 'requirements.txt'
$marker = Join-Path $venv '.nutriagent-requirements'

try {
    if (!(Test-Path -LiteralPath $requirements)) {
        throw 'Extract the entire ZIP and keep the launcher beside its source folder.'
    }
    if (!(Test-Path -LiteralPath $python)) {
        $basePython = $null
        foreach ($name in @('py','python3.11','python','python3')) {
            $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue
            if (!$command) { continue }
            $flags = @()
            if ($name -eq 'py') { $flags = @('-3.11') }
            $version = & $command.Source @flags --version 2>$null
            if ($LASTEXITCODE -eq 0 -and "$version" -eq 'Python 3.11.9') {
                $basePython = $command.Source
                break
            }
        }
        if (!$basePython) { throw 'Python 3.11.9 was not found. Install it from python.org and reopen the launcher.' }
        & $basePython @flags -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed. Use an extracted folder you can write to.' }
    }
    $version = & $python --version
    if ($LASTEXITCODE -ne 0 -or "$version" -ne 'Python 3.11.9') {
        throw 'The existing source/.venv needs Python 3.11.9. Rename that folder and retry.'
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
    $env:NUTRIAGENT_TOOL_ARCHITECTURE = 'LEGACY'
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
