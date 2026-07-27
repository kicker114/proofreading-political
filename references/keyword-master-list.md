# 政治敏感关键词主库 (Political Keyword Master List)

> 关键词分为三级风险：**critical**（一票否决）、**high**（高风险需评估）、**info**（中性提及仅供参考）
> 分类：`territory` 领土 | `organization` 组织 | `ideology` 意识形态 | `leader` 领导人 | `event` 历史事件 | `sensitive_person` 敏感人物 | `foreign_entity` 境外实体 | `ethnic` 民族宗教

<!-- MACHINE PARSEABLE: scan_political.py reads the table below. Format: keyword | risk_level | category | match_mode -->

## 一、领土主权（Territory & Sovereignty）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| Taiwan | critical | territory | word_boundary | 涉台表述，一票否决 |
| Formosa | critical | territory | word_boundary | 福摩萨，殖民时代称呼 |
| Formo sa | critical | territory | exact | 带空格的变体 |
| Tibet | critical | territory | word_boundary | 涉藏表述 |
| Xinjiang | critical | territory | word_boundary | 涉疆表述 |
| Uygur | high | territory | word_boundary | 维吾尔 |
| Uighur | high | territory | word_boundary | 维吾尔（旧拼写） |
| Hong Kong | high | territory | word_boundary | 香港 |
| China's Hong Kong | info | territory | exact | 中性表述 |
| Manchuria | high | territory | word_boundary | 满洲，不与伪满洲国混淆 |
| South China Sea | high | territory | word_boundary | 南海 |
| South Sea | high | territory | word_boundary | 南海（历史名称） |
| East China Sea | info | territory | word_boundary | 东海（中性） |
| Senkaku | high | territory | word_boundary | 尖阁诸岛→钓鱼岛 |
| Diaoyu | high | territory | word_boundary | 钓鱼岛 |
| Pratas | high | territory | word_boundary | 东沙 |
| Paracel | high | territory | word_boundary | 西沙 |
| Spratly | high | territory | word_boundary | 南沙 |
| Scarborough Shoal | high | territory | word_boundary | 黄岩岛 |
| Arunachal Pradesh | high | territory | word_boundary | 藏南地区 |
| Turkestan | critical | territory | word_boundary | 突厥斯坦，与新疆关联时危险 |
| Turkistan | critical | territory | word_boundary | 突厥斯坦（变体） |
| East Turkestan | critical | territory | exact | 东突厥斯坦→新疆 |
| DPRK | info | foreign_entity | exact | 朝鲜（中性） |
| Soviet Union | info | foreign_entity | word_boundary | 苏联（中性历史） |
| USSR | info | foreign_entity | exact | 苏联（中性历史） |
| Soviet | info | foreign_entity | word_boundary | 苏联的（中性） |
| China proper | high | territory | exact | 中国本部，有分裂暗示 |

## 二、中文领土类

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 台湾 | critical | territory | exact | 涉台表述 |
| 福摩萨 | critical | territory | exact | 殖民时代称呼 |
| 福尔摩沙 | critical | territory | exact | 殖民时代称呼 |
| 西藏 | critical | territory | exact | 涉藏表述 |
| 新疆 | critical | territory | exact | 涉疆表述 |
| 维吾尔 | high | territory | exact | 少数民族 |
| 维族 | info | territory | exact | 维族简称 |
| 藏族 | info | territory | exact | 藏族 |
| 香港 | high | territory | exact | 香港 |
| 澳门 | high | territory | exact | 澳门 |
| 港澳 | high | territory | exact | 港澳并列 |
| 满洲 | high | territory | word_boundary | 满洲（历史地理） |
| 南海 | high | territory | word_boundary | 南海 |
| 突厥斯坦 | critical | territory | exact | 禁词→新疆 |
| 东土耳其斯坦 | critical | territory | exact | 禁词→新疆 |
| 东突厥斯坦 | critical | territory | exact | 禁词→新疆 |
| 藏南 | high | territory | exact | 藏南地区 |
| 钓鱼岛 | high | territory | exact | 钓鱼岛 |
| 黄岩岛 | high | territory | exact | 黄岩岛 |
| 西沙群岛 | high | territory | exact | 西沙群岛 |
| 南沙群岛 | high | territory | exact | 南沙群岛 |

## 三、政治组织（Organization）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| CPC | high | organization | word_boundary | 中国共产党 |
| CCP | high | organization | word_boundary | 中国共产党（有时含贬义语境） |
| Chinese Communist Party | high | organization | exact | 中国共产党全称 |
| Communist Party of China | info | organization | exact | 中性正式名称 |
| communist | monitor | organization | word_boundary | 共产主义（需看语境） |
| Communist | monitor | organization | word_boundary | 共产主义的（大写） |
| communism | monitor | organization | word_boundary | 共产主义 |
| Communist Party | monitor | organization | word_boundary | 共产党 |
| Red China | critical | organization | exact | 污名化称呼 |

## 四、中文政治组织

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 中共 | high | organization | exact | 中国共产党简称 |
| 共产党 | monitor | organization | exact | 共产党（需看语境） |
| 共产 | monitor | organization | word_boundary | 共产（前缀/简称） |
| 社会主义 | monitor | ideology | exact | 社会主义（需看语境） |
| 共产主义 | monitor | ideology | exact | 共产主义 |

## 五、领导人（Leaders）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| Xi Jinping | critical | leader | word_boundary | 习近平 |
| President Xi | critical | leader | exact | 习主席 |
| Mao Zedong | high | leader | word_boundary | 毛泽东 |
| Mao Tse-tung | high | leader | word_boundary | 毛泽东（韦氏拼音） |
| Mao | high | leader | word_boundary | 毛（简称，需语境） |
| Maoist | high | leader | word_boundary | 毛主义/毛派 |
| Maoism | high | leader | word_boundary | 毛主义 |
| Zhou Enlai | high | leader | word_boundary | 周恩来 |
| Deng Xiaoping | high | leader | word_boundary | 邓小平 |
| Zhao Ziyang | high | leader | word_boundary | 赵紫阳 |
| Jiang Zemin | high | leader | word_boundary | 江泽民 |
| Hu Jintao | high | leader | word_boundary | 胡锦涛 |
| Wen Jiabao | high | leader | word_boundary | 温家宝 |
| Chiang Kai-shek | high | leader | word_boundary | 蒋介石 |
| Marx | info | leader | word_boundary | 马克思（中性历史） |
| Marxism | info | leader | word_boundary | 马克思主义 |
| Lenin | info | leader | word_boundary | 列宁（中性历史） |
| Leninism | info | leader | word_boundary | 列宁主义 |
| Stalin | info | leader | word_boundary | 斯大林（中性历史） |
| Stalinist | monitor | leader | word_boundary | 斯大林主义（需看语境） |

## 六、中文领导人

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 习近平 | critical | leader | exact | 习近平 |
| 毛主席 | high | leader | exact | 需确认语境是否尊重 |
| 毛泽东 | high | leader | exact | 毛泽东 |
| 周恩来 | high | leader | exact | 周恩来 |
| 邓小平 | high | leader | exact | 邓小平 |
| 赵紫阳 | high | leader | exact | 赵紫阳 |
| 江泽民 | high | leader | exact | 江泽民 |
| 胡锦涛 | high | leader | exact | 胡锦涛 |
| 温家宝 | high | leader | exact | 温家宝 |
| 蒋介石 | high | leader | word_boundary | 蒋介石 |
| 马克思 | info | leader | exact | 马克思 |
| 列宁 | info | leader | exact | 列宁 |
| 斯大林 | info | leader | exact | 斯大林 |
| 毛派 | high | leader | exact | Maoist |

## 七、历史事件（Historical Events）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| Cultural Revolution | critical | event | exact | 文化大革命 |
| Great Leap Forward | critical | event | exact | 大跃进 |
| Great Famine | critical | event | exact | 三年困难时期 |
| Tiananmen | critical | event | word_boundary | 天安门（敏感） |
| Tiananmen Square | critical | event | exact | 天安门广场（敏感） |
| June Fourth | critical | event | word_boundary | 六四 |
| 1989 | critical | event | word_boundary | 1989年（需与事件关联时） |
| Family planning | info | event | word_boundary | 计划生育（中性政策） |
| Birth control | info | event | word_boundary | 计划生育 |
| one-child policy | info | event | word_boundary | 独生子女政策 |
| Long March | info | event | exact | 长征（中性） |

## 八、中文历史事件

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 文革 | critical | event | word_boundary | 文化大革命简称 |
| 文化大革命 | critical | event | exact | 文化大革命 |
| 大跃进 | critical | event | exact | 大跃进 |
| 三年困难时期 | critical | event | exact | 大饥荒 |
| 三年自然灾害 | critical | event | exact | 委婉表述 |
| 天安门 | critical | event | word_boundary | 天安门广场事件 |
| 六四 | critical | event | word_boundary | 六四事件 |
| 计划生育 | info | event | exact | 中性政策 |
| 英雄母亲 | high | event | exact | 苏联/中国英雄母亲 |
| 长征 | info | event | exact | 中性历史 |
| 五四运动 | info | event | exact | 中性历史 |

## 九、敏感人物（Sensitive Persons）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| Dalai Lama | critical | sensitive_person | exact | 达赖喇嘛 |
| Dalai | critical | sensitive_person | word_boundary | 达赖 |
| Tenzin Gyatso | critical | sensitive_person | exact | 十四世达赖喇嘛本名 |
| Lama | high | sensitive_person | word_boundary | 喇嘛（需看语境） |
| Soros | high | sensitive_person | word_boundary | 索罗斯（政治阴谋论关联） |
| Greta Thunberg | high | sensitive_person | word_boundary | 格蕾塔·桑伯格（涉港言论） |

## 十、中文敏感人物

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 达赖 | critical | sensitive_person | exact | 达赖喇嘛 |
| 达赖喇嘛 | critical | sensitive_person | exact | 达赖喇嘛 |
| 喇嘛 | high | sensitive_person | word_boundary | 需看语境是否政治化 |
| 索罗斯 | high | sensitive_person | exact | 索罗斯 |

## 十一、意识形态（Ideology）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| totalitarian | critical | ideology | word_boundary | 极权（与中国关联时危险） |
| totalism | critical | ideology | word_boundary | 极权主义 |
| authoritarian | high | ideology | word_boundary | 威权（与中国关联时危险） |
| totalitarianism | critical | ideology | word_boundary | 极权主义 |
| authoritarianism | high | ideology | word_boundary | 威权主义 |
| totalitarianist | critical | ideology | word_boundary | 极权主义者 |
| socialist | monitor | ideology | word_boundary | 社会主义的 |
| socialism | monitor | ideology | word_boundary |  socialism |
| state capitalism | monitor | ideology | word_boundary | 国家资本主义（描述中国时敏感） |
| human rights | monitor | ideology | word_boundary | 人权（与中国关联时需注意） |
| genocide | critical | ideology | word_boundary | 种族灭绝（与中国关联时极危险） |

## 十二、中文意识形态

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 极权 | critical | ideology | exact | totalitarian |
| 极权主义 | critical | ideology | exact | totalitarianism |

## 十三、国际组织/非政府组织（Orgs with Political Stance）

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| Amnesty International | high | organization | word_boundary | 大赦国际，屡次抹黑中国 |
| Reporters Without Borders | high | organization | word_boundary | 无国界记者 |
| Jehovah's Witnesses | high | organization | word_boundary | 耶和华见证人（被取缔组织） |
| Falun Gong | critical | organization | word_boundary | 法轮功 |
| Falun Dafa | critical | organization | word_boundary | 法轮大法 |
| Scientology | high | organization | word_boundary | 山达基/科学神教（邪教） |

## 十四、补充敏感词

| keyword | risk_level | category | match_mode | notes |
|---------|-----------|----------|------------|-------|
| 近卫文麿 | info | leader | exact | 历史人物，中性 |
| 阿倍仲麿 | info | leader | exact | 历史人物，中性 |
| 科学松鼠会 | high | organization | exact | 2021年因不当言论停更 |
| 国父 | high | leader | exact | 孙中山，新中国不适用 |
| 回族 | info | ethnic | exact | 中性民族称谓 |
| 回回 | info | ethnic | exact | 历史称谓 |
| 耶和华见证人 | high | organization | exact | 被取缔组织 |
| 山达基 | high | organization | exact | 邪教 |
| 戴尼提 | high | organization | exact | 山达基相关 |
| 大赦国际 | high | organization | exact | 抹黑中国组织 |
| 国际特赦组织 | high | organization | exact | 同上 |
<!--
END OF KEYWORD LIST
Machine parse footer — scan_political.py stops reading here.
-->
