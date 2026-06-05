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
    $backup = Join-Path $directory "$name.backup-abstract-fig-$stamp$ext"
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

function Replace-InlineShapeBeforeCaption {
    param(
        $Document,
        [string]$CaptionPrefix,
        [string]$ImagePath
    )

    $captionParagraph = $null
    foreach ($paragraph in $Document.Paragraphs) {
        $current = Clean-WordText $paragraph.Range.Text
        if ($current.StartsWith($CaptionPrefix)) {
            $captionParagraph = $paragraph
            break
        }
    }

    if ($null -eq $captionParagraph) {
        throw "Caption not found: $CaptionPrefix"
    }

    $captionStart = $captionParagraph.Range.Start
    $targetShape = $null
    foreach ($shape in $Document.InlineShapes) {
        if ($shape.Range.Start -lt $captionStart) {
            $targetShape = $shape
        }
    }

    if ($null -eq $targetShape) {
        throw "InlineShape not found before caption: $CaptionPrefix"
    }

    $width = $targetShape.Width
    $height = $targetShape.Height
    $targetRange = $targetShape.Range
    $targetShape.Delete()
    $newShape = $Document.InlineShapes.AddPicture($ImagePath, $false, $true, $targetRange)
    $newShape.Width = $width
    $newShape.Height = $height
}

$abstractCn = @'
摘  要：随着电子邮件的普及，垃圾邮件泛滥严重消耗网络资源并带来安全隐患，传统基于规则或简单统计的方法在应对复杂伪装文本时存在明显局限。为提升复杂伪装场景下的垃圾邮件检测能力，本文构建了一套高效、高召回率的自动化检测系统。本文提出一种基于词向量与逻辑回归的垃圾邮件检测架构。首先对邮件文本进行清洗与标准化，以 Word2Vec 为基础并结合邮件级语义表示增强策略提取 120 维文本特征向量；随后在系统设计中保留邮件头结构化特征融合接口，并引入基于类条件分布的特征选择机制剔除冗余噪声；最后利用带有正则化与阈值偏置策略的逻辑回归算法进行分类判定，并将运行阈值设定为 0.45。基于 5728 条公开邮件样本的实验表明，该系统在阈值为 0.45 的测试条件下取得了 0.9781 的召回率和 0.9675 的 F1 值，在保持较高识别能力的同时兼顾了误报控制，并在处理同义替换、字符变形等伪装手段时表现出较好的鲁棒性与工程落地可行性。
'@

$abstractEn = @'
Abstract: With the popularity of email, the proliferation of spam seriously consumes network resources and brings security risks. Traditional methods based on rules or simple statistics have great limitations in dealing with complex camouflaged texts. In order to improve spam detection capability under complex camouflage scenarios, this study constructs an efficient and high-recall automated detection system. This paper proposes a spam detection architecture based on word embeddings and logistic regression. First, email text is cleaned and standardized, and a 120-dimensional text feature vector is extracted with Word2Vec-based embeddings plus enhanced email-level semantic representation strategies. Then, an interface for fusing structured email header features is reserved in the system design, while a feature selection mechanism based on class conditional distribution is introduced to eliminate redundant noise. Finally, a logistic regression classifier with regularization and threshold bias strategy is used for classification, with the operating threshold set to 0.45. Experiments based on 5728 public email samples show that the system achieves a recall of 0.9781 and an F1 score of 0.9675 on the test set at a threshold of 0.45, maintaining strong recognition ability while improving the balance between missed detections and false positives.
'@

$backupPath = Backup-Document -Path $DocumentPath
Write-Output "Backup created: $backupPath"

$figureRoot = Join-Path (Get-Location) "artifacts\\figures"
$figureReplacements = @(
    @{ Caption = "图 5-1 混淆矩阵分布图"; Path = (Join-Path $figureRoot "confusion_matrix.png") },
    @{ Caption = "图 5-2 伪装类型检测准确率分布图"; Path = (Join-Path $figureRoot "camouflage_type_accuracy.png") },
    @{ Caption = "图 5-3 算法性能对比分析柱状图"; Path = (Join-Path $figureRoot "model_comparison.png") },
    @{ Caption = "图 5-4"; Path = (Join-Path $figureRoot "roc_curve.png") },
    @{ Caption = "图 5-5"; Path = (Join-Path $figureRoot "pr_curve.png") },
    @{ Caption = "图 5-6 关键特征重要性分布图"; Path = (Join-Path $figureRoot "feature_importance.png") },
    @{ Caption = "图 5-7 不同数据集特征分布热力图"; Path = (Join-Path $figureRoot "dataset_effect_heatmap.png") }
)

$tempPath = Join-Path (Split-Path -Path $DocumentPath -Parent) ("__tmp_refresh_" + [System.IO.Path]::GetFileName($DocumentPath))
if (Test-Path $tempPath) { Remove-Item -LiteralPath $tempPath -Force }

$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($DocumentPath, $false, $false)

    Set-ParagraphByPrefix -Document $document -Prefix "摘  要：" -NewText $abstractCn | Out-Null
    Set-ParagraphByPrefix -Document $document -Prefix "Abstract:" -NewText $abstractEn | Out-Null

    foreach ($item in $figureReplacements) {
        if (-not (Test-Path $item.Path)) {
            throw "Figure file not found: $($item.Path)"
        }
        Replace-InlineShapeBeforeCaption -Document $document -CaptionPrefix $item.Caption -ImagePath $item.Path
    }

    $document.SaveAs2($tempPath)
    Write-Output "Saved temp document: $tempPath"
}
finally {
    if ($document -ne $null) {
        try { $document.Close([ref]0) } catch {}
        try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($document) } catch {}
    }
    if ($word -ne $null) {
        try { $word.Quit() } catch {}
        try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) } catch {}
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}

$copied = $false
for ($attempt = 1; $attempt -le 20; $attempt++) {
    try {
        Copy-Item -LiteralPath $tempPath -Destination $DocumentPath -Force
        $copied = $true
        break
    }
    catch {
        Start-Sleep -Milliseconds 500
    }
}

if (-not $copied) {
    throw "Failed to overwrite original document after retries: $DocumentPath"
}

Remove-Item -LiteralPath $tempPath -Force
Write-Output "Document refreshed successfully."
