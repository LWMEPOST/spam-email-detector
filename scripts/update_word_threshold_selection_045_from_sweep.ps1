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
    $backup = Join-Path $directory "$name.threshold-backup-$stamp$ext"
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

$cvParagraph = @'
在本文实验中，交叉验证折数设置为 3，候选正则化系数为 0.2、0.5、1.0 和 2.0，最终最优参数组合为 L1 正则且 C=0.2。在此基础上，本文没有直接沿用默认阈值 0.5，而是基于同一数据划分和同一特征处理流程，对验证集输出概率进一步开展离线阈值敏感性分析。通过比较不同阈值下的召回率、精确率和 F1 值变化，可以识别在高召回约束下综合性能更优的运行点。综合验证集分析结果，本文最终选取 0.45 作为运行阈值。该设定对应的测试集结果为召回率 0.9781、精确率 0.9571 和 F1 值 0.9675，较好体现了“安全性优先并兼顾误报控制”的设计取向。
'@

$trainingFlow = @'
模型训练流程如下：首先，基于训练集完成文本清洗和 Word2Vec 训练，得到 120 维嵌入表示；其次，将训练集向量输入特征融合与特征筛选模块，并在论文实验分析中将同样的转换映射到验证集和测试集；再次，在训练集上以 3 折交叉验证方式遍历逻辑回归参数组合，记录各候选模型的召回率表现，并据此确定正则项类型与惩罚强度；随后，在固定最优模型后，对验证集上的输出概率进行离线阈值扫描，对比不同阈值下的召回率、精确率与 F1 值，分析不同运行点之间的性能权衡，并据此选取主实验所采用的最终运行阈值；最后，使用确定后的模型与阈值在测试集上输出最终概率与类别标签。整个流程均固定随机种子为 42，并在报告文件中记录数据划分信息、参数配置和指纹摘要，以保证实验具备可复查性。
'@

$trainingStages = @'
结合图 4-2，可以将本文训练过程进一步概括为五个阶段。第一阶段为数据准备阶段，其任务是完成数据标准化、数据划分与文本清洗，确保模型输入具有一致的数据格式与较低的噪声水平。第二阶段为语义表示阶段，即利用 Word2Vec 学习词项分布式表示，并在邮件级别进行加权汇聚，形成能够反映全局语义的定长向量。第三阶段为模型选择阶段，即对逻辑回归的正则项类型和惩罚强度进行交叉验证搜索，并以召回率作为核心评价标准。第四阶段为离线阈值分析阶段，即在验证集上比较不同概率阈值的识别效果，并据此确定最终运行阈值。第五阶段为结果固化阶段，即在既定参数和运行阈值基础上完成测试集评估以及模型与报告输出。
'@

$thresholdExplain = @'
从表 4-1 可以看出，阈值从 0.15 提高到 0.45 的过程中，验证集 Recall 始终保持在 0.9854，说明模型在该区间内具有较稳定的高召回特性；与此同时，Precision 和 F1 呈持续上升趋势，表明适度提高阈值有助于减少误报并改善综合性能。具体而言，阈值由 0.40 提高到 0.45 时，Recall 仍保持不变，而 Precision 由 0.9574 提升至 0.9643，F1 值由 0.9712 提升至 0.9747，说明 0.45 在高召回稳定区间末端实现了更优的综合表现。当阈值继续提高到 0.50 及以上时，Recall 下降至 0.9781，表明模型开始以牺牲部分垃圾邮件检出率为代价换取更高的 Precision；继续增大阈值虽然能够进一步压缩误报，但决策边界也随之趋于保守，后续高阈值区间内召回率下降趋势更加明显。综合来看，0.45 可视为验证集性能由“高召回稳定提升”转向“召回开始下滑”的拐点位置，在兼顾高召回率与 F1 综合表现的前提下具有较好的平衡性，因此本文最终选取 0.45 作为运行阈值。
'@

$codeExplain = @'
由代码 4-2 可以看出，该实现主要展示的是训练集内部的参数搜索逻辑，其筛选依据并不是默认分类准确率，而是交叉验证条件下的平均召回率。该实现与本文研究目标保持一致，即优先降低垃圾邮件漏检风险。在此基础上，系统还会继续对排名靠前的候选模型进行软加权集成；而最终分类阈值的确定，则通过验证集上的离线阈值遍历分析完成。根据表 4-1 的比较结果，本文将 0.45 作为后续测试集评估与系统运行所采用的最终阈值。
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
    $document = $null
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

    Set-ParagraphByPrefix -Document $document -Prefix "在本文实验中，交叉验证折数设置为 3" -NewText $cvParagraph | Out-Null
    Set-ParagraphByPrefix -Document $document -Prefix "模型训练流程如下：" -NewText $trainingFlow | Out-Null
    Set-ParagraphByPrefix -Document $document -Prefix "结合图 4-2，可以将本文训练过程进一步概括为五个阶段" -NewText $trainingStages | Out-Null
    Set-ParagraphByPrefix -Document $document -Prefix "从表 4-1 可以看出" -NewText $thresholdExplain | Out-Null
    Set-ParagraphByPrefix -Document $document -Prefix "由代码 4-2 可以看出" -NewText $codeExplain | Out-Null

    foreach ($paragraph in $document.Paragraphs) {
        $current = Clean-WordText $paragraph.Range.Text
        if ($current.Contains("确定最终运行阈值（0.45）")) {
            $paragraph.Range.Text = ($paragraph.Range.Text -replace "确定最终运行阈值（0\.45）", "基于遍历结果选择最终运行阈值（0.45）")
        }
    }

    $thresholdTable = Find-TableByText -Document $document -Needle "预测为垃圾邮件数"
    $thresholdRows = @(
        @("阈值", "Recall", "Precision", "F1", "预测为垃圾邮件数"),
        @("0.10", "0.9927", "0.8831", "0.9347", "154"),
        @("0.15", "0.9854", "0.9000", "0.9408", "150"),
        @("0.20", "0.9854", "0.9122", "0.9474", "148"),
        @("0.25", "0.9854", "0.9247", "0.9541", "146"),
        @("0.30", "0.9854", "0.9310", "0.9574", "145"),
        @("0.35", "0.9854", "0.9441", "0.9643", "143"),
        @("0.40", "0.9854", "0.9574", "0.9712", "141"),
        @("0.45（本文取值）", "0.9854", "0.9643", "0.9747", "140"),
        @("0.50", "0.9781", "0.9710", "0.9745", "138"),
        @("0.55", "0.9781", "0.9853", "0.9817", "136"),
        @("0.60", "0.9781", "0.9853", "0.9817", "136"),
        @("0.65", "0.9781", "0.9926", "0.9853", "135"),
        @("0.70", "0.9781", "0.9926", "0.9853", "135"),
        @("0.75", "0.9489", "1.0000", "0.9738", "130"),
        @("0.80", "0.9270", "1.0000", "0.9621", "127"),
        @("0.85", "0.9197", "1.0000", "0.9582", "126"),
        @("0.90", "0.9124", "1.0000", "0.9542", "125")
    )

    for ($r = 1; $r -le $thresholdRows.Count; $r++) {
        for ($c = 1; $c -le $thresholdRows[$r - 1].Count; $c++) {
            Set-CellText -Table $thresholdTable -Row $r -Column $c -Value $thresholdRows[$r - 1][$c - 1]
        }
    }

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
