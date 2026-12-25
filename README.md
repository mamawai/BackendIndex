# Backend.Index

写后端，哪个 AI 最强？这个榜单只用独立实测的成绩，给现役大模型的后端能力排名。

- **排名**：总榜和三个维度（写代码、数据与系统、安全），能搜索、按厂商筛选，点表头就按那一列或那一项测试排序
- **对比**：最多四个模型放在一起看
- **性价比**：拖动预算，看这个价位该选谁
- **怎么算的**：权重、测试清单、没收的测试和原因

中英文、深浅色都支持。页面状态写在网址里，可以直接分享链接。

## 分数怎么来

1. **收什么**
   - 只收 9 个月内发布的模型。被厂商停用的、没对外发布的、已经有正式版的预览版，都不收。
   - 只收最近 90 天还在测新模型的测试。停更的、只有厂商自报成绩的、题目或判分有硬伤的不收。
   - 大机构、社区和个人维护的测试都收，标准一样。例如 Rails 基金会的 Agents on Rails、个人维护的 Bug Hunt Bench。
   - 只认测试方自己跑的，或第三方独立复测的成绩。测试方自家也做模型的，它给自家模型测的分不算。
   - 同一套题被几家各跑一遍，合起来只算一份证据。
2. **放到同一把尺子上**
   - 每项测试的难度、区分度、可靠程度，和每个模型的水平，从所有成绩里一起估出来（两参数 IRT，也就是考试里用来比较不同试卷的办法）。
   - 例子：在一项最好的模型也只通过 22% 的测试里多过几道题，比在人人 95% 的测试里多过几道更说明问题。
3. **每个维度打分**
   - 只看这个维度自己的测试，测试很少时会往模型的整体水平靠一点。
   - 分数 0 到 100，意思是：以这个水平把榜上所有测试都考一遍，平均能通过百分之多少。
4. **按固定权重相加**
   - 写代码 50%，数据与系统 35%，安全 15%，不能调。
   - 依据是两份开发者时间调查的平均（[IDC 2024](https://www.infoworld.com/article/3831759/developers-spend-most-of-their-time-not-coding-idc-report.html)、[Microsoft 2025](https://arxiv.org/abs/2502.15287)）。它们都不是专门针对后端的，也没有把数据库单列出来，只能算大致的依据。
   - 三个维度都考过才有名次。缺一科的，得分只算考过的两科，比例不变，标着"没考全"排在表里，不给名次。例：没考安全，写代码 70.5，数据与系统 67.2，得分就是 (70.5 × 50 + 67.2 × 35) ÷ 85 = 69.1。

每次更新都会自动检验：藏起一项测试，用其余的去猜两个模型谁在上面更好，再对答案。结果写进快照，也显示在"怎么算的"页面。

## 目录

```text
app/                    页面入口和样式
components/
  BackendIndexApp.tsx   页面切换、网址同步
  Skyline.tsx           首屏的夜景，每栋楼是一个模型，越高分越高
  Footer.tsx            页脚：同一座城的日出，去别的页面、更新日期、报告错误
  PartialScore.tsx      没考全的模型，得分是怎么算的
  LeaderboardView.tsx   排名表
  EvidenceDrawer.tsx    单个模型的详情
  CompareView.tsx       对比
  ParetoView.tsx        性价比
  MethodologyView.tsx   怎么算的
  Menus.tsx             下拉菜单（基于 Base UI）
  LabLogo.tsx           厂商标志
lib/                    类型、排序和格式化、中英文、网址状态，skyline.ts 负责画夜景
pipeline/
  config.py             三个维度和权重、收录规则、测试清单、没收的测试
  fetchers.py           每个数据源一个抓取函数
  normalizer.py         把各家写法不同的模型名对到一起
  irt_scorer.py         打分、误差、自动检验
  sync_and_score.py     入口，生成 data/snapshot.json
data/snapshot.json      页面读的数据
data/aa_archive.json    Artificial Analysis 见过的成绩。它一出新版就撤下旧版，删了这份就找不回来
```

## 本地运行

需要 Node.js 20 以上。

```bash
npm install
npm run dev      # http://localhost:3000
npm run lint     # 类型检查
npm run build
```

更新数据需要 Python 3.10 以上：

```bash
pip install numpy requests beautifulsoup4
python -X utf8 pipeline/sync_and_score.py             # 12 小时内抓过的用本地缓存
python -X utf8 pipeline/sync_and_score.py --refresh   # 全部重新抓
python -X utf8 pipeline/sync_and_score.py --offline   # 只用本地缓存
```

## 想改点什么

- **加一项测试**：在 `config.py` 登记名字、维度和说明，在 `fetchers.py` 写一个抓取函数并加进 `OFFICIAL_SOURCES`。
- **模型名对不上**：在 `normalizer.py` 的 `EXPLICIT_ALIASES` 里加一条。
- **模型停用了**：加进 `config.py` 的 `UNAVAILABLE`，写上出处。每次更新时，买不到的闭源模型会打印出来提醒核实。

成绩归各测试方所有，页面上每一项都链接到原网站。AIMultiple 的数据包声明为 CC BY-NC 4.0（不得商用，须署名），商用前请先确认。

厂商标志来自 [LobeHub Icons](https://github.com/lobehub/lobe-icons)（MIT 许可），商标归各家所有。
