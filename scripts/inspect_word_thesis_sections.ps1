param(
    [Parameter(Mandatory = $true)]
    [string]$DocumentPath
)

$ErrorActionPreference = "Stop"

function Clean-WordText {
    param([string]$Text)
    if ($null -eq $Text) { return "" }
    return ($Text -replace "[`r`a]", "").Trim()
}

$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $document = $word.Documents.Open($DocumentPath, $false, $true)

    Write-Output "ParagraphCount=$($document.Paragraphs.Count)"
    foreach ($paragraph in $document.Paragraphs) {
        $text = Clean-WordText $paragraph.Range.Text
        if ($text -match "0\.35|0\.45|表 4-1|表4-1|阈值|Recall|Precision|F1|ROC-AUC|PR-AUC|图 4-2|图4-2|图 4-3|图4-3|独立测试集|误报|漏检") {
            Write-Output $text
        }
    }

    Write-Output "Tables=$($document.Tables.Count)"
    for ($index = 1; $index -le $document.Tables.Count; $index++) {
        $table = $document.Tables.Item($index)
        $text = Clean-WordText ($table.Range.Text -replace "[`r`a]", "|")
        if ($text -match "0\.35|0\.45|Recall|Precision|F1|ROC-AUC|PR-AUC|Ham|Spam|阈值|预测为垃圾邮件数") {
            Write-Output "=== TABLE $index ==="
            Write-Output $text
        }
    }
}
finally {
    if ($document -ne $null) {
        try {
            $document.Close([ref]0)
        }
        catch {}
        try {
            [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($document)
        }
        catch {}
    }
    if ($word -ne $null) {
        try {
            $word.Quit()
        }
        catch {}
        try {
            [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
        }
        catch {}
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
