# Ejecutar con Windows PowerShell 5.1 o PowerShell 7 y la aplicación local arrancada.
param(
    [ValidateRange(1, 65535)][int] $Port = 8000,
    [switch] $Respuestas
)

$ErrorActionPreference = 'Stop'
$api = "http://127.0.0.1:$Port/api/v1"
$root = Split-Path -Parent $PSScriptRoot

function Read-LocalJson {
    param([string] $Uri)
    $response = Invoke-WebRequest $Uri -UseBasicParsing -TimeoutSec 5
    $text = [Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray())
    ConvertFrom-Json -InputObject $text
}

function Wait-DocumentState {
    param([string] $JobId, [string] $Expected)
    $deadline = [DateTime]::UtcNow.AddMinutes(3)
    do {
        $job = Read-LocalJson "$api/jobs/$JobId"
        if ($job.estado -eq $Expected) { return }
        if ($job.error) { throw $job.error }
        Start-Sleep -Milliseconds 400
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "El trabajo no llegó al estado $Expected."
}

$ids = foreach ($name in 'A', 'B') {
    $pdf = Get-Item -LiteralPath (Join-Path $root "poc/pdf/circular-$name.pdf")
    $receiptJson = curl.exe --silent --show-error --fail-with-body --max-time 30 `
        --form "file=@$($pdf.FullName);type=application/pdf" "$api/documents"
    if ($LASTEXITCODE -ne 0) { throw "Falló la carga del PDF $name. $receiptJson" }
    $receipt = ConvertFrom-Json -InputObject ($receiptJson -join "`n")
    Wait-DocumentState $receipt.trabajo_id 'extraido'
    $index = Invoke-RestMethod "$api/documents/$($receipt.documento_id)/index" -Method Post
    Wait-DocumentState $index.trabajo_id 'listo'
    $receipt.documento_id
}

$question = '¿Cuál es la clave de devolución?'
if ($Respuestas) {
    $checks = foreach ($i in 0, 1) {
        $label = @('A', 'B')[$i]
        $body = @{ documentos = @($ids[$i]); pregunta = $question } | ConvertTo-Json
        $receipt = Invoke-RestMethod "$api/queries" -Method Post -TimeoutSec 10 `
            -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
        $deadline = [DateTime]::UtcNow.AddMinutes(7)
        do {
            $job = Read-LocalJson "$api/queries/$($receipt.consulta_id)"
            if ($job.estado -eq 'finalizada') { break }
            if ($job.estado -eq 'fallida') { throw "Consulta $label. $($job.error.mensaje)" }
            Start-Sleep -Milliseconds 900
        } while ([DateTime]::UtcNow -lt $deadline)
        if ($job.estado -ne 'finalizada') { throw "La consulta $label sigue pendiente." }
        $result = $job.resultado
        $cites = @($result.citas)
        $valid = if ($label -eq 'A') {
            $result.estado -eq 'insuficiente' -and $cites.Count -eq 0 -and
                $result.respuesta -notmatch 'ZAFIRO-482'
        } else {
            $result.estado -eq 'respuesta' -and $result.respuesta -match '\bZAFIRO-482\b' -and
                @($cites | Where-Object { $_.documento_id -ne $ids[$i] }).Count -eq 0 -and
                @($cites | Where-Object { $_.pagina -eq 3 -and $_.texto -match '\bZAFIRO-482\b' }).Count -gt 0
        }
        [pscustomobject]@{
            Seleccion = $label
            Estado = $result.estado
            Paginas = $cites.pagina -join ', '
            Valida = $valid
            Respuesta = $result.respuesta
        }
    }
    $checks | Format-Table -Wrap -AutoSize
    if (@($checks | Where-Object { -not $_.Valida }).Count) {
        throw 'La respuesta o cita no coincide con el resultado esperado.'
    }
    return
}

$scopes = [ordered]@{ A = @($ids[0]); B = @($ids[1]); AB = @($ids[0], $ids[1]) }
$results = foreach ($name in $scopes.Keys) {
    $body = @{ documentos = $scopes[$name]; pregunta = $question; top_k = 1 } | ConvertTo-Json
    $json = [Text.Encoding]::UTF8.GetBytes($body)
    $response = Invoke-WebRequest "$api/search" -Method Post -UseBasicParsing `
        -ContentType 'application/json; charset=utf-8' -Body $json
    $text = [Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray())
    $result = ConvertFrom-Json -InputObject ('{"hits":' + $text + '}')
    $hits = $result.hits
    if ($hits.Count -ne 1 -or $hits[0].documento_id -notin $scopes[$name]) {
        throw "La selección $name devolvió un resultado fuera de ámbito o no devolvió un resultado."
    }
    [pscustomobject]@{
        Seleccion = $name
        Documento = if ($hits[0].documento_id -eq $ids[0]) { 'A' } else { 'B' }
        Pagina = $hits[0].pagina
        Similitud = $hits[0].similitud
        ContieneClave = $hits[0].texto -match 'ZAFIRO-482'
    }
}
$results | Format-Table -AutoSize
if (($results | Where-Object Seleccion -eq 'A').ContieneClave) {
    throw 'La clave exclusiva de B apareció al seleccionar A.'
}
