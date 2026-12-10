param([int]$PythonPid)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$os = Get-CimInstance Win32_OperatingSystem
while (Get-Process -Id $PythonPid -ErrorAction SilentlyContinue) {
    $memory = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $gpu = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
        Select-Object Name,DedicatedUsage,SharedUsage)
    $ollama = @(Get-Process -Name 'ollama*' -ErrorAction SilentlyContinue)
    $python = Get-Process -Id $PythonPid
    [ordered]@{
        unix_s = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
        total_ram = [int64]$os.TotalVisibleMemorySize * 1024
        available_ram = [int64]$memory.AvailableBytes
        ollama_ws = [int64](($ollama | Measure-Object WorkingSet64 -Sum).Sum)
        python_ws = $python.WorkingSet64
        gpu = $gpu
    } | ConvertTo-Json -Depth 3 -Compress
    Start-Sleep -Milliseconds 650
}
