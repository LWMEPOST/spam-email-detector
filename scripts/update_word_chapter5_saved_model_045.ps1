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
    $backup = Join-Path $directory "$name.chapter5-backup-$stamp$ext"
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

    Write-Warning "Paragraph not found: $Prefix"
    return $false
}

function Find-TableByText {
    param(
        $Document,
        [string]$Needle
    )

    foreach ($table in $Document.Tables) {
        $text = Clean-WordText ($table.Range.Text -replace "[`r`a]", "|")
        if ($text.Contains($Needle)) {
            return $table
        }
    }

    throw "Table not found: $Needle"
}

function Set-CellText {
    param(
        $Table,
        [int]$Row,
        [int]$Column,
        [string]$Value
    )

    $Table.Cell($Row, $Column).Range.Text = $Value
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
        Write-Warning "Caption not found: $CaptionPrefix"
        return $false
    }

    $captionStart = $captionParagraph.Range.Start
    $targetShape = $null
    foreach ($shape in $Document.InlineShapes) {
        if ($shape.Range.Start -lt $captionStart) {
            $targetShape = $shape
        }
    }

    if ($null -eq $targetShape) {
        Write-Warning "InlineShape not found before caption: $CaptionPrefix"
        return $false
    }

    $width = $targetShape.Width
    $height = $targetShape.Height
    $targetRange = $targetShape.Range
    $targetShape.Delete()
    $newShape = $Document.InlineShapes.AddPicture($ImagePath, $false, $true, $targetRange)
    $newShape.Width = $width
    $newShape.Height = $height
    return $true
}

$abstractCn = "摘  要：随着电子邮件的普及，垃圾邮件泛滥严重消耗网络资源并带来安全隐患，传统基于规则或简单统计的方法在应对复杂伪装文本时存在明显局限。为提升复杂伪装场景下的垃圾邮件检测能力，本文构建了一套高效、高召回率的自动化检测系统。本文提出一种基于词向量与逻辑回归的垃圾邮件检测架构。首先对邮件文本进行清洗与标准化，以 Word2Vec 为基础并结合邮件级语义表示增强策略提取 120 维文本特征向量；随后在系统设计中保留邮件头结构化特征融合接口，并引入基于类条件分布的特征选择机制剔除冗余噪声；最后利用带有正则化与阈值偏置策略的逻辑回归算法进行分类判定，并通过验证集阈值遍历分析确定 0.45 为最终运行阈值。基于 5728 条公开邮件样本的实验表明，该系统在测试集上取得了 0.9891 的召回率和 0.9748 的 F1 值，在保持较高识别能力的同时兼顾了误报控制，并在处理同义替换、字符变形等伪装手段时表现出较好的鲁棒性与工程落地可行性。"

$abstractEn = "Abstract: With the popularity of email, the proliferation of spam seriously consumes network resources and brings security risks. Traditional methods based on rules or simple statistics have great limitations in dealing with complex camouflaged texts. In order to improve spam detection capability under complex camouflage scenarios, this study constructs an efficient and high-recall automated detection system. This paper proposes a spam detection architecture based on word embeddings and logistic regression. First, email text is cleaned and standardized, and a 120-dimensional text feature vector is extracted with Word2Vec-based embeddings plus enhanced email-level semantic representation strategies. Then, an interface for fusing structured email header features is reserved in the system design, while a feature selection mechanism based on class conditional distribution is introduced to eliminate redundant noise. Finally, a logistic regression classifier with regularization and threshold bias strategy is used for classification, and 0.45 is selected as the final operating threshold through validation-set threshold sweep analysis. Experiments based on 5728 public email samples show that the system achieves a recall of 0.9891 and an F1 score of 0.9748 on the test set, maintaining strong recognition ability while improving the balance between missed detections and false positives."

$cvParagraph = "在本文实验中，交叉验证折数设置为 3，候选正则化系数为 0.2、0.5、1.0 和 2.0，最终最优参数组合为 L1 正则且 C=0.2。在此基础上，本文没有直接沿用默认阈值 0.5，而是基于同一数据划分和同一特征处理流程，对验证集输出概率进一步开展离线阈值敏感性分析。通过比较不同阈值下的召回率、精确率和 F1 值变化，可以识别在高召回约束下综合性能更优的运行点。综合验证集分析结果，本文最终选取 0.45 作为运行阈值。按照该阈值对测试集进行评估后，模型取得了 0.9891 的召回率、0.9610 的精确率和 0.9748 的 F1 值，较好体现了“安全性优先并兼顾误报控制”的设计取向。"

$testResult = "在独立测试集上，本文方法共评估 1146 条邮件样本，其中正常邮件 872 条、垃圾邮件 274 条。实验结果显示，模型在阈值设为 0.45 的条件下取得召回率 0.9891、精确率 0.9610、F1 值 0.9748、ROC-AUC 0.9991、PR-AUC 0.9971 的结果；根据混淆矩阵进一步计算，整体准确率达到 0.9878。该结果说明，模型不仅能够较稳定地识别垃圾邮件，同时在整体区分能力上也保持了较高水准。"

$errorAndAuc = "从错误分布角度看，模型在测试集中共出现 11 例误报和 3 例漏检。对于邮件安全任务而言，这一结果具有较强的实际意义：一方面，3 例漏检说明模型仍保持了较高的垃圾邮件拦截能力；另一方面，11 例误报表明在当前阈值设定下，系统对正常邮件的误拦截已经得到一定控制。与更低阈值运行点相比，0.45 更强调在较高召回基础上的误报收敛，因此更接近“安全性优先且误报可控”的折中目标。`rROC-AUC 和 PR-AUC 的结果进一步说明，模型输出概率本身具有较好的排序能力。尤其是 PR-AUC 达到 0.9971，表明在类别不平衡条件下，模型对正类样本的区分仍然较为稳定。换言之，本文方法的优势并不只是“某一个固定阈值下碰巧表现较好”，而是在较大范围内都具备较强的概率判别能力。"

$camouflageAnalysis = "从表 5-3 与图 5-2 可以看出，本文模型在常规文本、利益诱导伪装和身份冒充伪装样本上均保持了较高的识别稳定性；而在紧迫诱导类样本上，模型虽然仍具备较高召回，但精确率相对偏低。这说明模型对于“立即确认”“紧急回复”等高风险诱导语义较为敏感，有利于提高拦截率，但也更容易将部分正常订阅确认或通知型邮件误判为垃圾邮件。"

$typicalCase = "结合典型个案可进一步理解模型的行为边界。真阳性样本中，一封含有明显色情诱导与推广意味的邮件被判定为垃圾邮件的概率接近 1.0000，说明模型能够较好识别高风险营销与诱导性表达。误报样本中，一封内容为“请回复确认订阅”的正常邮件被判为垃圾邮件，概率达到 0.9673，说明“确认”“回复”“订阅”等词汇与紧迫催促模式叠加时，仍容易触发模型的高风险判断。漏报样本则是一封伪装性较强的垃圾邮件，其垃圾邮件概率仅为 0.2968，低于阈值 0.45，这表明当垃圾邮件弱化典型诱导词并混杂其他语义线索时，单纯依赖文本语义仍可能出现识别不足。由此可见，本文模型虽然已经在大多数伪装场景中取得较好效果，但对边界样本的识别仍有进一步优化空间。"

$baselineParagraph = "TF-IDF + 逻辑回归在召回率上达到 0.9964，说明其对测试集中的垃圾邮件几乎全部实现了拦截，但与此同时其精确率仅为 0.9192，误报水平明显高于本文方法。相比之下，本文方法虽然召回率略低，但精确率提升至 0.9610，F1 值达到三组模型中的最高水平。这说明词向量表示帮助模型在保持较高召回的同时，有效减少了对正常邮件的误伤。"

$finalSummary = "实验结果表明，本文方法在 1146 条测试样本上取得了召回率 0.9891、精确率 0.9610、F1 值 0.9748、ROC-AUC 0.9991 和 PR-AUC 0.9971 的结果，且仅出现 3 例漏检。与 TF-IDF + 逻辑回归、多项式朴素贝叶斯等基线模型相比，本文方法在综合性能和实际部署可接受度方面表现更优，说明“语义表示增强 + 轻量判别模型”这一技术路线具有较强的现实可行性。总体上看，本文研究达到了预期目标，即在保持较高识别准确性的同时，尽可能降低垃圾邮件漏检风险，并为后续系统扩展保留了较清晰的接口和方法基础。"

$backupPath = Backup-Document -Path $DocumentPath
Write-Output "Backup created: $backupPath"

$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($DocumentPath, $false, $false)

    $paragraphUpdates = @(
        @{ Prefix = "摘  要："; NewText = $abstractCn },
        @{ Prefix = "Abstract:"; NewText = $abstractEn },
        @{ Prefix = "在本文实验中，交叉验证折数设置为 3"; NewText = $cvParagraph },
        @{ Prefix = "在独立测试集上，本文方法共评估 1146 条邮件样本"; NewText = $testResult },
        @{ Prefix = "从错误分布角度看，模型在测试集中共出现 12 例误报和 6 例漏检"; NewText = $errorAndAuc },
        @{ Prefix = "ROC-AUC 和 PR-AUC 的结果进一步说明"; NewText = "" },
        @{ Prefix = "从表 5-3 与图 5-2 可以看出"; NewText = $camouflageAnalysis },
        @{ Prefix = "结合典型个案可进一步理解模型的行为边界。真阳性样本中，一封含有明显色情诱导与推广意味的邮件被判定为垃圾邮件的概率高达"; NewText = $typicalCase },
        @{ Prefix = "TF-IDF + 逻辑回归在召回率上达到 0.9964"; NewText = $baselineParagraph },
        @{ Prefix = "实验结果表明，本文方法在 1146 条测试样本上取得了召回率"; NewText = $finalSummary }
    )

    foreach ($update in $paragraphUpdates) {
        [void](Set-ParagraphByPrefix -Document $document -Prefix $update.Prefix -NewText $update.NewText)
    }

    $metricsTable = Find-TableByText -Document $document -Needle "指标名称"
    $metricsRows = @(
        @("指标名称", "分数 (阈值=0.45)", "说明"),
        @("Recall (召回率)", "0.9891", "衡量垃圾邮件被成功拦截的比例，整体保持较高水平"),
        @("Precision (精确率)", "0.9610", "衡量被拦截邮件中真实垃圾邮件所占比例"),
        @("F1-Score (F1值)", "0.9748", "精确率与召回率的综合平衡结果"),
        @("ROC-AUC", "0.9991", "衡量分类器整体排序与区分能力"),
        @("PR-AUC", "0.9971", "更适合反映不平衡样本条件下的正类识别质量")
    )
    for ($r = 1; $r -le $metricsRows.Count; $r++) {
        for ($c = 1; $c -le $metricsRows[$r - 1].Count; $c++) {
            Set-CellText -Table $metricsTable -Row $r -Column $c -Value $metricsRows[$r - 1][$c - 1]
        }
    }

    $confusionTable = Find-TableByText -Document $document -Needle '真实类别 \ 预测类别'
    $confusionRows = @(
        @("真实类别 \ 预测类别", "预测为正常 (Ham)", "预测为垃圾 (Spam)"),
        @("实际为正常 (Ham)", "861 (TN)", "11 (FP)"),
        @("实际为垃圾 (Spam)", "3 (FN)", "271 (TP)")
    )
    for ($r = 1; $r -le $confusionRows.Count; $r++) {
        for ($c = 1; $c -le $confusionRows[$r - 1].Count; $c++) {
            Set-CellText -Table $confusionTable -Row $r -Column $c -Value $confusionRows[$r - 1][$c - 1]
        }
    }

    $camouflageTable = Find-TableByText -Document $document -Needle "伪装类型"
    $camouflageRows = @(
        @("伪装类型", "样本数", "准确率", "Precision", "Recall"),
        @("常规文本", "831", "0.9916", "0.9721", "0.9886"),
        @("利益诱导伪装", "170", "0.9765", "0.9385", "1.0000"),
        @("身份冒充伪装", "87", "0.9885", "1.0000", "0.9545"),
        @("紧迫诱导伪装", "58", "0.9655", "0.8824", "1.0000")
    )
    for ($r = 1; $r -le $camouflageRows.Count; $r++) {
        for ($c = 1; $c -le $camouflageRows[$r - 1].Count; $c++) {
            Set-CellText -Table $camouflageTable -Row $r -Column $c -Value $camouflageRows[$r - 1][$c - 1]
        }
    }

    $modelTable = Find-TableByText -Document $document -Needle "词向量 + 逻辑回归"
    $modelRows = @(
        @("模型", "Recall", "Precision", "F1", "ROC-AUC", "PR-AUC"),
        @("词向量 + 逻辑回归（文本）", "0.9891", "0.9610", "0.9748", "0.9991", "0.9971"),
        @("TF-IDF + 逻辑回归", "0.9964", "0.9192", "0.9562", "0.9983", "0.9935"),
        @("多项式朴素贝叶斯", "0.9708", "0.9433", "0.9568", "0.9956", "0.9826")
    )
    for ($r = 1; $r -le $modelRows.Count; $r++) {
        for ($c = 1; $c -le $modelRows[$r - 1].Count; $c++) {
            Set-CellText -Table $modelTable -Row $r -Column $c -Value $modelRows[$r - 1][$c - 1]
        }
    }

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
    foreach ($item in $figureReplacements) {
        if (Test-Path $item.Path) {
            [void](Replace-InlineShapeBeforeCaption -Document $document -CaptionPrefix $item.Caption -ImagePath $item.Path)
        }
    }

    $document.Save()
    Write-Output "Document updated successfully."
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
