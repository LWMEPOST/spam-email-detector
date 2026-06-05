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
    $backup = Join-Path $directory "$name.backup-$stamp$ext"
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

$abstractCn = @'
摘  要：随着电子邮件的普及，垃圾邮件泛滥严重消耗网络资源并带来安全隐患，传统基于规则或简单统计的方法在应对复杂伪装文本时存在明显局限。为提升复杂伪装场景下的垃圾邮件检测能力，本文构建了一套高效、高召回率的自动化检测系统。本文提出一种基于词向量与逻辑回归的垃圾邮件检测架构。首先对邮件文本进行清洗与标准化，以 Word2Vec 为基础并结合邮件级语义表示增强策略提取 120 维文本特征向量；随后在系统设计中保留邮件头结构化特征融合接口，并引入基于类条件分布的特征选择机制剔除冗余噪声；最后利用带有正则化与阈值偏置策略的逻辑回归算法进行分类判定，并将运行阈值设定为 0.45。基于 5728 条公开邮件样本的实验表明，该系统在阈值为 0.45 的测试条件下取得了 0.9781 的召回率和 0.9675 的 F1 值，在保持较高识别能力的同时兼顾了误报控制，并在处理同义替换、字符变形等伪装手段时表现出较好的鲁棒性与工程落地可行性。
'@

$abstractEn = @'
Abstract: With the popularity of email, the proliferation of spam seriously consumes network resources and brings security risks. Traditional methods based on rules or simple statistics have great limitations in dealing with complex camouflaged texts. In order to improve spam detection capability under complex camouflage scenarios, this study constructs an efficient and high-recall automated detection system. This paper proposes a spam detection architecture based on word embeddings and logistic regression. First, email text is cleaned and standardized, and a 120-dimensional text feature vector is extracted with Word2Vec-based embeddings plus enhanced email-level semantic representation strategies. Then, an interface for fusing structured email header features is reserved in the system design, while a feature selection mechanism based on class conditional distribution is introduced to eliminate redundant noise. Finally, a logistic regression classifier with regularization and threshold bias strategy is used for classification, with the operating threshold set to 0.45. Experiments based on 5728 public email samples show that the system achieves a recall of 0.9781 and an F1 score of 0.9675 on the test set at a threshold of 0.45, maintaining strong recognition ability while improving the balance between missed detections and false positives.
'@

$summaryIntro = @'
旨在设计并优化一种兼顾高召回率与工程可部署性的垃圾邮件检测算法，以应对传统方法难以处理的复杂伪装文本。为实现这一目标，首先构建了一套针对垃圾邮件常见伪装手段的文本预处理流程，以降低格式噪声；在特征提取上，利用改进的 Word2Vec 模型将文本映射为 120 维语义向量，并通过 IDF 加权池化、时序衰减和局部结构补偿等机制增强对同义替换和字符变形的鲁棒性；在分类环节，采用带正则化和类别权重的逻辑回归，并将当前工程运行阈值设为 0.45，用于在高召回稳定区间内兼顾误报控制。实验结果表明，基于 5728 条公开邮件样本，该方法在测试集上取得了 0.9781 的召回率和 0.9675 的 F1 值，整体性能优于 TF-IDF + 逻辑回归等基线模型。
'@

$tauParagraph = @'
其中，τ为决策阈值。本文当前实验配置采用 τ=0.45 作为运行阈值，用于在较高召回水平下兼顾误报控制。需要说明的是，当前配置数据主要包含文本字段，因此主实验结果实质上对应 hi=0 的情形；然而从系统架构上看，头部特征接口已被保留，便于后续在完整邮件数据条件下开展扩展实验。
'@

$cvParagraph = @'
在本文实验中，交叉验证折数设置为 3，候选正则化系数为 0.2、0.5、1.0 和 2.0，最终最优参数组合为 L1 正则且 C=0.2。在此基础上，本文没有直接沿用默认阈值 0.5，而是在论文实验分析阶段，基于同一数据划分和同一特征处理流程，对验证集输出概率进一步开展离线阈值敏感性分析。结合当前工程配置，本文将判定阈值固定为 0.45，并将其作为高召回稳定区间内的工程运行点。该设定对应的测试集结果为召回率 0.9781、精确率 0.9571 和 F1 值 0.9675，较好体现了“安全性优先并兼顾误报控制”的设计取向。
'@

$experimentDesign = @'
为了系统评估本文方法的有效性，实验设计围绕“主模型表现”“基线模型比较”和“误差来源分析”三个层面展开。主模型采用本文提出的词向量 + 逻辑回归方案；基线模型包括 TF-IDF + 逻辑回归和多项式朴素贝叶斯，用于检验语义特征建模与轻量分类器组合的相对优势。评价指标除常用的召回率、精确率和 F1 值外，还包括 ROC-AUC 和 PR-AUC，以便分别考察整体排序能力与不平衡数据条件下的识别性能。
'@

$trainingFlow = @'
模型训练流程如下：首先，基于训练集完成文本清洗和 Word2Vec 训练，得到 120 维嵌入表示；其次，将训练集向量输入特征融合与特征筛选模块，并在论文实验分析中将同样的转换映射到验证集和测试集；再次，在训练集上以 3 折交叉验证方式遍历逻辑回归参数组合，记录各候选模型的召回率表现，并据此确定正则项类型与惩罚强度；随后，在固定最优模型后，对验证集上的输出概率进行离线阈值扫描，对比不同阈值下的召回率、精确率与 F1 值，分析不同运行点之间的性能权衡，并据此说明论文主实验采用 0.45 作为运行阈值的依据；最后，使用确定后的模型与阈值在测试集上输出最终概率与类别标签。整个流程均固定随机种子为 42，并在报告文件中记录数据划分信息、参数配置和指纹摘要，以保证实验具备可复查性。
'@

$trainingStages = @'
结合图 4-2，可以将本文训练过程进一步概括为五个阶段。第一阶段为数据准备阶段，其任务是完成数据标准化、数据划分与文本清洗，确保模型输入具有一致的数据格式与较低的噪声水平。第二阶段为语义表示阶段，即利用 Word2Vec 学习词项分布式表示，并在邮件级别进行加权汇聚，形成能够反映全局语义的定长向量。第三阶段为模型选择阶段，即对逻辑回归的正则项类型和惩罚强度进行交叉验证搜索，并以召回率作为核心评价标准。第四阶段为离线阈值分析阶段，即在验证集上比较不同概率阈值的识别效果，分析召回率、精确率与误报成本之间的权衡关系。第五阶段为结果固化阶段，即在既定参数和运行阈值基础上完成测试集评估以及模型与报告输出。
'@

$thresholdExplain = @'
从表 4-1 可以看出，当阈值位于 0.15 至 0.70 区间时，验证集 Recall 均保持在 0.9854，说明模型在这一范围内具有较稳定的高召回特性；随着阈值提高，Precision 和 F1 整体呈上升趋势，而 Recall 在 0.75 之后开始出现明显下降。这表明阈值选择并不存在唯一的“数学最优解”，其本质是召回率、精确率与误报成本之间的业务权衡。本文最终采用 0.45 作为运行阈值，主要基于两点考虑：其一，0.45 处于高召回稳定区间内，相较于 0.35 及以下阈值可进一步减少误报；其二，0.45 已被当前工程主训练脚本固化为默认运行配置，因此论文主实验、结果汇报与系统实现保持一致。换言之，表 4-1 的作用在于展示阈值变化对模型行为的影响，并为 0.45 这一工程运行点提供经验支持，而不是证明其在统计意义上是唯一最优选择。
'@

$codeExplain = @'
由代码 4-2 可以看出，该实现主要展示的是训练集内部的参数搜索逻辑，其筛选依据并不是默认分类准确率，而是交叉验证条件下的平均召回率。该实现与本文研究目标保持一致，即优先降低垃圾邮件漏检风险。在此基础上，系统还会继续对排名靠前的候选模型进行软加权集成，并在推理阶段使用配置文件中的 0.45 阈值完成最终判断。至于验证集阈值敏感性分析，则作为论文实验中的独立统计步骤，用于解释为什么当前部署配置采用 0.45。
'@

$testResult = @'
在独立测试集上，本文方法共评估 1146 条邮件样本，其中正常邮件 872 条、垃圾邮件 274 条。实验结果显示，模型在阈值设为 0.45 的条件下取得召回率 0.9781、精确率 0.9571、F1 值 0.9675、ROC-AUC 0.9988、PR-AUC 0.9961 的结果；根据混淆矩阵进一步计算，整体准确率达到 0.9843。该结果说明，模型不仅能够较稳定地识别垃圾邮件，同时在整体区分能力上也保持了较高水准。
'@

$errorAndAuc = @'
从错误分布角度看，模型在测试集中共出现 12 例误报和 6 例漏检。对于邮件安全任务而言，这一结果具有较强的实际意义：一方面，6 例漏检说明模型仍保持了较高的垃圾邮件拦截能力；另一方面，12 例误报表明在当前阈值设定下，系统对正常邮件的误拦截已经得到一定控制。与更低阈值运行点相比，0.45 更强调在较高召回基础上的误报收敛，因此更接近“安全性优先且误报可控”的折中目标。
ROC-AUC 和 PR-AUC 的结果进一步说明，模型输出概率本身具有较好的排序能力。尤其是 PR-AUC 达到 0.9961，表明在类别不平衡条件下，模型对正类样本的区分仍然较为稳定。换言之，本文方法的优势并不只是“某一个固定阈值下碰巧表现较好”，而是在较大范围内都具备较强的概率判别能力。
'@

$camouflageAnalysis = @'
从表 5-3 与图 5-2 可以看出，本文模型在常规文本、利益诱导伪装和身份冒充伪装样本上均保持了较高的识别稳定性；而在紧迫诱导类样本上，模型虽然仍具备较高召回，但精确率相对偏低。这说明模型对于“立即确认”“紧急回复”等高风险诱导语义较为敏感，有利于提高拦截率，但也更容易将部分正常订阅确认或通知型邮件误判为垃圾邮件。
'@

$typicalCase = @'
结合典型个案可进一步理解模型的行为边界。真阳性样本中，一封含有明显色情诱导与推广意味的邮件被判定为垃圾邮件的概率高达 0.99999997，说明模型能够较好识别高风险营销与诱导性表达。误报样本中，一封内容为“请回复确认订阅”的正常邮件被判为垃圾邮件，概率达到 0.9736，说明“确认”“回复”“订阅”等词汇与紧迫催促模式叠加时，仍容易触发模型的高风险判断。漏报样本则表现为语义较为碎片化且伪装程度较强的垃圾邮件，其垃圾邮件概率仅为 0.1837，低于阈值 0.45，这表明当垃圾内容刻意弱化典型诱导语义时，单纯依赖文本语义仍可能出现识别不足。由此可见，本文模型虽然已经在大多数伪装场景中取得较好效果，但对边界样本的识别仍有进一步优化空间。
'@

$baselineParagraph = @'
TF-IDF + 逻辑回归在召回率上达到 0.9964，说明其对测试集中的垃圾邮件几乎全部实现了拦截，但与此同时其精确率仅为 0.9192，误报水平明显高于本文方法。相比之下，本文方法虽然召回率略低，但精确率提升至 0.9571，F1 值达到三组模型中的最高水平。这说明词向量表示帮助模型在保持较高召回的同时，有效减少了对正常邮件的误伤。
'@

$nbParagraph = @'
多项式朴素贝叶斯在三项主要指标上的表现整体较为稳定，但无论是召回率、F1 值还是 AUC 指标，均略低于本文方法。结合邮件检测的实际需求可以认为，本文提出的模型在“安全性优先”和“误报可控”之间取得了更好的平衡，更适合作为工程部署时的默认候选方案。
'@

$finalSummary = @'
实验结果表明，本文方法在 1146 条测试样本上取得了召回率 0.9781、精确率 0.9571、F1 值 0.9675、ROC-AUC 0.9988 和 PR-AUC 0.9961 的结果，且仅出现 6 例漏检。与 TF-IDF + 逻辑回归、多项式朴素贝叶斯等基线模型相比，本文方法在综合性能和实际部署可接受度方面表现更优，说明“语义表示增强 + 轻量判别模型”这一技术路线具有较强的现实可行性。总体上看，本文研究达到了预期目标，即在保持较高识别准确性的同时，尽可能降低垃圾邮件漏检风险，并为后续系统扩展保留了较清晰的接口和方法基础。
'@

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
        @{ Prefix = "旨在设计并优化一种高召回率、高准确率的垃圾邮件检测算法"; NewText = $summaryIntro },
        @{ Prefix = "其中，τ为决策阈值。实验中采用τ=0.35"; NewText = $tauParagraph },
        @{ Prefix = "在本文实验中，交叉验证折数设置为 3"; NewText = $cvParagraph },
        @{ Prefix = "为了全面评测所采用方法的效果"; NewText = $experimentDesign },
        @{ Prefix = "模型训练过程是："; NewText = $trainingFlow },
        @{ Prefix = "结合图 4-2，可以将本文训练过程进一步概括为五个阶段"; NewText = $trainingStages },
        @{ Prefix = "从表 4-1 可以看出"; NewText = $thresholdExplain },
        @{ Prefix = "由代码 4-2 可以看出"; NewText = $codeExplain },
        @{ Prefix = "在独立测试集中，方法共测试1146封邮件样本"; NewText = $testResult },
        @{ Prefix = "从错误分布来看，在测试集上模型共有17个误报以及两个漏检"; NewText = "" },
        @{ Prefix = "ROC-AUC以及PR-AUC的结果也说明"; NewText = $errorAndAuc },
        @{ Prefix = "从表 5-3 与图 5-2 可以看出"; NewText = $camouflageAnalysis },
        @{ Prefix = "结合典型个案可进一步理解模型的行为边界。真阳性样本中，一封带有商业推广语义"; NewText = $typicalCase },
        @{ Prefix = "TF-IDF + 逻辑回归在召回率上达到 1.0000"; NewText = $baselineParagraph },
        @{ Prefix = "多项式朴素贝叶斯在三项主要指标上的表现整体较为稳定"; NewText = $nbParagraph },
        @{ Prefix = "实验结果表明，在1146个测试样本中得到召回率为0.9927"; NewText = $finalSummary }
    )

    foreach ($update in $paragraphUpdates) {
        [void](Set-ParagraphByPrefix -Document $document -Prefix $update.Prefix -NewText $update.NewText)
    }

    $thresholdTable = Find-TableByText -Document $document -Needle "预测为垃圾邮件数"
    $thresholdRows = @(
        @("阈值", "Recall", "Precision", "F1", "预测为垃圾邮件数"),
        @("0.10", "0.9927", "0.8831", "0.9347", "154"),
        @("0.15", "0.9854", "0.9060", "0.9441", "149"),
        @("0.20", "0.9854", "0.9184", "0.9507", "147"),
        @("0.25", "0.9854", "0.9310", "0.9574", "145"),
        @("0.30", "0.9854", "0.9507", "0.9677", "142"),
        @("0.35", "0.9854", "0.9643", "0.9747", "140"),
        @("0.40", "0.9854", "0.9643", "0.9747", "140"),
        @("0.45（本文取值）", "0.9854", "0.9783", "0.9818", "138"),
        @("0.50", "0.9854", "0.9783", "0.9818", "138"),
        @("0.55", "0.9854", "0.9783", "0.9818", "138"),
        @("0.60", "0.9854", "0.9854", "0.9854", "137"),
        @("0.65", "0.9854", "0.9854", "0.9854", "137"),
        @("0.70", "0.9854", "0.9926", "0.9890", "136"),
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

    $metricsTable = Find-TableByText -Document $document -Needle "指标名称"
    $metricsRows = @(
        @("指标名称", "分数 (阈值=0.45)", "说明"),
        @("Recall (召回率)", "0.9781", "衡量垃圾邮件被成功拦截的比例，整体保持较高水平"),
        @("Precision (精确率)", "0.9571", "衡量被拦截邮件中真实垃圾邮件所占比例"),
        @("F1-Score (F1值)", "0.9675", "精确率与召回率的综合平衡结果"),
        @("ROC-AUC", "0.9988", "衡量分类器整体排序与区分能力"),
        @("PR-AUC", "0.9961", "更适合反映不平衡样本条件下的正类识别质量")
    )
    for ($r = 1; $r -le $metricsRows.Count; $r++) {
        for ($c = 1; $c -le $metricsRows[$r - 1].Count; $c++) {
            Set-CellText -Table $metricsTable -Row $r -Column $c -Value $metricsRows[$r - 1][$c - 1]
        }
    }

    $confusionTable = Find-TableByText -Document $document -Needle '真实类别 \ 预测类别'
    $confusionRows = @(
        @("真实类别 \ 预测类别", "预测为正常 (Ham)", "预测为垃圾 (Spam)"),
        @("实际为正常 (Ham)", "860 (TN)", "12 (FP)"),
        @("实际为垃圾 (Spam)", "6 (FN)", "268 (TP)")
    )
    for ($r = 1; $r -le $confusionRows.Count; $r++) {
        for ($c = 1; $c -le $confusionRows[$r - 1].Count; $c++) {
            Set-CellText -Table $confusionTable -Row $r -Column $c -Value $confusionRows[$r - 1][$c - 1]
        }
    }

    $camouflageTable = Find-TableByText -Document $document -Needle "伪装类型"
    $camouflageRows = @(
        @("伪装类型", "样本数", "准确率", "Precision", "Recall"),
        @("常规文本", "831", "0.9904", "0.9719", "0.9830"),
        @("利益诱导伪装", "170", "0.9706", "0.9375", "0.9836"),
        @("身份冒充伪装", "87", "0.9770", "0.9545", "0.9545"),
        @("紧迫诱导伪装", "58", "0.9483", "0.8750", "0.9333")
    )
    for ($r = 1; $r -le $camouflageRows.Count; $r++) {
        for ($c = 1; $c -le $camouflageRows[$r - 1].Count; $c++) {
            Set-CellText -Table $camouflageTable -Row $r -Column $c -Value $camouflageRows[$r - 1][$c - 1]
        }
    }

    $modelTable = Find-TableByText -Document $document -Needle "词向量 + 逻辑回归"
    $modelRows = @(
        @("模型", "Recall", "Precision", "F1", "ROC-AUC", "PR-AUC"),
        @("词向量 + 逻辑回归（文本）", "0.9781", "0.9571", "0.9675", "0.9988", "0.9961"),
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
        else {
            Write-Warning "Figure file not found: $($item.Path)"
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
