# 场景：humanities_speculative（人文社科及思辨类论文）

版本：A

---

## 计算式细读的定位

- 论文把主题建模从大规模远读转向服务计算式细读，目标是在单部作品内部检验 LDA 的可解释性与可靠性。
  > places topic modelling in the service of computational close reading rather than distant reading

- 作者认为比喻语言、格律与声音模式会削弱词袋假设并常产生晦涩的主题词表，因此细读的解释性验证仍然必要。
  > Hence, interpretive validation through close reading remains essential.

- 案例为《叶甫盖尼·奥涅金》的意大利语译本，论文据此在小规模单作语料上检验无监督与有监督词汇结构是否收敛；具体研究问题与假设的完整表述需回到原文核对。

## LDA–sPLS–DA 混合流程

- 方法上把无监督 LDA 的概率主题与有监督稀疏 PLS-DA 的判别词结合为同一解释框架中的互补验证流程；sPLS–DA 的稀疏约束产生紧凑、主题专属的载荷，在不改变无监督主题结构的前提下锐化词汇核心。
  > the sparsity constraint of sPLS–DA yielded compact, theme-specific loadings—short lists of discriminant lemmas

- 作者把 Neff 用作主题数 K 的稳定性诊断，并据此判断应降低 K。
  > Neff serves effectively as a stability diagnostic in our study.

- 该流程的“互补”是设计上的分工：LDA 提供主题与文档—主题分布，sPLS–DA 以 LDA 主导主题为标签做判别，因此监督环节并非独立于无监督结果的验证。

## 叙事枢纽与枢纽卡片

- 表 1 的图注说，该表列出《叶甫盖尼·奥涅金》中选定的叙事枢纽及其对应章节与诗节范围（如 H1 为“叶甫盖尼生活中的典型一天”，(1, XV)–(1, XXVIII)）。
  > Selected list of narrative hubs in Evgenij Onegin, with corresponding chapter (ch.) and stanza ranges. ID Hub label Start (ch., stanza) End (ch., stanza) H1 A typical day in Evgenij’s life (1, XV) (1, XXVIII) H2 The friendship between Evgenij and the Poet (1, XLV) (1, L) H3 Tat’jana’s introduction (2, XXIV) (2, XXIX)

- 作者把“枢纽卡片”定位为量化主题模型输出与叙事结构之间的解释性界面。
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

- “叙事枢纽”由研究者依据情节显著性与连续诗节组先行划定，再与主题峰值对照，因此枢纽的切分本身是解释性选择而非模型输出。

## 诗节聚合与实词文档构建

- 预处理包括意大利语译本、OCR 校正、UDPipe 词形还原与词性整理，并把每 10–11 节聚合为 35 个文档、保留名词/专名/形容词形成文档—词项矩阵；作者称该分段使每篇文档内容词中位数为 165 个 token，足以产生稳健共现信号并保留文本内部动态。
  > our documents contained a median of 165 content-word tokens

- 作者强调把 LDA 应用于单部诗体小说语料需要谨慎的预处理决策。
  > Applying LDA topic modelling to a single-verse novel corpus requires careful preprocessing decisions.

- 按 10–11 节聚合意味着文档边界与诗节/章节边界并不严格对齐，主题在文档层面的分布是聚合后的产物，纵向地图的时间分辨率受此限制。

## 多链共识与 K=5 稳定性

- 作者优先考虑稳定性与语义清晰度，将主题数固定为 K = 5，并称该值产生了语义连贯且具有足够主题区分度的结果。
  > Privileging stability and semantic clarity, we therefore fixed K = 5 for all subsequent analyses.

- 表 2 的图注说，该表给出各主题的解释性标签、主导文档数 nk 与平均流行度 γ̄k（如 T3 Lyrical–sentimental effusion，nk=10，γ̄k=0.241）。
  > Topics with their interpretive label, per-topic dominant-document count nk, and mean prevalence ¯γk. Topic Label nk ¯γk T1 Natural & lyrical imagery 7 0.194 T2 Individual expectations & aspirations 8 0.196 T3 Lyrical–sentimental effusion 10 0.241 T4 Social & mundane milieu 5 0.176 T5 Feelings & social conventions 5 0

- K=5 的确定同时诉诸统计稳定性与研究者对语义清晰度的判断，后者不是可复现的量化标准，构成选择主题数时的解释性成分。

## sPLS–DA 监督探针

- 表 3 的图注说，该表报告按主题的 sPLS–DA 一对其余分类器交叉验证表现，含平均准确率、平衡准确率与分层随机基线（如 Natural & lyrical imagery：acc 0.88、bacc 0.81、acc0 0.72、bacc0 0.55）。
  > Cross-validated performance of sPLS–DA OvR classifiers by topic. Columns: mean accuracy (acc), balanced accuracy (bacc), and stratified random baselines (acc0, bacc0). Topic acc bacc acc0 bacc0 Natural & lyrical imagery 0.88 0.81 0.72 0.55 Individual expectations & aspirations 0.76 0.60 0.69 0.53 Lyrical–sentimental

- 图 3 的图注说，该图是 sPLS–DA 核心专属词与 LDA 高频词之间的交叉热图，对角线为同主题重叠、非对角线为跨主题重叠。
  > Cross-over heatmap between sPLS–DA core-exclusive lemmas and LDA top lem- mas. Diagonal values indicate within-theme overlap; off-diagonal values indicate cross-theme overlap. rhyme, whereas Evgenij’s letter consists of sixty iambic tetrameters with alternating rhyme. As each formally occupies a single stanza, the bl

- 由于分类标签来自 LDA 主导主题，高于随机基线的准确率说明判别词能复现主题归属，但不能独立证明这些主题对应文学意义上的叙事类别。

## 五主题的纵向叙事映射

- 图 2 的图注说，该图是跨文档的叙事地图，灰色带标出表 1 所述叙事枢纽。
  > Narrative map across documents. Grey bands mark the narrative hubs described in Table 1.

- 作者报告该主题在第一章后半出现明显峰值，对应叶甫盖尼经历深刻存在危机、叙述者以朋友身份直接对读者说话之处。
  > this theme shows distinct peaks in the second half of Chapter 1

- 作者报告塔季扬娜的信由“Lyrical–sentimental effusion”主题主导，其子主题为“Emotions”与“Dreams and ideals”。
  > Tat’jana’s letter (Table 4) is dominated by Lyrical–sentimental effusion

## 作为补充的计算式细读

- 作者收束为：混合主题建模方法（LDA 结合 sPLS–DA）在单部诗体小说语料的限制下仍能产生稳定且可解释的结果，其形式化并引导而非取代细读。

- 图 1 的图注说，该图展示各主题前 20 个词（按流行度加权），主题面板面积与其平均流行度成比例，词块面积与其主题内权重成比例，左侧为意大利语词元、右侧为英文释义。
  > Top 20 terms per topic (prevalence-weighted). Panel area per topic is proportional to its mean prevalence; tile area per lemma is proportional to its within-topic weight. Italian lemmas (left); English glosses (right).

- 论文承认词袋模型与单一译本等解释边界，因此结论的适用范围限于该译本与所设预处理流程，不能直接推广到俄语原文或其他译本。

## 结构之外的必要核对

- 核心问题：论文要回答的是单部诗体小说内部的主题模型能否产生稳定、可解释且与叙事结构对应的主题；该问题在第 1 步已有交代。

- 方法操作化：主题数、文档切分、词表与稳定性阈值等关键参数由研究者判断与诊断值共同确定，复现需依赖原文报告的具体设置，本回复未逐项核实。

- 隐含假设：主题的词汇凝聚度可充当叙事/情感单元的代理，且主题在文档上的峰值可对应情节节点；这一映射是解释性约定，论文未以独立标注加以检验。

- 局限：词袋模型忽略语序、格律与声音，且仅使用一部意大利语译本，跨语言与跨译本的稳健性未在本文结构中处理。

- 跨学科迁移：该 LDA–sPLS–DA 流程可设想迁移至其他长篇叙事或戏剧文本，但需重新确定文档切分与枢纽定义；此为待核研究假设，论文未作此论证。

- 库内联系：与计算式细读、主题模型稳定性评估相关的方法论文献的实质关系需核对原文参考文献与讨论部分，仅凭题录无法判断。

