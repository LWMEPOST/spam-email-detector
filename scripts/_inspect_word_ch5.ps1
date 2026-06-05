param([string]$DocumentPath)
$ErrorActionPreference='Stop'
function T([string]$s){ if($null -eq $s){return ''}; return ($s -replace "[`r`a]",'').Trim() }
$word=$null;$document=$null
try {
  $word=New-Object -ComObject Word.Application
  $word.Visible=$false
  $document=$word.Documents.Open($DocumentPath,$false,$true)
  foreach($p in $document.Paragraphs){
    $text=T $p.Range.Text
    if($text -match '^(图|表) 5-|^摘  要|^Abstract:|^在独立测试集上|^从错误分布角度看|^ROC-AUC|^实验结果表明，本文方法在 1146 条测试样本上取得了|^从表 5-3 和图 5-2 可以看出|^从表 5-3 与图 5-2 可以看出'){
      Write-Output $text
    }
  }
  Write-Output '=== TABLES ==='
  for($i=1;$i -le $document.Tables.Count;$i++){
    $table=$document.Tables.Item($i)
    $text=T ($table.Range.Text -replace "[`r`a]",'|')
    if($text -match '指标名称|真实类别 \\ 预测类别|伪装类型\|\|样本数|词向量 \+ 逻辑回归（文本）|词向量 \+ 逻辑回归'){
      Write-Output "TABLE#$i $text"
    }
  }
}
finally {
  if($document -ne $null){ try{$document.Close([ref]0)}catch{}; try{[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($document)}catch{} }
  if($word -ne $null){ try{$word.Quit()}catch{}; try{[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)}catch{} }
  [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
