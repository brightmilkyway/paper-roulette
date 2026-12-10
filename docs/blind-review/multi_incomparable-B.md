# 场景：multi_incomparable（对象与方法不同、可比性有限的论文）

版本：B

---

## 确立报告的前提：这批文献不构成同一战场，因此报告的任务是划定可比性边界而非汇总结论

- 论文把研究对象定位为SEIR模型在给定初态下的确定性演化，目标是给出峰值、渐近值与特征时间的解析表达式，而非预测真实疫情。
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations

- 论文以“用计算情感分析研究芬兰文学经典能学到什么”为出发点，设定比较设计：以质性细读为基线，检验计算情感检测的可用性，并检验传统作者风格描述是否会在量化输出中显现。
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?

- 论文把主题建模从大规模远读转向服务计算式细读，目标是在单部作品内部检验 LDA 的可解释性与可靠性。
  > places topic modelling in the service of computational close reading rather than distant reading

## 说明为什么四篇不能并列：以各篇自述的研究目标为证据

- 论文把研究对象定位为SEIR模型在给定初态下的确定性演化，目标是给出峰值、渐近值与特征时间的解析表达式，而非预测真实疫情。
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations

- 作者给出的论证路线是：先回顾SEIR模型，再研究线性指数增长与衰减机制，随后在r>1的自由传播情形研究非线性机制，并用绝热消去衰减模式得到约化模型。
  > We approximate the exact model of equations by a reduced model where the decaying mode is adiabatically eliminated.
  > in sec. IV we investigate the nonlinear regime in the free spread evolution with r > 1

- 论文以“用计算情感分析研究芬兰文学经典能学到什么”为出发点，设定比较设计：以质性细读为基线，检验计算情感检测的可用性，并检验传统作者风格描述是否会在量化输出中显现。
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?

- 论文把主题建模从大规模远读转向服务计算式细读，目标是在单部作品内部检验 LDA 的可解释性与可靠性。
  > places topic modelling in the service of computational close reading rather than distant reading

## 在两篇计算文学研究之间展开唯一有实质意义的对照：它们如何为计算输出附加可信度条件

- 论文以“用计算情感分析研究芬兰文学经典能学到什么”为出发点，设定比较设计：以质性细读为基线，检验计算情感检测的可用性，并检验传统作者风格描述是否会在量化输出中显现。
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?

- 方法上把无监督 LDA 的概率主题与有监督稀疏 PLS-DA 的判别词结合为同一解释框架中的互补验证流程；sPLS–DA 的稀疏约束产生紧凑、主题专属的载荷，在不改变无监督主题结构的前提下锐化词汇核心。
  > the sparsity constraint of sPLS–DA yielded compact, theme-specific loadings—short lists of discriminant lemmas

- 作者把 Neff 用作主题数 K 的稳定性诊断，并据此判断应降低 K。
  > Neff serves effectively as a stability diagnostic in our study.

## 交代两篇计算文学研究共同承认的解释力上限，避免把方法演示读成实质结论

- 作者限定词典方法的解释力：情感关联词是情动叙事的重要成分，但只是文本中情感与情动表达的一部分，因此词表输出不能等同于完整的情感表达。
  > although emotion-associated words are an important component in constructing affective narratives, they are only a part of how emotions and affect are expressed in text

- 作者把语料库语言学的基础查询定位为定性研究的起点，而非文学分析的终点，这为其后引入词典与词嵌入的层次化路线作铺垫。
  > These approaches are perhaps not always useful to literary scholars, but can serve as a base when starting a qualitative study

- 作者认为比喻语言、格律与声音模式会削弱词袋假设并常产生晦涩的主题词表，因此细读的解释性验证仍然必要。
  > Hence, interpretive validation through close reading remains essential.

## 说明其余篇目为何只能作为取向参照而不能进入比较，尤其避免把工程指标误读为解释性证据

- 模型把总人口划分为易感S、暴露E、感染I、康复R与死亡D五个状态，并定义累计感染C=E+I+R+D。
  > S(t), E(t), I(t), R(t) and D(t) respectively represent the number of individuals in the susceptible, exposed, infectious, recovered and death states
  > the cumulative population C is C = E + I + R + D

- 模型参数化包括再生数r、暴露期平均时长τE=1/γ1、感染期平均时长τI=1/γ2以及病死比例p。
  > either by recovering (R) or dying (D) with a mean case fatality proportion p

## 计算方法的可解释性

- 整体格局：四篇在“方法输出是否需被人读懂”上分层：SEIR 解析解与 LDA 主题模型都追求可读产物，但前者可读的是方程参数、后者是词簇与标签，验证路径分别是数值对照与交叉验证；文学计算那篇以简单方法产出可展示曲线并承认需人工承接；微调那篇以效率与性能指标为主，可解释性不适用。合起来只能支撑“可解释性是多形态的、需按方法类型分别界定”这一较弱判断。

- 两篇都声称输出“可读”，但可读的对象不同：SEIR 解析解可读的是方程参数与特征时间，读者据以理解传播机制；LDA 主题模型可读的是词簇与解释性标签，读者据以理解叙事主题。前者把可解释性寄托在数学形式的透明上，后者寄托在语义标签的贴切上，因此“读懂”在两文中不是同一种检验——解析式靠与数值解对照验证，主题模型则要靠交叉验证分类表现与人工阐释来支撑。
（裁决：视角不同，强度 7/10；2012.13792 的可解释性落在解析式与数值解对照（dim1#4 引文 p.11 绝热消去条件），2603.19940 落在主题词簇与枢纽卡片的语义贴切（p.10 引文）。两者对“可读”的检验对象分别是数学形式与语义标签，属同一议题的两个侧面，各自成立，不构成互斥判断。）
（降级理由：relevance: 两文分属流行病建模与文学主题分析，可解释性诉求的可比性有限）

- 对“可读中间产物”的依赖程度差别明显。文学计算那篇把简单方法产出的情感曲线当作可与细读对话的证据，同时明说较大语义单位仍需人工分析，等于承认可读产物只是半成品；主题模型那篇则进一步把主题输出包装成“解释性界面”的枢纽卡片，主动设计人机之间的读解接口。前者是被动承认局限，后者是主动构造可读层，这决定了二者对方法可靠性的举证方式不同。
（裁决：互补，强度 7/10；2406.01021 p.12 自承较大语义单位仍需人工分析，是被动承认局限；2603.19940 p.10 把枢纽卡片主动设计为解释性界面。两者各覆盖对方没有的部分（局限声明 vs 界面构造），方向不对立。）
（降级理由：data adequacy: 2406.01021 仅有少量切片支撑其可解释性立场）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

- 微调那篇几乎不把“人能读懂”作为方法目标：它的中间产物是准确率、时间、参数量与核矩阵特征值谱，评价标准是效率与性能是否可比甚至更优。这与前三篇形成取向上的断裂——前三篇的方法输出需要被人阅读和解释，而这里的输出主要供实验比较。若把这批文献合起来谈“可解释性”，必须注意 RoCoFT 属于不适用而非弱可解释，否则会把工程指标误读为解释性证据。
（裁决：不可比，强度 8/10；对照本身已指出 RoCoFT 属“不适用而非弱可解释”，即承认对象不对齐；2410.10075 的评价标准是效率与性能可比性，与另两篇的“可读”目标不同层。）
（不可比的原因：对象不同：2410.10075 的中间产物是准确率、时间、参数量与核矩阵谱，属工程性能指标；2012.13792 与 2603.19940 的输出是供人阅读的方程与主题标签，属解释性产物，二者不在同一“可解释性”概念下。）
（降级理由：relevance: 2410.10075 的切片未直接讨论可解释性，取向判断基于其报告指标类型）

- 解析解那篇的可解释性有明确适用边界：绝热消去依赖 |λ−|≫λ+，即 r−1 较小，作者自己把解析式的可信度系于参数区间。这提示“可读的方程”并不等于“处处可用的解释”，其可解释性强弱随参数条件变化；相比之下主题模型那篇用交叉验证与随机基线来界定主题的可信度，两者都在为可读输出附加条件，但条件分别落在参数域与统计表现上。
（裁决：视角不同，强度 7/10；2012.13792 p.11 把解析式可信度系于 r−1 小（参数域条件），2603.19940 用交叉验证与随机基线界定主题可信度（统计表现条件）。两者都在为可读输出附加条件，条件落在不同维度，属同一问题的两个侧面。）
（降级理由：methodological limitations: 2012.13792 的适用条件仅由单条切片支撑）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

## 单案例深描的野心

- 整体格局：四篇都把分析单位收缩到单一对象，但为单案例辩护的方式分三路：2603.19940 以“界定良好的单文本”为方法可靠性测试场并配交叉验证基线；2406.01021 以质性细读为基线、自承大语义单位仍需人工；2012.13792 靠解析式与显式适用条件（r−1 较小）界定范围；2410.10075 靠多任务基准与秩扫描外推效率结论。整体呈现“单案例+附加论证层”的格局，深描本身不足以支撑普适判断。

- 把分析单位压到一部作品时，2603.19940 的辩护方式是“界定良好的单一文本”本身即测试对象：它检验LDA在单文本内是否仍具信息量与可靠性，并用交叉验证准确率对照分层随机基线（如 Natural & lyrical imagery：acc 0.88、bacc 0.81、acc0 0.72、bacc0 0.55）。这与 2406.01021 形成对照：后者以芬兰小说经典为语料，把计算情感输出与质性细读并置，并自承“较大语义单位在叙事连续体中的作用仍需人工分析”。差别在于前者把单文本当作方法有效性的检验场，后者把计算当作细读的补充证据；这意味着“单案例能否推广”在两者那里被替换成了不同问题——一个是方法在单文本内是否可靠，一个是方法能否增益解释。
（裁决：视角不同，强度 7/10；2603.19940 把单文本当作方法有效性检验场（交叉验证准确率对分层随机基线），2406.01021 p.12 把计算当作细读补充并自承大语义单位需人工分析。两者对“单案例”提出的问题不同（方法可靠性 vs 解释增益），各自成立。）
（降级理由：relevance: 两篇的“单案例”分属单部作品与多部经典语料，可比性有限；adequacy: 2406.01021 的语料规模与选篇标准在切片中未给出）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.

- 2012.13792 的单案例辩护走的是参数化路线：它不声称预测某次真实疫情，而是给出SEIR自由传播阶段峰值、渐近值与特征时间的解析式，并用 r=1.5、p=0.01、E(0)=10、I(0)=0、N=6·10⁷ 的数值解对照。其可迁移性挂在条件上——绝热消去依赖 |λ−|≫λ+，即 r−1 较小。这与 2410.10075 在模型/任务层面做效率验证的路数不同：后者以多任务基准和秩扫描（r=1、r=2 低秩下 RoCoFT 在训练时间与参数效率上优于 LoRA）来支撑结论。前者靠解析条件界定适用范围，后者靠跨任务复现来支撑；这意味着“单案例的一般性”可以来自显式适用条件，也可以来自任务多样性，两者对“越界是否失效”的交代方式完全不同。
（裁决：不可比，强度 8/10；对照自身已说明前者靠解析条件界定适用范围、后者靠跨任务复现支撑，二者对“越界是否失效”的交代方式不同，属不同领域的方法论，不构成同一判断的冲突。）
（不可比的原因：对象与尺度不同：2012.13792 是流行病学 SEIR 模型的解析式与适用条件（p.11 绝热消去），2410.10075 是 NLP 微调方案在多任务基准上的效率比较，领域、被测对象与一般性来源均不可对齐。）
（降级理由：relevance: 疫情建模与PEFT微调属不同领域，“单案例”含义不可直接对齐；consistency: 2410.10075 的基准结果来自表格图注，未读取完整实验设置）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

- 两篇计算文学研究都把“解释性界面”当作单案例通向一般结论的中介，但中介物不同。2603.19940 用“枢纽卡片”作为量化主题模型输出与叙事结构之间的解释性界面，并以叙事地图标出叙事枢纽；2406.01021 则让计算情感曲线直接支撑具体作品解读（如《铁路》结尾“喜悦”略升，太阳、家、天堂等词唤起喜悦）。前者把解释权交给可复核的中间层，后者把计算输出当作解读证据；这意味着单案例深描若要产生可迁移知识，关键不在于样本数，而在于是否留下可被他人重走的解释路径。
（裁决：视角不同，强度 6/10；2603.19940 p.10 以枢纽卡片作解释性界面，2406.01021 p.11 以情感曲线直接支撑《铁路》结尾解读。两者都把解释性界面当作单案例通向一般结论的中介，但中介物不同（可复核中间层 vs 计算输出作证据），属同一议题的两个侧面。）
（降级理由：adequacy: “解释性界面”在 2406.01021 一侧无对应术语，属跨文比较推断；relevance: 两篇的方法目标（主题建模 vs 情感分析）不同）
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-
  > the computational reading which shows a slight rise in joy in the end: words such as aurinko (the sun), koti (home), and taivas (heaven) evoke joy

- 单案例收缩的代价在 2406.01021 中被作者自己点破：情感强度不等于叙事强度，较大语义单位仍需人工分析。这条自陈使该文的单案例更像“方法可用性演示”而非“可推广结论”。相比之下，2603.19940 用交叉验证与随机基线把单文本内的可靠性量化，2410.10075 用多任务基准把效率结论外推。三篇合起来提示：单案例研究若要支撑一般判断，通常需要额外一层——适用条件、基线对照或跨任务复现——而非仅靠深描本身。
（裁决：互补，强度 7/10；2406.01021 p.12 自陈情感强度不等于叙事强度，暴露单案例深描的代价；2603.19940 用交叉验证与随机基线、2410.10075 用多任务基准补上“额外一层”。三者各补对方没有的部分，合成“单案例需额外一层支撑”的判断，方向不对立。）
（降级理由：relevance: 三篇分属文学计算与机器学习效率，合并判断跨度较大）
  > emotional intensity does not necessarily equate to narrative intensity

## 方法演示与假设检验的分野

- 整体格局：四篇分属三种论证类型：2012.13792 为构造型（解析表达式成立即成功），2406.01021 为展示型（流程可用即成功），2410.10075 与 2603.19940 为检验型（须相对基准或基线显出增益）。展示型的“能跑通”与检验型的“被支持”不可换算，合并比较时最易把方法可用误读为假设获证。

- 以“展示简单方法可用”为目标的芬兰小说情感分析（2406.01021），其成功标准是流程能跑通并给出可解读输出，作者自己承认情感强度不等于叙事强度、较大语义单位仍需人工分析；而普希金《叶甫盖尼·奥涅金》的主题建模研究（2603.19940）把目标写成检验LDA在单部作品内是否仍有信息量与可靠性，并给出交叉验证准确率与分层随机基线的对照。前者“能跑”即算达成，后者必须相对基线显出增益，两者对证据的要求不在同一层级。
（裁决：视角不同，强度 7/10；2406.01021 p.12 以流程跑通与可解读输出为成功标准并自承局限，2603.19940 以交叉验证准确率对分层随机基线的增益为成功标准。两者对“方法演示”与“假设检验”的定位不同，属同一分野的两个侧面，非互斥结论。）
（降级理由：relevance: 2406.01021 的“展示”定位来自 aim 句，其检验成分（作者风格是否在量化输出中显现）在切片中证据不足）
  > emotional intensity does not necessarily equate to narrative intensity

- SEIR解析解论文（2012.13792）属于构造型：它不检验关于真实疫情的命题，而是推导峰值、渐近值与特征时间的闭式表达，再用数值解对照图验证；其成功标准是表达式在给定条件下成立。这与RoCoFT（2410.10075）那种“逼近基准到什么程度”的检验型目标不同——后者的结论天然带程度与条件，前者的结论是等式是否成立。把两者并列时，不能把“解析式与数值曲线吻合”读成“模型被数据验证”。
（裁决：不可比，强度 8/10；对照自身已指出前者结论是等式是否成立、后者结论带程度与条件，并提醒不能把“解析式与数值曲线吻合”读成“模型被数据验证”，即承认二者不可直接对齐。）
（不可比的原因：对象不同：2012.13792 是构造型推导（峰值、渐近值、特征时间的闭式表达，数值解对照），2410.10075 是检验型基准比较（逼近基准的程度），被测对象与成功标准不在同一层级。）
（降级理由：data adequacy: 2012.13792 的适用条件（r−1较小）只在方法段出现，未见到系统的精度边界分析）

- 两篇检验型研究的“检验”对象也不一样：RoCoFT（2410.10075）检验的是一种新微调方案相对LoRA与全参数基准的竞争力，结论落在训练时间、参数效率与准确率的比较上；2603.19940 检验的是既有方法（LDA）在受限语料上是否还可靠，结论落在主题可解释性与分类增益上。前者是方法竞赛，后者是方法适用性审查，合并时若都记作“方法有效”，会抹掉“新方法优于旧方法”与“旧方法在新场景仍可用”这两种完全不同的判断。
（裁决：视角不同，强度 7/10；2410.10075 检验新微调方案相对 LoRA 与全参数基准的竞争力（方法竞赛），2603.19940 检验 LDA 在受限语料上是否仍可靠（方法适用性审查）。两者检验对象不同，各自成立，合并时需保留区分而非视为冲突。）
（降级理由：methodological limitations: 2410.10075 的比较结论来自表注转述，未见完整实验设置）

- 展示型与检验型在“人机分工”上的处理差别值得单列：2406.01021 明确把较大语义单位与叙事连续体的判断留给人工，计算输出只作辅助证据；2603.19940 则把主题模型输出经“枢纽卡片”做成解释性界面，再以分类器表现支撑主题划分。前者把人的判断放在方法之外作为兜底，后者把人的解释嵌入流程并接受量化检验——这决定了二者结论的可复现程度不同。
（裁决：视角不同，强度 6/10；2406.01021 p.12 把人的判断放在方法之外作兜底，2603.19940 p.10 把人的解释嵌入流程（枢纽卡片）并接受量化检验。两者对人机分工的处理是两种设计取向，非互斥判断。）
（降级理由：relevance: 2603.19940 的“解释性界面”一句为片段引文，其与检验目标的衔接需看上下文）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

## 领域迁移的代价

- 整体格局：四篇都把成熟工具搬入新领域，但错配点各异：SEIR解析明示约化条件并以数值解校验；RoCoFT以基准表报告低秩优势；芬兰小说研究承认情感强度≠叙事强度、需人工兜底；《奥涅金》研究把单文本内LDA可靠性本身设为检验对象。整体上，对错配的坦白程度与可量化程度随领域递减，结论外推边界多需读者自行判断。

- 对错配的坦白程度差别最大：SEIR解析那篇把约化条件写成显式不等式（r−1小才可绝热消去），读者能据此判断解析式在r远离1时是否还成立；而RoCoFT只报告低秩下训练时间与参数效率占优、准确率有竞争力，未在给出的材料里说明这种行-列更新在何种任务或秩区间会失效。前者把适用边界交给读者核算，后者把边界留在基准表里，结论外推的风险因此不同。
（裁决：不可比，强度 7/10；对照比较的是“坦白程度”，但两文讨论的是完全不同的模型与失效条件；2410.10075 未说明失效区间属其材料缺失，而非与 SEIR 的判断相反。）
（不可比的原因：对象不同：2012.13792 的适用边界是 SEIR 绝热消去的参数不等式（p.11），2410.10075 的边界是低秩微调在多任务基准上的表现，领域与“错配”所指对象均不可对齐。）
（降级理由：数据充分性：2410.10075 的切片只覆盖结果表，未见其假设讨论；相关性：两篇错配类型不同（模型约化 vs 参数高效微调），对照偏结构性）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

- 两篇文学计算研究都把“工具输出≠文学判断”当作核心错配来处理，但处理方式不同。芬兰小说那篇直接承认情感强度不等于叙事强度、较大语义单位仍需人工分析，把计算定位为细读的补充证据；《叶甫盖尼·奥涅金》那篇则用sPLS–DA分类器与分层随机基线对照（如0.88对0.72），并设“枢纽卡片”作量化输出与叙事结构之间的解释界面。前者靠人工兜底，后者靠统计基线兜底，这决定了两者结论可被质疑的入口不同。
（裁决：视角不同，强度 7/10；2406.01021 p.12 靠人工兜底处理“工具输出≠文学判断”，2603.19940 p.10 靠统计基线与枢纽卡片兜底。两者处理同一类错配的方式不同，各自成立，属两个侧面。）
（降级理由：一致性：两篇的兜底手段（人工/基线）不可直接比较优劣；数据充分性：2603.19940 的切片以图表注为主）
  > emotional intensity does not necessarily equate to narrative intensity
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

- 同是把成熟工具搬进新数据，SEIR那篇的错配发生在“模型假设 vs 真实疫情”，作者用指定初态的数值解与解析式对比来验证；文学两篇的错配发生在“语义单位 vs 叙事单位”，验证靠人工细读或分类基线。这意味着前者的代价可用数值误差量化，后者的代价只能定性描述——合起来看，这批文献对“迁移代价”的度量精度随领域而系统性下降。
（裁决：视角不同，强度 7/10；2012.13792 的错配在“模型假设 vs 真实疫情”并以数值误差量化，文学两篇的错配在“语义单位 vs 叙事单位”并以人工细读或分类基线验证（2406.01021 p.12 引文）。这是不同领域的迁移代价度量，精度差异属领域属性而非互斥结论。）
（降级理由：相关性：三篇领域跨度大，度量精度比较属推断；方法学限制：未核对各篇完整验证设计）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.

- 只有《叶甫盖尼·奥涅金》那篇把“工具在单文本内是否仍可靠”本身设成研究问题，并用交叉验证与随机基线给出可检验答案；其余三篇把工具可靠性当作前提，只在结果或局限处顺带交代。这使该篇成为这批文献中唯一直接检验迁移假设的一篇，其余各篇的适用范围判断只能依赖读者自行推断。
（裁决：证据不足以判定，强度 4/10；该对照称 2603.19940 是唯一把“工具在单文本内是否可靠”设为研究问题的一篇，但所附证据为空，无法核对 2012.13792、2410.10075、2406.01021 是否确实未做同类检验；仅凭现有引文不足以判定这一“唯一性”主张成立与否。）
（降级理由：数据充分性：其余三篇的假设讨论在切片中覆盖有限）

- RoCoFT与SEIR解析都涉及“降维换效率”，但降维对象不同：前者压缩可训练参数（行-列更新），后者消去快变量（绝热消去）。两者都以牺牲部分精度换简洁表达，且都在低秩/近临界区间报告优势；差别在于RoCoFT的代价由基准准确率直接读出，SEIR的代价需对照数值解才能看出。
（裁决：视角不同，强度 6/10；2410.10075 压缩可训练参数（行-列更新），2012.13792 p.11 消去快变量（绝热消去）。两者都属“降维换效率”，但降维对象与代价读出方式不同（基准准确率 vs 数值解对照），是同一策略在两个领域的两个侧面，非互斥。）
（降级理由：相关性：两篇的“降维”概念类比性强于实质可比性；一致性：证据来自不同任务与指标）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

## 不可比（尺度/对象/概念）

- 微调那篇几乎不把“人能读懂”作为方法目标：它的中间产物是准确率、时间、参数量与核矩阵特征值谱，评价标准是效率与性能是否可比甚至更优。这与前三篇形成取向上的断裂——前三篇的方法输出需要被人阅读和解释，而这里的输出主要供实验比较。若把这批文献合起来谈“可解释性”，必须注意 RoCoFT 属于不适用而非弱可解释，否则会把工程指标误读为解释性证据。
（强度 8/10）

- 2012.13792 的单案例辩护走的是参数化路线：它不声称预测某次真实疫情，而是给出SEIR自由传播阶段峰值、渐近值与特征时间的解析式，并用 r=1.5、p=0.01、E(0)=10、I(0)=0、N=6·10⁷ 的数值解对照。其可迁移性挂在条件上——绝热消去依赖 |λ−|≫λ+，即 r−1 较小。这与 2410.10075 在模型/任务层面做效率验证的路数不同：后者以多任务基准和秩扫描（r=1、r=2 低秩下 RoCoFT 在训练时间与参数效率上优于 LoRA）来支撑结论。前者靠解析条件界定适用范围，后者靠跨任务复现来支撑；这意味着“单案例的一般性”可以来自显式适用条件，也可以来自任务多样性，两者对“越界是否失效”的交代方式完全不同。
（强度 8/10）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

- SEIR解析解论文（2012.13792）属于构造型：它不检验关于真实疫情的命题，而是推导峰值、渐近值与特征时间的闭式表达，再用数值解对照图验证；其成功标准是表达式在给定条件下成立。这与RoCoFT（2410.10075）那种“逼近基准到什么程度”的检验型目标不同——后者的结论天然带程度与条件，前者的结论是等式是否成立。把两者并列时，不能把“解析式与数值曲线吻合”读成“模型被数据验证”。
（强度 8/10）

- 对错配的坦白程度差别最大：SEIR解析那篇把约化条件写成显式不等式（r−1小才可绝热消去），读者能据此判断解析式在r远离1时是否还成立；而RoCoFT只报告低秩下训练时间与参数效率占优、准确率有竞争力，未在给出的材料里说明这种行-列更新在何种任务或秩区间会失效。前者把适用边界交给读者核算，后者把边界留在基准表里，结论外推的风险因此不同。
（强度 7/10）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

## 互补与视角不同

- 两篇都声称输出“可读”，但可读的对象不同：SEIR 解析解可读的是方程参数与特征时间，读者据以理解传播机制；LDA 主题模型可读的是词簇与解释性标签，读者据以理解叙事主题。前者把可解释性寄托在数学形式的透明上，后者寄托在语义标签的贴切上，因此“读懂”在两文中不是同一种检验——解析式靠与数值解对照验证，主题模型则要靠交叉验证分类表现与人工阐释来支撑。
（强度 7/10）

- 对“可读中间产物”的依赖程度差别明显。文学计算那篇把简单方法产出的情感曲线当作可与细读对话的证据，同时明说较大语义单位仍需人工分析，等于承认可读产物只是半成品；主题模型那篇则进一步把主题输出包装成“解释性界面”的枢纽卡片，主动设计人机之间的读解接口。前者是被动承认局限，后者是主动构造可读层，这决定了二者对方法可靠性的举证方式不同。
（强度 7/10）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

- 解析解那篇的可解释性有明确适用边界：绝热消去依赖 |λ−|≫λ+，即 r−1 较小，作者自己把解析式的可信度系于参数区间。这提示“可读的方程”并不等于“处处可用的解释”，其可解释性强弱随参数条件变化；相比之下主题模型那篇用交叉验证与随机基线来界定主题的可信度，两者都在为可读输出附加条件，但条件分别落在参数域与统计表现上。
（强度 7/10）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

- 把分析单位压到一部作品时，2603.19940 的辩护方式是“界定良好的单一文本”本身即测试对象：它检验LDA在单文本内是否仍具信息量与可靠性，并用交叉验证准确率对照分层随机基线（如 Natural & lyrical imagery：acc 0.88、bacc 0.81、acc0 0.72、bacc0 0.55）。这与 2406.01021 形成对照：后者以芬兰小说经典为语料，把计算情感输出与质性细读并置，并自承“较大语义单位在叙事连续体中的作用仍需人工分析”。差别在于前者把单文本当作方法有效性的检验场，后者把计算当作细读的补充证据；这意味着“单案例能否推广”在两者那里被替换成了不同问题——一个是方法在单文本内是否可靠，一个是方法能否增益解释。
（强度 7/10）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.

- 两篇计算文学研究都把“解释性界面”当作单案例通向一般结论的中介，但中介物不同。2603.19940 用“枢纽卡片”作为量化主题模型输出与叙事结构之间的解释性界面，并以叙事地图标出叙事枢纽；2406.01021 则让计算情感曲线直接支撑具体作品解读（如《铁路》结尾“喜悦”略升，太阳、家、天堂等词唤起喜悦）。前者把解释权交给可复核的中间层，后者把计算输出当作解读证据；这意味着单案例深描若要产生可迁移知识，关键不在于样本数，而在于是否留下可被他人重走的解释路径。
（强度 6/10）
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-
  > the computational reading which shows a slight rise in joy in the end: words such as aurinko (the sun), koti (home), and taivas (heaven) evoke joy

- 单案例收缩的代价在 2406.01021 中被作者自己点破：情感强度不等于叙事强度，较大语义单位仍需人工分析。这条自陈使该文的单案例更像“方法可用性演示”而非“可推广结论”。相比之下，2603.19940 用交叉验证与随机基线把单文本内的可靠性量化，2410.10075 用多任务基准把效率结论外推。三篇合起来提示：单案例研究若要支撑一般判断，通常需要额外一层——适用条件、基线对照或跨任务复现——而非仅靠深描本身。
（强度 7/10）
  > emotional intensity does not necessarily equate to narrative intensity

- 以“展示简单方法可用”为目标的芬兰小说情感分析（2406.01021），其成功标准是流程能跑通并给出可解读输出，作者自己承认情感强度不等于叙事强度、较大语义单位仍需人工分析；而普希金《叶甫盖尼·奥涅金》的主题建模研究（2603.19940）把目标写成检验LDA在单部作品内是否仍有信息量与可靠性，并给出交叉验证准确率与分层随机基线的对照。前者“能跑”即算达成，后者必须相对基线显出增益，两者对证据的要求不在同一层级。
（强度 7/10）
  > emotional intensity does not necessarily equate to narrative intensity

- 两篇检验型研究的“检验”对象也不一样：RoCoFT（2410.10075）检验的是一种新微调方案相对LoRA与全参数基准的竞争力，结论落在训练时间、参数效率与准确率的比较上；2603.19940 检验的是既有方法（LDA）在受限语料上是否还可靠，结论落在主题可解释性与分类增益上。前者是方法竞赛，后者是方法适用性审查，合并时若都记作“方法有效”，会抹掉“新方法优于旧方法”与“旧方法在新场景仍可用”这两种完全不同的判断。
（强度 7/10）

- 展示型与检验型在“人机分工”上的处理差别值得单列：2406.01021 明确把较大语义单位与叙事连续体的判断留给人工，计算输出只作辅助证据；2603.19940 则把主题模型输出经“枢纽卡片”做成解释性界面，再以分类器表现支撑主题划分。前者把人的判断放在方法之外作为兜底，后者把人的解释嵌入流程并接受量化检验——这决定了二者结论的可复现程度不同。
（强度 6/10）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

- 两篇文学计算研究都把“工具输出≠文学判断”当作核心错配来处理，但处理方式不同。芬兰小说那篇直接承认情感强度不等于叙事强度、较大语义单位仍需人工分析，把计算定位为细读的补充证据；《叶甫盖尼·奥涅金》那篇则用sPLS–DA分类器与分层随机基线对照（如0.88对0.72），并设“枢纽卡片”作量化输出与叙事结构之间的解释界面。前者靠人工兜底，后者靠统计基线兜底，这决定了两者结论可被质疑的入口不同。
（强度 7/10）
  > emotional intensity does not necessarily equate to narrative intensity
  > Hub cards thus acted as an interpretive interface between quantitative topic-model out-

- 同是把成熟工具搬进新数据，SEIR那篇的错配发生在“模型假设 vs 真实疫情”，作者用指定初态的数值解与解析式对比来验证；文学两篇的错配发生在“语义单位 vs 叙事单位”，验证靠人工细读或分类基线。这意味着前者的代价可用数值误差量化，后者的代价只能定性描述——合起来看，这批文献对“迁移代价”的度量精度随领域而系统性下降。
（强度 7/10）
  > The evaluation of larger semantic units and their role in the narrative continuum still requires human analysis.

- RoCoFT与SEIR解析都涉及“降维换效率”，但降维对象不同：前者压缩可训练参数（行-列更新），后者消去快变量（绝热消去）。两者都以牺牲部分精度换简洁表达，且都在低秩/近临界区间报告优势；差别在于RoCoFT的代价由基准准确率直接读出，SEIR的代价需对照数值解才能看出。
（强度 6/10）
  > If r −1 is small, then |λ−| ≫λ+ and we can adiabatically eliminate the ’slave’ variable ¯y.

## 综合论证

- 这四篇文献并不回答同一个问题，它们分属流行病学建模、大模型微调与文学计算三个问题域，因此不能作为同一命题的并列证据合并。它们能共同支撑的，只是一个方法论层面的判断：一项计算方法要被论证为可信，必须交代其可读输出、适用边界与验证方式，而这三者在不同领域被落实为不同形态。SEIR 解析解把可信度系于显式参数条件与数值解对照；RoCoFT 把可信度系于跨任务基准上的效率与准确率比较；两篇文学计算研究则把可信度系于人工细读兜底或统计基线对照。合起来看，这批文献呈现的是一条“可信性举证方式随领域系统性变化”的谱系：越靠近工程优化，举证越依赖基准表；越靠近解释性文本分析，举证越依赖人工阐释与基线；越靠近数学建模，举证越依赖适用条件。因此它们能支撑的判断是“可解释性与可迁移性不是方法的固有属性，而是由各领域约定的举证方式所界定”，而不能支撑任何跨领域的实质结论。
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations
  > A simplified overview of various PEFT methods and RoCoFT. Snowflake icon indicates frozen parameters while fire icon indicates trainable parameters. (Kopiczko et al., 2023), LoRA-XS (Bałazy et al., 2024) and LoHa (Hyeon-Woo et al., 2021). The ex- perimental setup for the GLUE benchmark follows Xu et al. (2023), while
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?
  > places topic modelling in the service of computational close reading rather than distant reading

- 【可信性举证的分野】四篇对“方法为何可信”给出了四种不同答案：解析式靠条件与数值对照，微调靠基准比较，文学计算靠人工兜底或随机基线。只有把它们并置，才能看出可信性标准是领域约定的而非普适的；单看任一篇都会把该领域的举证方式误当成通则。
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations
  > A simplified overview of various PEFT methods and RoCoFT. Snowflake icon indicates frozen parameters while fire icon indicates trainable parameters. (Kopiczko et al., 2023), LoRA-XS (Bałazy et al., 2024) and LoHa (Hyeon-Woo et al., 2021). The ex- perimental setup for the GLUE benchmark follows Xu et al. (2023), while
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?
  > places topic modelling in the service of computational close reading rather than distant reading

- 【可读产物的两种地位】两篇文学计算研究都把中间产物设计成可被人阅读的对象，但一篇把人的判断留在方法之外作兜底，另一篇把解释嵌入流程并接受量化检验。合起来才显出“可解释”可以是事后补充，也可以是流程内置，这决定了结论可复现程度不同。
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?
  > places topic modelling in the service of computational close reading rather than distant reading

- 【适用边界的显隐】SEIR 把适用条件写成显式不等式交给读者核算，RoCoFT 的失效区间则留在基准表里未明说。两篇并置才能看出：边界是否显式，直接决定结论外推的风险由谁承担。
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations
  > A simplified overview of various PEFT methods and RoCoFT. Snowflake icon indicates frozen parameters while fire icon indicates trainable parameters. (Kopiczko et al., 2023), LoRA-XS (Bałazy et al., 2024) and LoHa (Hyeon-Woo et al., 2021). The ex- perimental setup for the GLUE benchmark follows Xu et al. (2023), while

- 【单案例的两种辩护】一部小说与一个传染病模型都以单案例出现，但前者把单文本设为方法有效性检验场并用基线对照，后者靠显式参数条件界定适用范围。合起来说明单案例通向一般结论的路径不止一条，且路径选择决定了需要何种额外证据层。
  > places topic modelling in the service of computational close reading rather than distant reading
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations

## 证据缺口与待解问题

- 缺少在同一问题域内、采用不同举证方式的可比研究：四篇分属三个领域，无法判断“基准对照优于人工兜底”之类的跨领域命题。（为什么重要：没有同域可比对象，任何关于举证方式优劣的判断都只能是方法论推测，无法检验。）
  > most of the recent works focus on the numerical analysis of statistical ensembles of initial data for these equations
  > A simplified overview of various PEFT methods and RoCoFT. Snowflake icon indicates frozen parameters while fire icon indicates trainable parameters. (Kopiczko et al., 2023), LoRA-XS (Bałazy et al., 2024) and LoHa (Hyeon-Woo et al., 2021). The ex- perimental setup for the GLUE benchmark follows Xu et al. (2023), while
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?
  > places topic modelling in the service of computational close reading rather than distant reading

- 缺少对方法失效区间的系统报告：仅 SEIR 给出显式适用条件，其余三篇在提供的材料中未说明方法在何种参数、任务或文本条件下会失效。（为什么重要：失效区间缺失使“方法可用”无法转化为“方法在何范围内可用”，外推边界只能由读者猜测。）
  > A simplified overview of various PEFT methods and RoCoFT. Snowflake icon indicates frozen parameters while fire icon indicates trainable parameters. (Kopiczko et al., 2023), LoRA-XS (Bałazy et al., 2024) and LoHa (Hyeon-Woo et al., 2021). The ex- perimental setup for the GLUE benchmark follows Xu et al. (2023), while
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?
  > places topic modelling in the service of computational close reading rather than distant reading

- 缺少跨文本或跨语料的重复检验：文学两篇均限于单部作品或单一国别语料，未提供同一方法在其他文本上的复现结果。（为什么重要：无法区分结论来自方法本身还是来自特定文本，单案例的可迁移性因此悬空。）
  > What can we learn from the classics of Finnish literature by using computational emotion analysis?
  > places topic modelling in the service of computational close reading rather than distant reading

- 未解决：RoCoFT 与其余三篇在“可解释性”维度上被裁决为不可比：其输出为准确率、时间、参数量与特征值谱，不以被人阅读为目标，不能记作弱可解释。

- 未解决：SEIR 解析解与 RoCoFT 在“单案例一般性”维度上被裁决为不可比：前者靠显式适用条件界定范围，后者靠跨任务复现支撑，二者对越界失效的交代方式不同。

- 未解决：SEIR 解析解与 RoCoFT 在“方法演示与假设检验”维度上被裁决为不可比：解析式与数值曲线吻合不等于模型被数据验证，不能并列记作“方法有效”。

- 未解决：SEIR 解析解与 RoCoFT 在“领域迁移代价”维度上被裁决为不可比：前者把适用边界写成不等式，后者未说明失效区间，外推风险不可直接比较。

- 未解决：“工具在单文本内是否仍可靠”仅由 2603.19940 直接设为研究问题，其余三篇把工具可靠性当作前提，该维度被裁决为证据不足。

