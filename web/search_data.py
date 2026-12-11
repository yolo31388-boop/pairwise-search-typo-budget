"""站内搜索的内置词库与商品目录（仅标准库数据）。

数据用于把题面六类故障变成可复现的离线验收场景；引擎算法在 ``search.py``。
所有文本均为真实中文电商词，覆盖：洗衣液/错别字、跑步机 vs 跑步鞋的类目
混淆、拼音多字母联想、不存在型号兜底、英文品牌大小写、多空格分词。
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# 1) 紧凑拼音表：只覆盖本词库与题面查询用到的汉字，用于拼音近似/纠错。
#    键为汉字，值为无声调音节（小写）。
# ---------------------------------------------------------------------------
CHAR_PINYIN: dict[str, str] = {
    "洗": "xi", "衣": "yi", "液": "ye", "夜": "ye",
    "跑": "pao", "步": "bu", "机": "ji", "鞋": "xie",
    "儿": "er", "童": "tong", "安": "an", "全": "quan", "座": "zuo", "椅": "yi",
    "蓝": "lan", "月": "yue", "亮": "liang", "立": "li", "白": "bai",
    "茶": "cha", "籽": "zi", "天": "tian", "然": "ran",
    "汰": "tai", "渍": "zi", "全": "quan", "效": "xiao",
    "威": "wei", "露": "lu", "士": "shi", "抗": "kang", "菌": "jun",
    "奥": "ao", "妙": "miao", "含": "han", "金": "jin", "纺": "fang", "香": "xiang",
    "凝": "ning", "珠": "zhu", "浓": "nong", "缩": "suo", "颗": "ke",
    "深": "shen", "层": "ceng", "洁": "jie", "净": "jing", "瓶": "ping", "装": "zhuang",
    "补": "bu", "充": "chong",
    "舒": "shu", "华": "hua", "家": "jia", "用": "yong", "静": "jing",
    "音": "yin", "折": "zhe", "叠": "die", "可": "ke",
    "亿": "yi", "健": "jian", "款": "kuan", "智": "zhi", "能": "neng", "减": "jian", "震": "zhen",
    "凯": "kai", "普": "pu", "商": "shang", "级": "ji", "乔": "qiao", "山": "shan",
    "佑": "you", "美": "mei", "小": "xiao", "型": "xing",
    "爱": "ai", "康": "kang", "讯": "xun",
    "动": "dong", "单": "dan", "车": "che", "健": "jian", "身": "shen",
    "哑": "ya", "铃": "ling", "重": "zhong", "量": "liang", "调": "tiao", "节": "jie",
    "耐": "nai", "克": "ke", "男": "nan", "缓": "huan", "震": "zhen", "气": "qi", "垫": "dian",
    "安": "an", "踏": "ta", "轻": "qing", "便": "bian",
    "亚": "ya", "瑟": "se", "士": "shi", "歌": "ge", "控": "kong",
    "李": "li", "宁": "ning", "越": "yue", "影": "ying", "代": "dai",
    "阿": "a", "迪": "di", "达": "da", "斯": "si", "杜": "du", "拉": "la", "摩": "mo",
    "女": "nv", "款": "kuan", "飞": "fei", "马": "ma",
    "特": "te", "步": "bu", "巢": "chao", "动": "dong", "力": "li",
    "篮": "lan", "球": "qiu", "詹": "zhan", "姆": "mu", "斯": "si",
    "板": "ban", "休": "xiu", "闲": "xian",
    "好": "hao", "孩": "hai", "汽": "qi", "车": "che", "岁": "sui", "欧": "ou", "标": "biao",
    "宝": "bao", "贝": "bei", "第": "di", "一": "yi", "灵": "ling", "犀": "xi", "感": "gan",
    "迈": "mai", "适": "shi", "可": "ke", "西": "xi",
    "猫": "mao", "头": "tou", "鹰": "ying", "海": "hai", "格": "ge",
    "惠": "hui", "尔": "er", "顿": "dun", "星": "xing", "愿": "yuan",
    "推": "tui", "车": "che", "轻": "qing", "便": "bian",
    "自": "zi", "行": "xing", "十": "shi", "六": "liu", "寸": "cun",
    "戴": "dai", "森": "sen", "无": "wu", "线": "xian", "吸": "xi", "尘": "chen", "器": "qi",
    "追": "zhui", "迹": "ji", "薄": "bo", "除": "chu", "螨": "man",
    "吹": "chui", "风": "feng", "神": "shen", "密": "mi",
    "苹": "ping", "果": "guo", "手": "shou", "机": "ji", "原": "yuan", "色": "se", "钛": "tai", "金": "jin", "属": "shu",
    "华": "hua", "为": "wei", "树": "shu", "林": "lin",
    "索": "suo", "尼": "ni", "头": "tou", "戴": "dai", "式": "shi", "耳": "er", "机": "ji",
    "米": "mi", "扫": "sao", "地": "di", "机": "ji", "器": "qi",
    "跑": "pao", "带": "dai", "专": "zhuan", "用": "yong", "润": "run", "滑": "hua", "油": "you",
    "遮": "zhe", "阳": "yang", "罩": "zhao",
    "推": "tui", "荐": "jian", "哪": "na", "个": "ge", "牌": "pai", "子": "zi",
    "别": "bie", "人": "ren", "好": "hao", "用": "yong", "性": "xing", "价": "jia", "比": "bi",
    "正": "zheng", "品": "pin", "官": "guan", "方": "fang", "旗": "qi", "舰": "jian", "店": "dian",
    "电": "dian", "商": "shang", "平": "ping", "台": "tai",
    "型": "xing", "号": "hao", "参": "can", "数": "shu", "报": "bao", "价": "jia", "多": "duo", "少": "shao", "钱": "qian",
    "新": "xin", "款": "kuan",
    "零": "ling", "售": "shou",
}

# ---------------------------------------------------------------------------
# 2) 类目词典：(category_id, 类目名, 别名/同义词...)
#    最长匹配用于“类目意图”识别；别名参与同义扩展。
# ---------------------------------------------------------------------------
CATEGORIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("laundry", "洗衣液", ("洗衣剂", "洗衣露", "laundry detergent")),
    ("laundry_pod", "洗衣凝珠", ("凝珠", "洗衣珠")),
    ("treadmill", "跑步机", ("treadmill", "跑步机")),
    ("exercise_bike", "动感单车", ("健身车", "spinning bike", "动感自行车")),
    ("dumbbell", "哑铃", ("可调哑铃",)),
    ("running_shoes", "跑步鞋", ("跑鞋", "慢跑鞋", "running shoes", "运动鞋跑鞋")),
    ("basketball_shoes", "篮球鞋", ("球鞋", "basketball shoes")),
    ("casual_shoes", "休闲鞋", ("板鞋", "帆布鞋", "casual shoes")),
    ("child_seat", "儿童安全座椅", ("安全座椅", "儿童座椅", "汽车安全座椅", "car seat")),
    ("stroller", "婴儿推车", ("儿童推车", "婴儿车", "stroller")),
    ("kids_bike", "儿童自行车", ("童车", "kids bike")),
    ("vacuum", "吸尘器", ("无线吸尘器", "吸尘机", "vacuum cleaner")),
    ("hair_dryer", "吹风机", ("电吹风", "吹风筒", "hair dryer")),
    ("phone", "手机", ("智能手机", "mobile phone", "phone")),
    ("headphone", "耳机", ("头戴耳机", "耳麦", "headphone")),
    ("robot_vacuum", "扫地机器人", ("扫地机", "robot vacuum")),
    ("fitness_accessory", "健身配件", ("跑步机配件",)),
    ("seat_accessory", "座椅配件", ("安全座椅配件",)),
)

# 品牌归一表：各种大小写/中英文写法 -> 稳定品牌键与展示名。
BRAND_ALIASES: dict[str, tuple[str, str]] = {
    "nike": ("nike", "Nike 耐克"), "耐克": ("nike", "Nike 耐克"), "nike耐克": ("nike", "Nike 耐克"),
    "adidas": ("adidas", "Adidas 阿迪达斯"), "阿迪达斯": ("adidas", "Adidas 阿迪达斯"), "阿迪": ("adidas", "Adidas 阿迪达斯"),
    "anta": ("anta", "安踏 ANTA"), "安踏": ("anta", "安踏 ANTA"),
    "li-ning": ("lining", "李宁 LI-NING"), "lining": ("lining", "李宁 LI-NING"), "李宁": ("lining", "李宁 LI-NING"),
    "asics": ("asics", "ASICS 亚瑟士"), "亚瑟士": ("asics", "ASICS 亚瑟士"),
    "xtep": ("xtep", "特步 XTEP"), "特步": ("xtep", "特步 XTEP"),
    "shua": ("shua", "舒华 SHUA"), "舒华": ("shua", "舒华 SHUA"),
    "yijian": ("yijian", "亿健 YIJIAN"), "亿健": ("yijian", "亿健 YIJIAN"),
    "keep": ("keep", "Keep"),
    "johnson": ("johnson", "乔山 Johnson"), "乔山": ("johnson", "乔山 Johnson"),
    "umay": ("umay", "佑美 Umay"), "佑美": ("umay", "佑美 Umay"),
    "nordictrack": ("nordictrack", "爱康 NordicTrack"), "爱康": ("nordictrack", "爱康 NordicTrack"),
    "blue moon": ("bluemoon", "蓝月亮 Blue Moon"), "bluemoon": ("bluemoon", "蓝月亮 Blue Moon"), "蓝月亮": ("bluemoon", "蓝月亮 Blue Moon"),
    "liby": ("liby", "立白 Liby"), "立白": ("liby", "立白 Liby"),
    "tide": ("tide", "汰渍 Tide"), "汰渍": ("tide", "汰渍 Tide"),
    "walch": ("walch", "威露士 Walch"), "威露士": ("walch", "威露士 Walch"),
    "omo": ("omo", "奥妙 OMO"), "奥妙": ("omo", "奥妙 OMO"),
    "goodbaby": ("goodbaby", "好孩子 gb"), "gb": ("goodbaby", "好孩子 gb"), "好孩子": ("goodbaby", "好孩子 gb"),
    "babyfirst": ("babyfirst", "宝贝第一 Babyfirst"), "宝贝第一": ("babyfirst", "宝贝第一 Babyfirst"),
    "maxi-cosi": ("maxicosi", "迈可适 Maxi-Cosi"), "maxicosi": ("maxicosi", "迈可适 Maxi-Cosi"),
    "迈可适": ("maxicosi", "迈可适 Maxi-Cosi"),
    "savile": ("savile", "猫头鹰 Savile"), "猫头鹰": ("savile", "猫头鹰 Savile"),
    "welldon": ("welldon", "惠尔顿 Welldon"), "惠尔顿": ("welldon", "惠尔顿 Welldon"),
    "dyson": ("dyson", "Dyson 戴森"), "戴森": ("dyson", "Dyson 戴森"),
    "apple": ("apple", "Apple 苹果"), "苹果": ("apple", "Apple 苹果"),
    "huawei": ("huawei", "HUAWEI 华为"), "华为": ("huawei", "HUAWEI 华为"),
    "sony": ("sony", "Sony 索尼"), "索尼": ("sony", "Sony 索尼"),
    "xiaomi": ("xiaomi", "Xiaomi 小米"), "小米": ("xiaomi", "Xiaomi 小米"),
}

# 通用修饰/停用词：不参与类目意图是否“纯粹”的判定，也作为弱匹配停用词。
MODIFIER_WORDS: tuple[str, ...] = (
    "推荐一下", "排行榜", "排行前十", "前十", "哪个牌子好", "哪个品牌好", "哪家好",
    "性价比", "好用", "推荐", "正品", "官方", "旗舰店", "专卖店", "品牌", "牌子",
    "价格", "多少钱", "报价", "参数", "型号", "大全", "新款", "2026",
    "家用", "商用", "静音", "折叠", "小型", "迷你", "轻便", "智能",
    "男款", "女款", "男士", "女士", "男", "女", "款",
    "的", "了", "吗", "呢", "啊", "呀", "请问", "一下", "有没有", "想买", "搜索",
)

# ---------------------------------------------------------------------------
# 3) 商品目录：id -> 字段。popularity 仅用于确定性的同分排序。
#    字段：title 标题 / brand 品牌展示 / cat 类目 id / model 型号 /
#          aliases 别名 / tags 标签 / pop 热度。
# ---------------------------------------------------------------------------
PRODUCTS: tuple[dict, ...] = (
    {"id": "P001", "title": "蓝月亮 深层洁净洗衣液 3kg 瓶装 薰衣草香", "brand": "蓝月亮 Blue Moon", "cat": "laundry", "model": "", "aliases": ("蓝月亮洗衣液", "blue moon laundry detergent"), "tags": ("深层洁净", "薰衣草"), "pop": 980},
    {"id": "P002", "title": "立白 天然茶籽洗衣液 2kg 除菌除螨", "brand": "立白 Liby", "cat": "laundry", "model": "", "aliases": ("立白洗衣液", "茶籽洗衣液"), "tags": ("茶籽", "除菌"), "pop": 900},
    {"id": "P003", "title": "汰渍 全效洗衣液 3.5kg 超值装 洁净留香", "brand": "汰渍 Tide", "cat": "laundry", "model": "", "aliases": ("汰渍洗衣液", "tide detergent"), "tags": ("全效", "留香"), "pop": 870},
    {"id": "P004", "title": "威露士 抗菌洗衣液 2L 有氧洗 除菌99%", "brand": "威露士 Walch", "cat": "laundry", "model": "", "aliases": ("威露士洗衣液", "walch"), "tags": ("抗菌", "有氧洗"), "pop": 760},
    {"id": "P005", "title": "蓝月亮 至尊浓缩洗衣液 660g 机洗专用", "brand": "蓝月亮 Blue Moon", "cat": "laundry", "model": "至尊", "aliases": ("蓝月亮至尊", "浓缩洗衣液"), "tags": ("浓缩", "机洗"), "pop": 720},
    {"id": "P006", "title": "奥妙 含金纺馨香洗衣液 3kg 持久留香", "brand": "奥妙 OMO", "cat": "laundry", "model": "", "aliases": ("奥妙洗衣液", "omo"), "tags": ("金纺", "馨香"), "pop": 690},
    {"id": "P501", "title": "蓝月亮 洗衣液补充装 1kg 袋装 深层洁净", "brand": "蓝月亮 Blue Moon", "cat": "laundry", "model": "", "aliases": ("洗衣液补充装", "袋装洗衣液"), "tags": ("补充装",), "pop": 600},
    {"id": "P007", "title": "蓝月亮 浓缩洗衣凝珠 50颗 三合一 持久留香", "brand": "蓝月亮 Blue Moon", "cat": "laundry_pod", "model": "", "aliases": ("洗衣凝珠", "凝珠", "laundry pods"), "tags": ("凝珠", "三合一"), "pop": 650},

    {"id": "P101", "title": "舒华 跑步机 家用静音折叠 E9 智能减震", "brand": "舒华 SHUA", "cat": "treadmill", "model": "E9", "aliases": ("舒华跑步机", "shua treadmill"), "tags": ("家用", "静音", "折叠", "智能"), "pop": 950},
    {"id": "P102", "title": "亿健 跑步机 家用款 A5 智能减震 可折叠", "brand": "亿健 YIJIAN", "cat": "treadmill", "model": "A5", "aliases": ("亿健跑步机", "yijian treadmill"), "tags": ("家用", "减震", "折叠"), "pop": 920},
    {"id": "P103", "title": "Keep 跑步机 K2 家用折叠 静音走步机", "brand": "Keep", "cat": "treadmill", "model": "K2", "aliases": ("Keep跑步机", "keep treadmill"), "tags": ("家用", "折叠", "静音"), "pop": 880},
    {"id": "P104", "title": "乔山 跑步机 商用级减震 T101 电动坡度", "brand": "乔山 Johnson", "cat": "treadmill", "model": "T101", "aliases": ("乔山跑步机", "johnson treadmill"), "tags": ("商用", "减震"), "pop": 700},
    {"id": "P105", "title": "佑美 跑步机 小型折叠 U3 家用静音", "brand": "佑美 Umay", "cat": "treadmill", "model": "U3", "aliases": ("佑美跑步机", "umay treadmill"), "tags": ("小型", "折叠", "静音"), "pop": 640},
    {"id": "P106", "title": "爱康 跑步机 家用静音 NordicTrack C990", "brand": "爱康 NordicTrack", "cat": "treadmill", "model": "C990", "aliases": ("爱康跑步机", "nordictrack"), "tags": ("家用", "静音"), "pop": 560},
    {"id": "P110", "title": "舒华 动感单车 家用静音健身车 室内运动", "brand": "舒华 SHUA", "cat": "exercise_bike", "model": "", "aliases": ("动感单车", "健身车", "spinning bike"), "tags": ("家用", "静音"), "pop": 500},
    {"id": "P111", "title": "可调节哑铃 20kg 男士家用健身器材 一对", "brand": "Joinfit", "cat": "dumbbell", "model": "20kg", "aliases": ("哑铃", "可调哑铃", "dumbbell"), "tags": ("可调节", "家用"), "pop": 480},
    {"id": "P502", "title": "舒华 跑步机跑带专用润滑油 保养油 100ml", "brand": "舒华 SHUA", "cat": "fitness_accessory", "model": "", "aliases": ("跑步机润滑油", "跑带油"), "tags": ("配件", "保养"), "pop": 300},

    {"id": "P201", "title": "Nike 耐克 跑步鞋 男款 Air Zoom 缓震透气", "brand": "Nike 耐克", "cat": "running_shoes", "model": "Air Zoom", "aliases": ("耐克跑步鞋", "nike running shoes", "跑鞋"), "tags": ("男款", "缓震", "透气"), "pop": 990},
    {"id": "P206", "title": "Nike 耐克 跑步鞋 女款 Pegasus 40 飞马", "brand": "Nike 耐克", "cat": "running_shoes", "model": "Pegasus 40", "aliases": ("耐克跑鞋", "飞马40", "nike pegasus"), "tags": ("女款", "缓震"), "pop": 860},
    {"id": "P202", "title": "安踏 跑步鞋 男 轻便减震 AT952 网面透气", "brand": "安踏 ANTA", "cat": "running_shoes", "model": "AT952", "aliases": ("安踏跑步鞋", "anta running shoes", "跑鞋"), "tags": ("男款", "轻便", "减震"), "pop": 940},
    {"id": "P203", "title": "ASICS 亚瑟士 跑步鞋 GEL-CONTEND 缓震", "brand": "ASICS 亚瑟士", "cat": "running_shoes", "model": "GEL-CONTEND", "aliases": ("亚瑟士跑步鞋", "asics running shoes", "跑鞋"), "tags": ("缓震",), "pop": 830},
    {"id": "P204", "title": "李宁 跑步鞋 越影2代 男款 减震跑鞋", "brand": "李宁 LI-NING", "cat": "running_shoes", "model": "越影2", "aliases": ("李宁跑步鞋", "lining running shoes", "越影"), "tags": ("男款", "减震"), "pop": 810},
    {"id": "P205", "title": "Adidas 阿迪达斯 跑步鞋 Duramo 10 男款", "brand": "Adidas 阿迪达斯", "cat": "running_shoes", "model": "Duramo 10", "aliases": ("阿迪跑步鞋", "adidas running shoes", "跑鞋"), "tags": ("男款",), "pop": 780},
    {"id": "P207", "title": "特步 跑步鞋 动力巢 男 减震回弹", "brand": "特步 XTEP", "cat": "running_shoes", "model": "动力巢", "aliases": ("特步跑步鞋", "xtep running shoes", "跑鞋"), "tags": ("减震", "回弹"), "pop": 620},
    {"id": "P210", "title": "Nike 耐克 篮球鞋 LeBron 詹姆斯 高帮实战", "brand": "Nike 耐克", "cat": "basketball_shoes", "model": "LeBron", "aliases": ("耐克篮球鞋", "詹姆斯", "basketball shoes"), "tags": ("高帮", "实战"), "pop": 700},
    {"id": "P211", "title": "安踏 休闲板鞋 男女同款 小白鞋", "brand": "安踏 ANTA", "cat": "casual_shoes", "model": "", "aliases": ("安踏板鞋", "休闲鞋", "板鞋"), "tags": ("休闲", "百搭"), "pop": 550},

    {"id": "P301", "title": "好孩子 儿童安全座椅 0-12岁 ISOFIX 汽车用", "brand": "好孩子 gb", "cat": "child_seat", "model": "CS785", "aliases": ("好孩子安全座椅", "gb car seat", "儿童座椅"), "tags": ("0-12岁", "ISOFIX"), "pop": 930},
    {"id": "P302", "title": "宝贝第一 儿童安全座椅 灵犀Pro 360旋转 ISOFIX", "brand": "宝贝第一 Babyfirst", "cat": "child_seat", "model": "灵犀Pro", "aliases": ("宝贝第一安全座椅", "babyfirst", "安全座椅"), "tags": ("360旋转", "ISOFIX"), "pop": 890},
    {"id": "P303", "title": "Maxi-Cosi 迈可适 儿童安全座椅 PriaFix 加拿大", "brand": "Maxi-Cosi 迈可适", "cat": "child_seat", "model": "PriaFix", "aliases": ("迈可适安全座椅", "maxi cosi", "car seat"), "tags": ("进口",), "pop": 800},
    {"id": "P304", "title": "猫头鹰 Savile 儿童安全座椅 海格 0-7岁", "brand": "猫头鹰 Savile", "cat": "child_seat", "model": "海格", "aliases": ("猫头鹰安全座椅", "savile", "安全座椅"), "tags": ("0-7岁",), "pop": 720},
    {"id": "P305", "title": "惠尔顿 儿童安全座椅 星愿 ISOFIX 侧防", "brand": "惠尔顿 Welldon", "cat": "child_seat", "model": "星愿", "aliases": ("惠尔顿安全座椅", "welldon", "安全座椅"), "tags": ("侧防", "ISOFIX"), "pop": 680},
    {"id": "P310", "title": "好孩子 婴儿推车 轻便折叠 可坐可躺", "brand": "好孩子 gb", "cat": "stroller", "model": "", "aliases": ("好孩子推车", "婴儿车", "stroller"), "tags": ("轻便", "折叠"), "pop": 760},
    {"id": "P311", "title": "儿童自行车 16寸 带辅助轮 男女孩", "brand": "优贝", "cat": "kids_bike", "model": "16寸", "aliases": ("儿童单车", "童车", "kids bike"), "tags": ("16寸", "辅助轮"), "pop": 500},
    {"id": "P503", "title": "儿童安全座椅遮阳罩 通用 防晒配件", "brand": "儿童出行", "cat": "seat_accessory", "model": "", "aliases": ("安全座椅遮阳罩", "座椅配件"), "tags": ("配件", "防晒"), "pop": 200},

    {"id": "P401", "title": "Dyson 戴森 无线吸尘器 V12 Detect Slim 激光探测", "brand": "Dyson 戴森", "cat": "vacuum", "model": "V12 Detect Slim", "aliases": ("戴森吸尘器", "dyson v12", "无线吸尘器"), "tags": ("无线", "激光探测"), "pop": 910},
    {"id": "P402", "title": "Dyson 戴森 吹风机 Supersonic HD15 负离子", "brand": "Dyson 戴森", "cat": "hair_dryer", "model": "HD15", "aliases": ("戴森吹风机", "dyson hd15", "电吹风"), "tags": ("负离子",), "pop": 850},
    {"id": "P403", "title": "Apple iPhone 15 Pro 手机 256GB 原色钛金属", "brand": "Apple 苹果", "cat": "phone", "model": "iPhone 15 Pro", "aliases": ("苹果手机", "iphone15pro", "apple phone"), "tags": ("256GB", "钛金属"), "pop": 995},
    {"id": "P404", "title": "HUAWEI 华为 Mate 60 Pro 手机 12GB+512GB", "brand": "HUAWEI 华为", "cat": "phone", "model": "Mate 60 Pro", "aliases": ("华为手机", "mate60pro", "huawei phone"), "tags": ("卫星通话",), "pop": 970},
    {"id": "P405", "title": "Sony 索尼 WH-1000XM5 头戴式无线降噪耳机", "brand": "Sony 索尼", "cat": "headphone", "model": "WH-1000XM5", "aliases": ("索尼耳机", "sony xm5", "降噪耳机"), "tags": ("降噪", "无线"), "pop": 880},
    {"id": "P406", "title": "Xiaomi 小米 扫地机器人 X10 全自动清洗", "brand": "Xiaomi 小米", "cat": "robot_vacuum", "model": "X10", "aliases": ("小米扫地机", "xiaomi x10", "扫地机器人"), "tags": ("全自动",), "pop": 840},
)

# ---------------------------------------------------------------------------
# 4) 联想词词表（顺序即默认热度顺序，确定性 tie-break）。
#    每项可显式给拼音；缺省时由 CHAR_PINYIN 生成。
# ---------------------------------------------------------------------------
SUGGESTIONS: tuple[str, ...] = (
    "洗衣液",
    "洗衣液推荐",
    "蓝月亮洗衣液",
    "洗衣液哪个牌子好",
    "跑步机",
    "跑步机家用",
    "跑步机推荐",
    "舒华跑步机",
    "亿健跑步机",
    "跑步鞋",
    "跑步鞋推荐",
    "Nike跑步鞋",
    "安踏跑步鞋",
    "儿童安全座椅",
    "儿童安全座椅推荐",
    "安全座椅",
    "好孩子安全座椅",
    "宝贝第一安全座椅",
    "戴森吸尘器",
    "Dyson V12",
    "iPhone 15 Pro",
    "华为Mate60Pro",
    "索尼降噪耳机",
)

# 全局热门兜底（零结果时的“相近推荐”），按热度取前若干。
def popular_products(limit: int = 8) -> list[dict]:
    return sorted(PRODUCTS, key=lambda p: (-int(p["pop"]), p["id"]))[:limit]
