[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory = $true)]
    [string] $ReportPath
)

$ErrorActionPreference = 'Stop'
$reportFullPath = [System.IO.Path]::GetFullPath($ReportPath)
if (-not (Test-Path -LiteralPath $reportFullPath -PathType Leaf)) {
    throw 'The final evaluation report does not exist.'
}
$report = Get-Content -LiteralPath $reportFullPath -Raw | ConvertFrom-Json
if ($report.mode -ne 'integration' -or $report.run_complete -ne $true -or $report.expected_intents -ne 40 -or
    $report.completed_intents -ne 40 -or $report.pending_intents -ne 0 -or
    @($report.results).Count -ne 40) {
    throw 'Cleanup requires a completed final report containing all 40 official intents.'
}

$evaluationDir = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\data\evaluation'))
$expectedNames = @(
    'ordexa_eval.sqlite3', 'ordexa_eval.sqlite3-wal', 'ordexa_eval.sqlite3-shm',
    'ordexa_eval.sqlite3-journal', 'ordexa_eval_checkpoints.sqlite3',
    'ordexa_eval_checkpoints.sqlite3-wal', 'ordexa_eval_checkpoints.sqlite3-shm',
    'ordexa_eval_checkpoints.sqlite3-journal'
)
foreach ($name in $expectedNames) {
    $candidate = [System.IO.Path]::GetFullPath((Join-Path $evaluationDir $name))
    if ([System.IO.Path]::GetDirectoryName($candidate) -ne $evaluationDir -or
        [System.IO.Path]::GetFileName($candidate) -ne $name) {
        throw 'A cleanup target escaped the dedicated evaluation directory.'
    }
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        if ($PSCmdlet.ShouldProcess($candidate, 'Delete isolated evaluation database artifact')) {
            Remove-Item -LiteralPath $candidate -Force
        }
    }
}
