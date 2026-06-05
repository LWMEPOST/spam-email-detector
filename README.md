# 垃圾邮件检测系统

## 项目介绍

本项目是一个垃圾邮件检测系统，基于文本清洗、邮件头解析、词向量特征、特征选择和逻辑回归模型实现垃圾邮件识别，支持训练、评估和在线推理流程。

## 技术栈

- Python
- scikit-learn
- pandas/numpy
- Word2Vec/文本特征工程
- 逻辑回归
- pytest

## 部署要求

- Python 3.9 或以上
- pip
- requirements.txt 中的依赖
- 可选：公开邮件数据集

## 运行流程

1. 执行 pip install -r requirements.txt 安装依赖。
2. 使用 main_catalog.py 查看或筛选数据集来源。
3. 准备训练数据并按配置文件设置路径。
4. 执行 python main_train.py 训练模型。
5. 执行 python main_infer.py 输入邮件文本进行推理。

## 项目结构

- configs：配置文件和数据集目录清单
- src/preprocess：文本清洗和邮件头解析
- src/features：特征提取和特征融合
- src/models：模型训练代码
- src/evaluation：评估与可视化
- tests：自动化测试

## 上传说明

本仓库只保留项目运行和二次开发所需的代码、配置、数据库脚本及少量必要静态资源。

以下内容不会上传：论文、答辩材料、临时文档、依赖目录、构建产物、压缩包、数据集、模型权重、视频、日志、本地工具包以及密钥配置。
