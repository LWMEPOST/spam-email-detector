from __future__ import annotations

import shutil
import time
from pathlib import Path

import win32com.client


DOC_PATH = Path(
    r"D:\桌面\修改论文\最新版 22172190_娄晓娟_信息安全_基于词向量与逻辑回归的垃圾邮件检测算法的设计与优化docx.docx"
)


def clean_text(text: str) -> str:
    if text is None:
        return ""
    return text.replace("\r", "").replace("\a", "").strip()


def main() -> None:
    backup = DOC_PATH.with_name(
        f"{DOC_PATH.stem}.cleanup-backup-{time.strftime('%Y%m%d-%H%M%S')}{DOC_PATH.suffix}"
    )
    shutil.copy2(DOC_PATH, backup)
    print(f"Backup created: {backup}")

    target_substr = "ROC-AUC 和 PR-AUC 的结果进一步说明"
    replacement = (
        "ROC-AUC 和 PR-AUC 的结果进一步说明，模型输出概率本身具有较好的排序能力。"
        "尤其是 PR-AUC 达到 0.9971，表明在类别不平衡条件下，模型对正类样本的区分仍然较为稳定。"
        "换言之，本文方法的优势并不只是“某一个固定阈值下碰巧表现较好”，而是在较大范围内都具备较强的概率判别能力。"
    )

    word = win32com.client.Dispatch("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    document = word.Documents.Open(str(DOC_PATH), False, False)
    try:
        updated = 0
        for para in document.Paragraphs:
            text = clean_text(para.Range.Text)
            if target_substr in text and "PR-AUC 达到 0.9961" in text:
                para.Range.Text = replacement + "\r"
                updated += 1
        document.Save()
        print(f"Updated paragraphs: {updated}")
    finally:
        document.Close(False)


if __name__ == "__main__":
    main()
