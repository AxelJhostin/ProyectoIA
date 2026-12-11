param([int] $RunnerPid, [int] $Port = 8000, [int] $EdgePid = 0)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$totalRam = [int64](Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize * 1024
$connectionsAvailable = $true
try {
    $serverIds = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop |
        Select-Object -ExpandProperty OwningProcess -Unique)
} catch {
    $serverIds = @()
    $connectionsAvailable = $false
}

while (Get-Process -Id $RunnerPid -ErrorAction SilentlyContinue) {
    $memory = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $gpu = $null
    try {
        $gpu = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory)
    } catch {
        # Older Windows installations may lack these counters.
    }
    $ollama = @(Get-Process -Name 'ollama*' -ErrorAction SilentlyContinue)
    $explicitEdge = if ($EdgePid) {
        Get-Process -Id $EdgePid -ErrorAction SilentlyContinue | Where-Object ProcessName -eq 'msedge'
    }
    $edgeIds = @(Get-Process -Name msedge -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    if ($explicitEdge) { $edgeIds += $explicitEdge.Id }
    if (-not $edgeIds.Count) {
        try {
            $edgeIds = @(Get-CimInstance Win32_Process -Filter "Name = 'msedge.exe'" |
                Select-Object -ExpandProperty ProcessId)
        } catch {
            $edgeIds = @()
        }
    }
    $sampleTime = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    $remote = @()
    if ($connectionsAvailable) {
        $processIds = @($serverIds) + @($ollama | Select-Object -ExpandProperty Id)
        try {
            $remote = @(Get-NetTCPConnection -ErrorAction Stop | Where-Object {
                $_.OwningProcess -in $processIds -and
                $_.RemoteAddress -and $_.RemoteAddress -notmatch '^(127\.|::1$|::ffff:127\.|0\.0\.0\.0$|::$)' -and
                $_.State -in @('Established','SynSent')
            } | Select-Object RemoteAddress,RemotePort,OwningProcess)
        } catch {
            $connectionsAvailable = $false
        }
    }
    $dedicated = $null
    $shared = $null
    if ($gpu.Count) {
        $dedicated = [int64](($gpu | Measure-Object DedicatedUsage -Sum).Sum)
        $shared = [int64](($gpu | Measure-Object SharedUsage -Sum).Sum)
    }
    [ordered]@{
        unix_s = $sampleTime
        ram_total_bytes = $totalRam
        ram_usada_bytes = $totalRam - [int64]$memory.AvailableBytes
        gpu_dedicada_bytes = $dedicated
        gpu_compartida_bytes = $shared
        pids_navegador = @($edgeIds | Sort-Object -Unique)
        conexiones_observables = $connectionsAvailable
        conexiones_no_loopback = $remote
    } | ConvertTo-Json -Depth 4 -Compress
    Start-Sleep -Milliseconds 650
}
