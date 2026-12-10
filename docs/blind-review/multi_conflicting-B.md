# 场景：multi_conflicting（多篇结论相互冲突的论文）

版本：B

---

## 确立报告的问题不是「哪种方法更准」，而是两篇各自把效度锚在哪个文学范畴上

- 论文从经典文体计量特征清单不穷尽、嵌入编码不透明出发，提出要判定神经归属性能有多少可由已知文体信号解释、多少在其之外。
  > it remains unclear which aspects of literary style they encode

- 论文指出主题建模在计算文学研究中虽最突出、最常用，但迄今只用于探索语境而非辩护（假设检验）语境，由此提出正当性缺口。
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 核心问题：主题建模能否作为分析 aboutness（sujet 与 theme）的正当方法，而非仅作探索工具；论文在第 1 步已有交代。
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

## 刻画 jcls-4754 的效度检验路径：以分层文体特征为可解释基线

- 论文构建俄语29位作者5,800首、意大利语52位作者10,400首的诗歌语料，每位作者抽样200首。
  > Authors 29 52 Poems 5,800 10,400 Poems per author 200 200

- 所有归属实验使用逻辑回归分类器。
  > All attribution experiments use logistic regression.

- 方法操作化在第二、三步已有交代：双诗歌语料、逻辑回归归属、三路实验与逐层残差化瀑布。
  > All attribution experiments use logistic regression.

- 隐含假设：残差化后仍保留的准确率被解释为嵌入承载的“文体之外”信号，这要求可解释特征层足够覆盖已知文体信号；若特征层不完备，残差可能混入未被测量的文体维度。此为推断，需核对原文对特征层完备性的讨论。

## 刻画 jcls-91 的效度检验路径：把效度拆成操作化、内涵验证与外延验证三层

- 作者把主题建模对 aboutness 的适用性定位为有条件的近似，需以更精细的验证策略加以证实，这构成本文立题的核心主张。
  > topic modeling is, at best, an approximation to aboutness under certain conditions.

- 作者认为把加权词表解释为真正的主题表征至少隐含依赖三条公理（前理论概念、主题结构理论、词表可表征主题的一般理论），这是其提出验证需求的论证起点。
  > The use of topic modeling relies – at least implicitly – on the following three axioms in order to interpret lists of weighted words as genuine representations of aboutness

- 作者说明其操作化：对语料库全部文本，统计文本中属于某词表的已词形还原词数并除以文本总词元数，得到该词表的相对占比。
  > we calculated the relative share of this list by counting all lemmatized words of the text that are in the respective list and dividing by the sum of all word tokens in the text

- 作者指出加权词表只是对 sujet 的近似而非恰当表征，因此对任何 sujet 都既非充分也非必要条件。
  > sufficient nor necessary for any sujet in a strict sense because lists of weighted words are not the proper representation of sujet but rather an approximation.

- 作者论证对具有特定情节结构与整体 sujet 的文本类型（如 Western 或 Seafaring stories），主题模型识别的不是 fabula 而是 sujet，后者在特定体裁中与 fabula 相连。
  > topic modeling does not identify fabula but rather sujet, which are, however, connected to fabula in the case of specific genres.

- 作者报告两类统计方案：对正反两组样本的词表占比做 Welch t 检验，以及以主题/词表占比为自变量、质性标注为因变量做逻辑回归分类，并采用交叉验证与10,000次自助重抽样。
  > a t-test (here Welch’s t-test for samples with different variance) is calculated
  > a logistic regression algorithm, with cross-validation and a custom-made bootstrapping method with 10,000 iterations

## 把两种归因形态并置，说明它们不是真分歧而是不同视角

- 核心问题在第一步已有交代：判定神经归属性能有多少可由已知文体信号解释、多少在其之外。
  > it remains unclear which aspects of literary style they encode

- 作者提出验证是递归过程：反复比较定性概念的内涵与定量程序的内部结构，并据此调整参数。
  > recursive process that repeatedly compares the intension of the qualitative concept with the internal structure of the quantitative procedure and adjusts the parameters of that procedure based on such comparison

- 方法操作化：以词表相对占比为量化指标、以问卷式人工评价与标注者间一致性为内涵验证、以 Welch t 检验与逻辑回归为外延验证；论文在第 3、5 步已有交代。
  > we calculated the relative share of this list by counting all lemmatized words of the text that are in the respective list and dividing by the sum of all word tokens in the text

## 界定各自结论的适用边界，说明表面上的「方法失败」在两篇中分别被什么缓冲吸收

- 论文承认意大利语缺韵律标注、语料传统有限、字符n-gram只判别不解释，以及经典作家预训练暴露，将结论限定为表示分析而非未见作者泛化。

- 局限：意大利语缺韵律标注使韵律层仅俄语可用，跨语言比较在韵律维度上不对称；论文在第六步已有交代。

- 作者承认内部验证不充分、外延结果并非全部显著，并推断主题建模可能最适合操作化与 fabula 相关的 sujet，同时提出测试其他参数与模型。

- 作者在结论中表示，若后续研究能进一步验证，可为特定定量程序适用于分析一般性 aboutness 类型积累更强经验证据。
  > can be proved in further studies, stronger empirical evidence for the appropriateness of specific quantitative procedures for analyzing general types of aboutness can be gained.

## 方法效度检验路径

- 整体格局：两篇都把效度锚定在「计算输出对应文学范畴」上，但检验场不同：一篇以作者归属任务与分层文体特征残差化检验嵌入，一篇以人工判定的 sujet/theme 检验主题建模，并把验证分为操作化、内涵与外延三层。整体呈现「同一效度关切、两种检验对象」的格局，可互补但不可直接互证；共同缺口是效度仍主要由任务准确率或标注一致性定义，文学解释层面的有效性未被独立检验。

- 两篇都把「计算输出能否对应文学研究关心的范畴」当作效度核心，但检验对象不同：作者归属研究（jcls-4754）把效度落在作者身份上，用分层文体特征对嵌入做渐进残差化，看归属准确率有多少能被已知文体信号吸收；主题建模研究（jcls-91）把效度落在 sujet/theme 这一主题单位上，要求模型输出与人工判定的主题概念对齐。前者检验的是「身份可辨性」，后者检验的是「意义单位可复现性」，这决定了两者能支撑的判断类型不同：前者能说嵌入携带超出已知文体信号的作者信息，后者能说主题建模可进入辩护语境。
（裁决：视角不同，强度 7/10；jcls-4754 的效度检验对象是作者身份（分层文体特征对嵌入做渐进残差化），jcls-91 的效度检验对象是 sujet/theme 主题单位（模型输出与人工判定对齐）。两者看的是「计算输出对应文学范畴」这一共同问题的两个不同侧面，各自成立，不构成对同一构念的相反结论。）
（降级理由：relevance: 两篇的检验任务（作者归属 vs 主题判定）不同，对照属类比而非同一效度标准）

- 效度被拆成多层的做法只见于主题建模研究：jcls-91 明确区分操作化、解释性（内涵）验证与外延验证，并称外延验证是最重要的验证关系，还按客观主义/视角主义区分不同研究旨趣下标注规范的要求。作者归属研究（jcls-4754）的效度则是单轴的——残差化后剩余多少准确率。前者为「计算输出对应文学范畴」提供了可分层问责的框架，后者只给出一个可解释比例，这使 jcls-91 更能回应「方法在文学解释上是否有效」的质疑。
（裁决：视角不同，强度 6/10；jcls-91 把效度分为操作化、解释性验证与外延验证多层，jcls-4754 采用单轴残差化比例。这是对效度检验框架的不同组织方式，而非对同一效度判断的互斥结论；「jcls-91 更能回应质疑」是评价性推断，不是两文结论相反。）
（降级理由：data sufficiency: jcls-4754 侧仅有残差化与探针表，未见其对解释有效性的分层讨论）

- 两篇都承认效度检验有边界，但边界位置不同。作者归属研究（jcls-4754）的边界是文本长度：单首诗归属性能（俄语约61%、意大利语67–79%）被明确称为长度造成的下界，且韵律特征仅俄语有专家标注，跨语种可比性受限；主题建模研究（jcls-91）的边界是概念消歧与标注规则，如浪漫爱情依 Luhmann (1982) 消歧后转为约100部中篇小说的标注规则。前者把效度缺口归于数据规模，后者归于概念操作化，这直接影响两篇结论可外推的范围。
（裁决：互补，强度 7/10；jcls-4754 把效度边界归于文本长度（单首诗约61%/67–79%为长度下界）与跨语种标注缺失，jcls-91 把边界归于概念消歧与标注规则（如浪漫爱情依 Luhmann 1982 消歧）。两者各覆盖对方没有的边界类型，方向不对立。）
（降级理由：data sufficiency: jcls-91 外延验证的具体准确率与显著性数值未在文字层给出）

- 两篇合起来能支撑的判断是：计算方法的效度必须相对于某个文学范畴来界定，且该范畴须有可操作的金标准。jcls-4754 用分层文体特征作金标准解释嵌入，jcls-91 用人工判定的 sujet/theme 作金标准检验主题建模。但两者共同的缺口在于：效度若只由任务准确率或与人工标注的一致性定义，方法在文学解释上的有效性仍未被检验——jcls-4754 的残差化只说明「还剩多少不可解释」，jcls-91 虽提出解释性验证，其外延评估仍以与人工标注比对为主。
（裁决：互补，强度 6/10；该对照本身是综合判断：jcls-4754 以分层文体特征为金标准解释嵌入，jcls-91 以人工判定 sujet/theme 为金标准检验主题建模，两者合起来支撑「效度须相对于某文学范畴界定」；共同缺口（解释有效性未被检验）是两文各自局限的叠加，不是相互冲突。）
（降级理由：relevance: 「文学解释有效性未被检验」是对两篇共同缺口的推断，两篇均未直接陈述此点）

## 残余误差的归因方式

- 整体格局：两篇都把残余/不一致显式归因，但方向相反：jcls-4754 归给嵌入编码与文本长度，属方法层，作者自陈为真实局限，因而保护文学概念、只削弱嵌入主张；jcls-91 归给验证程序与范畴操作化，并上升到发生/有效性的认识论区分，压力更易落到 sujet/theme 的可测性上。整体呈「技术残差 vs 方法论正当性缺口」的格局，二者互补但不可互证。

- 两篇都把「方法没解释的部分」当作要交代的对象，但落点不同：jcls-4754 用残差化瀑布把嵌入性能逐层扣减已知文体特征后剩下的部分直接称为分析的真实局限，即嵌入对作者特征的编码不透明；jcls-91 则把主题模型输出与 sujet/theme 判定的不一致放进「操作化—解释性验证—外延验证」的链条里，要求用定性概念的外延去比对定量结果。前者把残余归给表征，后者把不一致归给验证程序是否走完，这决定了两篇能否把方法失败转成文学论断：jcls-4754 的归因天然保护文学概念、只削弱嵌入主张；jcls-91 的归因则把压力放在范畴操作化上，一旦外延比对失败，被质疑的是 sujet/theme 能否被这样测量。
（裁决：视角不同，强度 6/10；jcls-4754 把残余误差归给嵌入表征不透明，jcls-91 把不一致归给验证程序/范畴操作化。这是对「方法未解释部分」的两种归因视角，各自成立，并非对同一误差来源的互斥判断。）
（降级理由：relevance: jcls-91 的外延验证具体结果未在文字层给出，无法判断不一致实际被归到哪一侧；data adequacy: 两篇均只有单条关键引文支撑归因表述）

- jcls-4754 的归因有量化抓手：残差化瀑布按特征层级逐步扣减，且属性探针显示语义属性（主题 81.3%）远高于韵律类（61.0%–65.1%），说明残余可被定位到具体特征族；jcls-91 的归因则是规范性的，主张主题建模迄今只用于探索而非辩护语境，因而必须先补验证步骤。一个把残余变成可测量的表征缺口，一个把不一致变成方法论的正当性缺口——前者能支撑「嵌入仍有未编码的文体信号」，后者只能支撑「主题建模用于假设检验前需验证」，两者合起来不足以对文学范畴本身下判断。
（裁决：互补，强度 7/10；jcls-4754 把残余变成可测量的表征缺口（残差化瀑布、属性探针语义81.3% vs 韵律61.0%–65.1%），jcls-91 把不一致变成方法论的正当性缺口（主题建模迄今只用于探索而非辩护语境）。两者各补对方没有的部分，合起来不足以对文学范畴本身下判断，方向不对立。）
（降级理由：data adequacy: jcls-91 未给出外延验证的准确率或显著性数值；relevance: 两篇任务不同（作者归属 vs 主题验证），归因可比性有限）

- 文本长度这一约束在 jcls-4754 里被明确当作性能下界来解释（单首诗约 61%/67–79%），属于把部分误差归给任务设定而非编码；这与该文把剩余残差归给嵌入编码形成内部两层归因。jcls-91 没有对应的任务设定层归因证据，其不一致只能落在验证程序或范畴操作化上。差别在于：jcls-4754 能把一部分「失败」推给输入长度而不伤及方法主张，jcls-91 缺少这种缓冲，任何不一致都直接压向 sujet/theme 的可测性。
（裁决：证据不足以判定，强度 3/10；该对照称 jcls-91「没有对应的任务设定层归因证据」，但输入未提供 jcls-91 关于文本长度或任务设定对性能影响的任何原文引文，无法核实其是否真的缺少这一层归因；jcls-4754 的长度下界归因与 jcls-91 的验证程序归因是否构成对照，材料不足。）
（降级理由：data adequacy: jcls-91 侧无对应证据，对照为单边；relevance: 长度下界与主题验证不一致非同质误差）

- jcls-91 把归因问题提升到认识论层面：区分发生与有效性，并用客观主义/视角主义两框架说明不同研究旨趣需要不同数据与标注规范。这意味着它把「模型与范畴不一致」部分归给研究框架选择，而非单纯模型缺陷；jcls-4754 没有这一层，其残差始终是表征层面的技术局限。若两篇合读，jcls-91 提供的是归因的元层框架，jcls-4754 提供的是可操作的残差分解，二者互补但不能互相验证。
（裁决：互补，强度 6/10；jcls-91 提供归因的元层框架（发生与有效性之分、客观主义/视角主义），jcls-4754 提供可操作的残差分解。两者是框架层与操作层的互补，对照本身也承认「互补但不能互相验证」，不构成分歧。）
（降级理由：relevance: 认识论框架与残差分解属不同论证层次，直接对照有跨度；data adequacy: 仅凭图注与短引文，无法确认作者是否明确把不一致归给框架选择）

## 互补与视角不同

- 两篇都把「计算输出能否对应文学研究关心的范畴」当作效度核心，但检验对象不同：作者归属研究（jcls-4754）把效度落在作者身份上，用分层文体特征对嵌入做渐进残差化，看归属准确率有多少能被已知文体信号吸收；主题建模研究（jcls-91）把效度落在 sujet/theme 这一主题单位上，要求模型输出与人工判定的主题概念对齐。前者检验的是「身份可辨性」，后者检验的是「意义单位可复现性」，这决定了两者能支撑的判断类型不同：前者能说嵌入携带超出已知文体信号的作者信息，后者能说主题建模可进入辩护语境。
（强度 7/10）

- 效度被拆成多层的做法只见于主题建模研究：jcls-91 明确区分操作化、解释性（内涵）验证与外延验证，并称外延验证是最重要的验证关系，还按客观主义/视角主义区分不同研究旨趣下标注规范的要求。作者归属研究（jcls-4754）的效度则是单轴的——残差化后剩余多少准确率。前者为「计算输出对应文学范畴」提供了可分层问责的框架，后者只给出一个可解释比例，这使 jcls-91 更能回应「方法在文学解释上是否有效」的质疑。
（强度 6/10）

- 两篇都承认效度检验有边界，但边界位置不同。作者归属研究（jcls-4754）的边界是文本长度：单首诗归属性能（俄语约61%、意大利语67–79%）被明确称为长度造成的下界，且韵律特征仅俄语有专家标注，跨语种可比性受限；主题建模研究（jcls-91）的边界是概念消歧与标注规则，如浪漫爱情依 Luhmann (1982) 消歧后转为约100部中篇小说的标注规则。前者把效度缺口归于数据规模，后者归于概念操作化，这直接影响两篇结论可外推的范围。
（强度 7/10）

- 两篇合起来能支撑的判断是：计算方法的效度必须相对于某个文学范畴来界定，且该范畴须有可操作的金标准。jcls-4754 用分层文体特征作金标准解释嵌入，jcls-91 用人工判定的 sujet/theme 作金标准检验主题建模。但两者共同的缺口在于：效度若只由任务准确率或与人工标注的一致性定义，方法在文学解释上的有效性仍未被检验——jcls-4754 的残差化只说明「还剩多少不可解释」，jcls-91 虽提出解释性验证，其外延评估仍以与人工标注比对为主。
（强度 6/10）

- 两篇都把「方法没解释的部分」当作要交代的对象，但落点不同：jcls-4754 用残差化瀑布把嵌入性能逐层扣减已知文体特征后剩下的部分直接称为分析的真实局限，即嵌入对作者特征的编码不透明；jcls-91 则把主题模型输出与 sujet/theme 判定的不一致放进「操作化—解释性验证—外延验证」的链条里，要求用定性概念的外延去比对定量结果。前者把残余归给表征，后者把不一致归给验证程序是否走完，这决定了两篇能否把方法失败转成文学论断：jcls-4754 的归因天然保护文学概念、只削弱嵌入主张；jcls-91 的归因则把压力放在范畴操作化上，一旦外延比对失败，被质疑的是 sujet/theme 能否被这样测量。
（强度 6/10）

- jcls-4754 的归因有量化抓手：残差化瀑布按特征层级逐步扣减，且属性探针显示语义属性（主题 81.3%）远高于韵律类（61.0%–65.1%），说明残余可被定位到具体特征族；jcls-91 的归因则是规范性的，主张主题建模迄今只用于探索而非辩护语境，因而必须先补验证步骤。一个把残余变成可测量的表征缺口，一个把不一致变成方法论的正当性缺口——前者能支撑「嵌入仍有未编码的文体信号」，后者只能支撑「主题建模用于假设检验前需验证」，两者合起来不足以对文学范畴本身下判断。
（强度 7/10）

- jcls-91 把归因问题提升到认识论层面：区分发生与有效性，并用客观主义/视角主义两框架说明不同研究旨趣需要不同数据与标注规范。这意味着它把「模型与范畴不一致」部分归给研究框架选择，而非单纯模型缺陷；jcls-4754 没有这一层，其残差始终是表征层面的技术局限。若两篇合读，jcls-91 提供的是归因的元层框架，jcls-4754 提供的是可操作的残差分解，二者互补但不能互相验证。
（强度 6/10）

## 综合论证

- 这两篇文献合起来支撑的论证是：计算文学研究的方法效度必须相对于某个文学范畴来界定，而范畴不同，可问责的层次也不同。jcls-4754 把效度落在作者身份上，用分层文体特征对嵌入做渐进残差化，把「方法没解释的部分」定位到具体特征族与文本长度，因而能支撑「嵌入携带超出已知文体信号的作者信息」这类表征层面的判断；jcls-91 把效度落在 sujet/theme 这一意义单位上，把操作化、解释性验证与外延验证拆成可分层问责的链条，因而能支撑「主题建模进入辩护语境前需完成验证」这类方法论正当性判断。两者不是互相印证，而是分别回答「身份可辨性」与「意义单位可复现性」两个不同问题：前者把残余归给表征，后者把不一致归给验证程序与范畴操作化。合读才能看出，计算方法的效度主张总是相对于金标准成立的——金标准是已知文体特征还是人工判定的主题概念，决定了失败时被质疑的是模型还是范畴本身。
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 【效度相对于范畴】两篇都把「计算输出能否对应文学研究关心的范畴」当作效度核心，但范畴不同：一篇是作者身份，一篇是 sujet/theme。只有合起来才能看出效度不是方法的固有属性，而是方法—范畴配对的性质，因此单篇的效度结论不能直接迁移到另一任务。
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 【残余误差的归因分层】两篇都交代「方法没解释的部分」，但归因落点不同：一篇用残差化瀑布把剩余准确率定位到特征族与文本长度，归给表征；一篇把模型与人工判定的不一致放进操作化—解释性—外延验证链条，归给验证程序。合读才能区分「表征缺口」与「正当性缺口」两类失败。
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 【金标准决定问责对象】两篇各自依赖一个金标准：已知文体特征、人工判定的主题概念。合起来可见，金标准的选择决定了失败时压力落在模型还是范畴可测性上——这是单篇无法呈现的比较性结论。
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

## 证据缺口与待解问题

- 缺少对「文学解释有效性」本身的直接检验：两篇的效度都以任务准确率或与人工标注的一致性为终点，没有覆盖计算输出进入实际文学阐释后被同行接受或反驳的环节。（为什么重要：若效度只由与金标准的一致性定义，就无法判断方法在文学解释上是否真的有效，只能判断它是否复现了既有标注。）
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 缺少跨任务、跨语种的共同基准：一篇限于俄语与意大利语诗歌的作者归属，一篇限于 sujet/theme 的主题建模验证，没有共享的数据集、标注规范或评价指标。（为什么重要：没有共同基准，两篇的效度结论无法互相校准，也无法判断某一任务的效度缺口是否在另一任务中同样存在。）
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 缺少对文本规模与概念消歧两类边界的系统比较：一篇把边界归于单首诗的长度，一篇归于概念操作化与标注规则，但没有研究同时变动这两个因素。（为什么重要：边界位置不同直接决定结论可外推的范围，缺少同时考察就无法判断哪类边界更限制文学研究中的实际使用。）
  > it remains unclear which aspects of literary style they encode
  > topic modeling is the most prominent and popular technique. We maintain, however, that this procedure is used only in the context of exploration up to date, but not in the context of justification.

- 未解决：jcls-4754 把部分误差归给单首诗长度这一任务设定，jcls-91 缺少对应的任务设定层归因证据，其不一致只能落在验证程序或范畴操作化上；该维度裁决为证据不足，两篇在这一层的归因不可比。

- 未解决：两篇的效度检验路径被裁决为不同视角：一篇检验身份可辨性、单轴残差化，一篇检验意义单位可复现性、分层验证；因此不能把一方的效度结论当作对另一方的支持或反驳，二者不可比。

