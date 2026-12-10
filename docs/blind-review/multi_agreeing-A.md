# 场景：multi_agreeing（多篇结论一致的论文）

版本：A

---

## 确立报告的核心判断：两篇不是同一战场上的两项证据

- 核心问题可表述为：匈牙利小说在句子层面的从句关系分布是否呈现可测的文体史，以及这种分布能否区分作者；论文在第 1 步与第 6 步已有交代。

- 核心问题可表述为：颂诗起源的“from A to B”套式在六种欧洲语言中如何把地名组织成可比较的想象地理；论文在第 1 步已有交代。

## 说明不可比的具体来源不是证据层级或严谨度差异，而是测量单位的不同构造方式

- 论文把“小说风格”的考察落到句子层面的从句关系分布上，而非词汇或叙事层面。

- 论文以150部小说为基础计算各类从句关系的相对频率，作为历史趋势取证的指标。
  > After identification, we can calculate the relative frequencies of each type of clause relationship

- 论文把“from place_a to place_b”套式界定为跨六种欧洲语言的想象地理对象，考察其跨度的类型、距离与方向。
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 作者报告各语料库中约七成公式描述较短跨度，并区分民族复兴传统的地方尺度与帝国文学的超长跨度及东西轴倾向。
  > approximately 70% of formulas in all corpora describing shorter spans

## 把可说的收窄到方法论元层面：两篇共享的是“形式特征可被计数并转成可比数值”这一操作

- 论文把功能词使用定位在意识与无意识之间，据此解释作者归属实验“成功但不完美”。
  > These words operate somewhere between the conscious and the unconscious levels

- 作者用“钟表指针”角度差的分布熵构造 borderness 指标：方向越集中，角度差分布越集中，熵越低，即越具边界性。
  > the more concentrated ‘A to B’ vectors are in a certain direction, the more concentrated the differences will be between their angles

- 把方向集中解释为边界性、方向分散解释为中心性，是作者对熵指标赋予的地理含义，属于方法上的操作化约定而非直接观测。

## 交代这一方法论汇合的代价：两篇都自承单位化会丢掉单位之外的结构

- 论文坦白该操作化带来误差与折中，结果只是近似的，不能完整反映小说整体结构。
  > Thus, the results are only approximate and do not reflect the structures of the novels in their entirety

- 作者把坐标选取与连线定位为“有希望的近似”，认为可通过抽样多条可能线路来验证，即使个别起点无帮助，总体方向仍可辨认。
  > All the coordinate-picking and line-drawing within this area remains a hopeful approximation, that can, nevertheless, be validated, when we start to sample multiple possible lines.

## 计量语料的规模与边界

- 整体格局：两篇都把文学史/想象地理压成可计数单位，但单位层级与边界划定不同：jcls-3582用句级切分与小说抽样，自承结果近似；jcls-4755用地名公式对与跨六语高频清单，方法步骤可复算。整体格局是『单位化换可统计性』，两篇均未覆盖单位之外的整体结构，合起来只能支撑单位层规律，不能支撑全称的文学史判断。

- 两篇都把宏大对象压成可计数单位，但压缩层级不同：句级切分（jcls-3582）保留句内关系类型，能统计原型关系从句、推断性并列、明喻随时间的频率；地名公式枚举（jcls-4755）把想象地理压成起点—终点对，能算方向集中度与borderness。前者单位多、内部结构复杂，后者单位少、组合语义清晰。这决定了两者可复现的环节不同：jcls-3582的复算依赖句法标注与关系类型判定，jcls-4755的复算依赖地名识别与角度熵计算。
（裁决：视角不同，强度 7/10；jcls-3582 以句级切分统计关系从句、并列、明喻的频率，jcls-4755 以地名起点—终点对计算方向集中度与 borderness；两者处理的是不同对象（句法关系 vs 地名向量），压缩层级不同但各自成立，不构成对同一构念的相反判断。）
（降级理由：relevance: 两篇分属小说风格史与诗歌想象地理，语料对象不同，对照只在操作化层面成立）
  > the more concentrated ‘A to B’ vectors are in a certain direction, the more concentrated the differences will be between their angles

- 边界划定方式一为抽样、一为清单式枚举。jcls-3582明确以150部小说做趋势、33部小说做聚类，并自承结果近似、不反映小说整体结构；jcls-4755则以跨六语语料库中最高频地点排表，把边界交给频率阈值。前者承认抽样损失篇章层结构，后者用频率截断换取可比较的跨语言清单。合起来看，两篇的『边界』都是研究者设定的，而非文本全集，引用其结论时须连同阈值一起交代。
（裁决：互补，强度 7/10；jcls-3582 以150部小说做趋势、33部做聚类并自承结果近似（p.15），jcls-4755 以跨六语最高频地点排表、用频率阈值划界；两者各自交代边界设定方式，覆盖对方没有的抽样/阈值细节，方向不对立。）
（降级理由：data sufficiency: jcls-4755未给出语料库总篇目或地名总数，边界规模无法核对）
  > Thus, the results are only approximate and do not reflect the structures of the novels in their entirety

- 可复算性上，jcls-4755把方法写成可执行步骤（取多次出现的地点、算角度差的循环绝对距离、拟合贝叶斯模型），读者能按式重跑；jcls-3582给出聚类方法与距离度量，但句级关系类型的判定标准在切片中未见，复算门槛更高。这意味着若要把两篇并置为『计量文学史』的证据链，jcls-4755更适合作为方法可复现的范例，jcls-3582更适合作为解释性结论的来源。
（裁决：证据不足以判定，强度 3/10；该对照称 jcls-3582 句级关系类型判定标准在切片中未见、复算门槛更高，但 evidence 为空，且未提供 jcls-3582 方法节的具体引文；无法核实其可复算性判断是否成立。）
（降级理由：methodological limitation: jcls-3582的关系类型编码规则未在切片中出现，无法判断复算难度；relevance: 可复算性判断基于切片而非全文方法节）

- 两篇共享同一风险：单位化会丢掉单位之外的结构。jcls-3582自己点明句级操作化使结果只是近似、不能反映小说整体结构；jcls-4755的公式枚举则把诗行位置效应排除在外，其模型只含地点类型、出现次数与语言数。合起来能支撑的判断是：这类计量研究给出的是单位层规律，而非作品整体或诗篇整体的规律，引用时不宜上推到『文学史』或『想象地理』的全称结论。
（裁决：互补，强度 8/10；jcls-3582 自承句级操作化使结果近似、不反映小说整体结构（p.15），jcls-4755 模型只含地点类型、出现次数与语言数（p.12），排除诗行位置效应；两者各自暴露单位化损失的不同侧面，合起来支撑“单位层规律而非整体规律”的判断，方向一致而非对立。）
（降级理由：relevance: jcls-4755未明言位置效应被舍弃，此点属推断）
  > Thus, the results are only approximate and do not reflect the structures of the novels in their entirety
  > entropy ~ location type * log(number of occurrences) + number of languages

## 形式约束的解释权重

- 整体格局：这批文献在形式约束的解释权重上呈两极：句法风格史让形式单位充当分析目标，结论限于描述层且自认近似；套式地理研究把诗律降为同质假设，转而用地点类型与频次建模，结论可外推但依赖未检验前提。两者可共同支撑“形式特征可量化比较”的方法论判断，却难以在内容选择层面互相印证。

- 两篇对形式单位的定位正好相反：句法风格史把句子当作风格史的基本观测单位，频率曲线与聚类本身就是结论（jcls-3582）；套式地理研究则把诗律约束降为一条“与其他约束无异”的假设，形式只是解释地名选择时的背景条件（jcls-4755）。这决定了两篇的结论处在不同层面——前者停在描述层，后者试图外推到内容选择层，因此不能直接互相印证。
（裁决：视角不同，强度 7/10；jcls-3582 把句子当作风格史基本观测单位、频率曲线与聚类即结论；jcls-4755 把诗律约束降为背景假设、形式只是解释地名选择的条件。两者对形式单位在解释链条中的位置定位不同，但看的是不同层面（描述层 vs 内容选择层），各自成立，不构成同一构念上的相反结论。）
（降级理由：relevance: 两篇分属不同语种、不同文类（小说 vs 诗歌套式），形式约束的可比性有限；adequacy: jcls-4755 的假设句在切片中被截断，无法看到完整限定条件）
  > works develop detailed, intricate relationships in complex sentences but draw attention to the artificiality or even absurdity of these relationships.

- 两篇都借助统计手段把形式特征转成可比数值——句法风格史用 loess 趋势线与 Ward 聚类，套式研究用角度差分布熵构造 borderness——但前者把数值当作风格史证据本身，后者把数值当作地理想象的代理指标。差别在于解释链条中数值的位置：一端是终点，一端是中转，合起来只能支撑“形式特征可量化比较”这一方法论判断，不足以支撑关于内容选择的实质结论。
（裁决：互补，强度 7/10；jcls-3582 用 loess 趋势线与 Ward 聚类把数值当风格史证据本身，jcls-4755 用角度差分布熵构造 borderness 把数值当地理想象代理指标；两者在解释链条中数值位置不同（终点 vs 中转），各覆盖对方没有的部分，合起来只支撑“形式特征可量化比较”的方法论判断。）
（降级理由：consistency: 两篇的量化对象（句法频率 vs 方向熵）性质不同，类比需谨慎）
  > the more concentrated ‘A to B’ vectors are in a certain direction, the more concentrated the differences will be between their angles

## 互补与视角不同

- 两篇都把宏大对象压成可计数单位，但压缩层级不同：句级切分（jcls-3582）保留句内关系类型，能统计原型关系从句、推断性并列、明喻随时间的频率；地名公式枚举（jcls-4755）把想象地理压成起点—终点对，能算方向集中度与borderness。前者单位多、内部结构复杂，后者单位少、组合语义清晰。这决定了两者可复现的环节不同：jcls-3582的复算依赖句法标注与关系类型判定，jcls-4755的复算依赖地名识别与角度熵计算。
（强度 7/10）
  > the more concentrated ‘A to B’ vectors are in a certain direction, the more concentrated the differences will be between their angles

- 边界划定方式一为抽样、一为清单式枚举。jcls-3582明确以150部小说做趋势、33部小说做聚类，并自承结果近似、不反映小说整体结构；jcls-4755则以跨六语语料库中最高频地点排表，把边界交给频率阈值。前者承认抽样损失篇章层结构，后者用频率截断换取可比较的跨语言清单。合起来看，两篇的『边界』都是研究者设定的，而非文本全集，引用其结论时须连同阈值一起交代。
（强度 7/10）
  > Thus, the results are only approximate and do not reflect the structures of the novels in their entirety

- 两篇共享同一风险：单位化会丢掉单位之外的结构。jcls-3582自己点明句级操作化使结果只是近似、不能反映小说整体结构；jcls-4755的公式枚举则把诗行位置效应排除在外，其模型只含地点类型、出现次数与语言数。合起来能支撑的判断是：这类计量研究给出的是单位层规律，而非作品整体或诗篇整体的规律，引用时不宜上推到『文学史』或『想象地理』的全称结论。
（强度 8/10）
  > Thus, the results are only approximate and do not reflect the structures of the novels in their entirety
  > entropy ~ location type * log(number of occurrences) + number of languages

- 两篇对形式单位的定位正好相反：句法风格史把句子当作风格史的基本观测单位，频率曲线与聚类本身就是结论（jcls-3582）；套式地理研究则把诗律约束降为一条“与其他约束无异”的假设，形式只是解释地名选择时的背景条件（jcls-4755）。这决定了两篇的结论处在不同层面——前者停在描述层，后者试图外推到内容选择层，因此不能直接互相印证。
（强度 7/10）
  > works develop detailed, intricate relationships in complex sentences but draw attention to the artificiality or even absurdity of these relationships.

- 两篇都借助统计手段把形式特征转成可比数值——句法风格史用 loess 趋势线与 Ward 聚类，套式研究用角度差分布熵构造 borderness——但前者把数值当作风格史证据本身，后者把数值当作地理想象的代理指标。差别在于解释链条中数值的位置：一端是终点，一端是中转，合起来只能支撑“形式特征可量化比较”这一方法论判断，不足以支撑关于内容选择的实质结论。
（强度 7/10）
  > the more concentrated ‘A to B’ vectors are in a certain direction, the more concentrated the differences will be between their angles

## 综合论证

- 这两篇文献无法在实质结论上互相支撑，只能在方法论层面拼成一个有限判断：把文学史或地理想象这类宏大对象转成可计数单位，是可行的，但单位化本身会设定结论的边界。jcls-3582 以句子为观测单位，用趋势与聚类描述匈牙利小说的句法风格史，并自承结果只是近似、不反映小说整体结构；jcls-4755 以“从A到B”套式的起点—终点对为观测单位，用角度集中度与熵刻画想象地理，把诗律约束降为背景假设。两者回答的是同一方法论问题的不同环节：前者示范“风格如何被切成可统计单位”，后者示范“空间想象如何被切成可统计向量”。合起来能支撑的判断是：这类计量研究给出的是单位层规律，而非作品整体或诗篇整体的规律；且两篇的数值在解释链条中位置不同——一端是结论本身，一端是内容选择的代理指标——因此不能互相印证实质发现。
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 【单位化与结论边界】两篇都把宏大对象压成可计数单位，并各自承认单位之外的结构被丢弃：句级切分使结果只是近似、不反映小说整体结构，套式枚举把诗行位置效应排除在模型之外。只有把两篇并置，才能看出“单位层规律不等于整体规律”不是单篇的偶然局限，而是这类计量设计的共同代价。
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 【数值在解释链中的位置】jcls-3582 把频率曲线与聚类当作风格史证据本身，数值即结论；jcls-4755 把角度熵当作地理想象的代理指标，数值是中转。合起来才能区分“描述层量化”与“代理层量化”，避免把后者外推为内容选择的实质结论。
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 【形式约束的权重差异】句法风格史把句子当作基本观测单位，形式即研究对象；套式研究把诗律约束降为“与其他约束无异”的假设，形式只是背景条件。两篇合起来显示：同一形式特征在不同研究设计中可被赋予完全不同的解释权重，因此不能直接互相印证。
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

## 证据缺口与待解问题

- 两篇的画像字段大量为空（jcls-3582 的 q/c/o/f/arg 缺失，jcls-4755 仅有问题、操作化与假设片段），缺少可比的样本量、语料边界与完整论证链。（为什么重要：没有这些字段，无法判断两篇的抽样与阈值是否可比，也无法把方法论并置升级为实质结论的互证。）
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 缺少对“单位之外结构”的直接测量：两篇都承认单位化丢失整体结构，但均未提供篇章层或诗篇层的对照分析。（为什么重要：若没有整体层对照，就无法评估单位层规律在多大程度上可上推为文学史或想象地理的全称结论。）
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 缺少跨语言、跨文类的共同语料框架：一篇是匈牙利小说单语历时，一篇是六语诗歌共时清单，二者没有共享的抽样或阈值标准。（为什么重要：没有共同框架，两篇的计量结果只能并列展示，不能合并为同一证据链。）
  > We sought to answer these questions by manual analysis of 100-sentence samples from the corpus with the help of linguist annotators.
  > The paper examines the imaginary geography of the poetic formula ‘from place_a to place_b’ across six European languages.

- 未解决：jcls-3582 的句级关系类型判定标准在切片中未见，复算门槛高于 jcls-4755 的可执行步骤；两篇的可复现性不可比。

- 未解决：两篇对形式约束的定位相反（研究对象 vs 背景假设），结论处在不同层面，不能直接互相印证。

