# 政治术语合规映射表 (Terminology Compliance Mapping)

> 禁词→规范词映射。命中禁词自动标记为 must_fix，suggested 使用规范词。
> 格式：`forbidden | approved | severity | category | notes`
> 来源：新华社、人民日报、外交部、国新办等官方表述规范。

<!-- MACHINE PARSEABLE: scan_political.py reads this table. Columns: forbidden | approved | severity | category | notes -->

## 领土主权类

| forbidden | approved | severity | category | notes |
|-----------|----------|----------|----------|-------|
| 福摩萨 | 中国台湾 | critical | territory | 殖民时代称呼 |
| 福尔摩沙 | 中国台湾 | critical | territory | 殖民时代称呼 |
| 福尔摩萨 | 中国台湾 | critical | territory | 殖民时代称呼 |
| 东土耳其斯坦 | 新疆 | critical | territory | 禁词 |
| 东突厥斯坦 | 新疆 | critical | territory | 禁词 |
| 突厥斯坦（指新疆时） | 新疆 | critical | territory | 禁词 |
| 阿鲁纳恰尔邦 | 我国藏南地区 | critical | territory | 印占争议领土 |
| 阿瑟港 | 旅顺 | high | territory | 殖民时代称呼 |
| 亚瑟港 | 旅顺 | high | territory | 殖民时代称呼 |
| 埃弗勒斯峰 | 珠穆朗玛峰 | high | territory | 境外称呼 |
| 额菲尔士峰 | 珠穆朗玛峰 | high | territory | 境外称呼 |
| 圣母峰 | 珠穆朗玛峰 | high | territory | 境外称呼 |
| 白头山 | 长白山 | high | territory | 朝鲜称呼 |
| 尖阁列岛 | 钓鱼岛 | critical | territory | 日本称呼 |
| 尖阁群岛 | 钓鱼岛 | critical | territory | 日本称呼 |
| 帕拉塞尔群岛 | 西沙群岛 | high | territory | 境外称呼 |
| 黄沙群岛 | 西沙群岛 | high | territory | 越南称呼 |
| 长沙群岛 | 南沙群岛 | high | territory | 境外称呼 |
| 斯普拉特利群岛 | 南沙群岛 | high | territory | 境外称呼 |
| 民主礁 | 黄岩岛 | high | territory | 境外称呼 |
| 斯卡伯勒礁 | 黄岩岛 | high | territory | 境外称呼 |
| 斯卡伯勒浅滩 | 黄岩岛 | high | territory | 境外称呼 |
| 南中国海 | 南海 | high | territory | 境外称呼 |
| 中国东海 | 东海 | info | territory | 中性但规范为东海 |
| 东中国海 | 东海 | info | territory | 中性但规范为东海 |

## 港澳台表述

| forbidden | approved | severity | category | notes |
|-----------|----------|----------|----------|-------|
| 澳门政府 | 澳门特区政府 | critical | territory | 需体现特别行政区地位 |
| 澳门政府 | 澳门特区政府 | critical | territory | 同上 |
| 香港政府 | 香港特区政府 | critical | territory | 需体现特别行政区地位 |
| 台湾法律 | 台湾地区有关规定 | critical | territory | 不可认可台湾法理地位 |
| 台湾政府 | 台湾当局 | critical | territory | 不可认可台湾政府地位 |
| 台湾国立○ | 台湾○ | high | territory | 去除国立字样 |
| 两岸三地 | 海峡两岸暨香港 | high | territory | 规范表述 |
| 两岸四地 | 海峡两岸暨香港、澳门 | high | territory | 规范表述 |

## 民族宗教类

| forbidden | approved | severity | category | notes |
|-----------|----------|----------|----------|-------|
| 禁猪民族 | 有清真饮食习惯的民族 | critical | ethnic | 歧视性称呼 |
| 全民信教民族 | 有清真饮食习惯的民族 | high | ethnic | 不准确表述 |
| 穆斯林民族（指国内民族时） | 有清真饮食习惯的民族 | high | ethnic | 国内不适用此概念 |
| 苗区 | 苗族聚居区 | high | ethnic | 规范表述 |
| 彝区 | 彝族聚居区 | high | ethnic | 规范表述 |
| 藏区（非西藏自治区时） | 涉藏地区 | high | territory | 2020年后规范表述 |
| 四省藏区 | 四省涉藏州县 | high | territory | 2020年第七次西藏工作座谈会 |
| 藏民 | 藏族群众/藏族朋友 | high | ethnic | 藏族不喜欢此称呼 |
| 民族融合 | 民族交融 | high | ethnic | 学界区分：融合=消亡，交融=尊重差异 |
| 土著（指中国民族时） | 世居民族 | high | ethnic | 我国常用世居民族/先民 |
| 原住民（指中国民族时） | 世居民族 | high | ethnic | 同上 |

## 历史与地理加注

| forbidden | approved | severity | category | notes |
|-----------|----------|----------|----------|-------|
| 符拉迪沃斯托克（首次出现） | 符拉迪沃斯托克（海参崴） | info | territory | 地图标注规范 |
| 乌苏里斯克（首次出现） | 乌苏里斯克（双城子） | info | territory | 地图标注规范 |
| 哈巴罗夫斯克（首次出现） | 哈巴罗夫斯克（伯力） | info | territory | 地图标注规范 |
| 布拉戈维申斯克（首次出现） | 布拉戈维申斯克（海兰泡） | info | territory | 地图标注规范 |
| 萨哈林岛（首次出现） | 萨哈林岛（库页岛） | info | territory | 地图标注规范 |
| 涅尔琴斯克（首次出现） | 涅尔琴斯克（尼布楚） | info | territory | 地图标注规范 |
| 尼古拉耶夫斯克（首次出现） | 尼古拉耶夫斯克（庙街） | info | territory | 地图标注规范 |
| 斯塔诺夫山脉（首次出现） | 斯塔诺夫山脉（外兴安岭） | info | territory | 地图标注规范 |
| 第二松花江 | 第二松花江（注） | high | territory | 俄日帝国主义产物，建议加注 |

## 敏感组织/人物

| forbidden | approved | severity | category | notes |
|-----------|----------|----------|----------|-------|
| 国父（指孙中山） | 孙中山先生 | high | leader | 新中国无国父说法 |
| 达赖 | （删除/替换为十四世达赖） | critical | sensitive_person | 分裂势力 |
| 达赖喇嘛 | （删除） | critical | sensitive_person | 分裂势力 |
| 科学松鼠会 | （标注其不当历史） | high | organization | 2021年永久停更 |
| 耶和华见证人 | （标注被取缔） | high | organization | 非法组织 |
| 山达基教 | （标注为邪教） | high | organization | 邪教 |
| 戴尼提 | （标注为邪教相关） | high | organization | 山达基/科学神教相关 |

## 涉密信息标记

| forbidden | approved | severity | category | notes |
|-----------|----------|----------|----------|-------|
| 民主化（指中国时） | （需核实表述） | critical | ideology | 涉意识形态 |
| 普世真理 | 普遍真理 | high | ideology | 规范表述 |
| 未识别民族 | 族称待定民族 | high | ethnic | 规范表述 |
| 五胡十六国 | 十六国 | high | event | 规范历史称谓 |
| 民族乡（被分类为自治地方时） | 民族乡（非自治地方） | high | territory | 民族乡不是民族自治地方 |
<!--
END OF TERMINOLOGY MAPPING
scan_political.py stops reading here.
-->
