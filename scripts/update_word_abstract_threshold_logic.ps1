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

function Backup-Document {
    param([string]$Path)
    $directory = Split-Path -Path $Path -Parent
    $name = [System.IO.Path]::GetFileNameWithoutExtension($Path)
    $ext = [System.IO.Path]::GetExtension($Path)
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $backup = Join-Path $directory "$name.abstract-backup-$stamp$ext"
    Copy-Item -LiteralPath $Path -Destination $backup -Force
    return $backup
}

function Set-ParagraphByPrefix {
    param(
        $Document,
        [string]$Prefix,
        [string]$NewText
    )

    foreach ($paragraph in $Document.Paragraphs) {
        $current = Clean-WordText $paragraph.Range.Text
        if ($current.StartsWith($Prefix)) {
            $paragraph.Range.Text = $NewText + "`r"
            return $true
        }
    }

    throw "Paragraph not found: $Prefix"
}

$abstractCn = @'
摘  要：随着电子邮件的普及，垃圾邮件泛滥严重消耗网络资源并带来安全隐患，传统基于规则或简单统计的方法在应对复杂伪装文本时存在明显局限。为提升复杂伪装场景下的垃圾邮件检测能力，本文构建了一套高效、高召回率的自动化检测系统。本文提出一种基于词向量与逻辑回归的垃圾邮件检测架构。首先对邮件文本进行清洗与标准化，以 Word2Vec 为基础并结合邮件级语义表示增强策略提取 120 维文本特征向量；随后在系统设计中保留邮件头结构化特征融合接口，并引入基于类条件分布的特征选择机制剔除冗余噪声；最后利用带有正则化与阈值偏置策略的逻辑回归算法进行分类判定，并通过验证集阈值遍历分析确定 0.45 为最终运行阈值。基于 5728 条公开邮件样本的实验表明，该系统在测试集上取得了 0.9781 的召回率和 0.9675 的 F1 值，在保持较高识别能力的同时兼顾了误报控制，并在处理同义替换、字符变形等伪装手段时表现出较好的鲁棒性与工程落地可行性。
'@

$abstractEn = @'
Abstract: With the popularity of email, the proliferation of spam seriously consumes network resources and brings security risks. Traditional methods based on rules or simple statistics have great limitations in dealing with complex camouflaged texts. In order to improve spam detection capability under complex camouflage scenarios, this study constructs an efficient and high-recall automated detection system. This paper proposes a spam detection architecture based on word embeddings and logistic regression. First, email text is cleaned and standardized, and a 120-dimensional text feature vector is extracted with Word2Vec-based embeddings plus enhanced email-level semantic representation strategies. Then, an interface for fusing structured email header features is reserved in the system design, while a feature selection mechanism based on class conditional distribution is introduced to eliminate redundant noise. Finally, a logistic regression classifier with regularization and threshold bias strategy is used for classification, and 0.45 is selected as the final operating threshold through validation-set threshold sweep analysis. Experiments based on 5728 public email samples show that the system achieves a recall of 0.9781 and an F1 score of 0.9675 on the test set, maintaining strong recognition ability while improving the balance between missed detections and false positives.
'@

$backupPath = Backup-Document -Path $DocumentPath
Write-Output "Backup created: $backupPath"

$word = $null
$document = $null

try {
    Add-Type -AssemblyName Microsoft.VisualBasic
    try {
        $word = [Microsoft.VisualBasic.Interaction]::GetObject("", "Word.Application")
    }
    catch {
        $word = New-Object -ComObject Word.Application
    }

    foreach ($doc in $word.Documents) {
        if ($doc.FullName -eq $DocumentPath) {
            $document = $doc
            break
        }
    }
    if ($null -eq $document) {
        $document = $word.Documents.Open($DocumentPath, $false, $false)
    }

    $word.Visible = $true
    $word.DisplayAlerts = 0

    Set-ParagraphByPrefix -Document $document -Prefix "摘  要：" -NewText $abstractCn | Out-Null
    Set-ParagraphByPrefix -Document $document -Prefix "Abstract:" -NewText $abstractEn | Out-Null

    $document.Save()
    Write-Output "Document updated successfully."
}
finally {
    if ($document -ne $null) {
        try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($document) } catch {}
    }
    if ($word -ne $null) {
        try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) } catch {}
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
