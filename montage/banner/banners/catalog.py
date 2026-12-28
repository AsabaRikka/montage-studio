"""Editable presets and local, subject-aware headline generation."""
import random
import re

# Name, headline background/ink, subtitle background/ink, font, lettering effect.
THEMES = [
    ("黑金挑战", "111214", "ffffff", "ffe528", "111214", "bold", "斜体"),
    ("明黄醒目", "ffe31d", "171615", "191919", "ffffff", "bold", "粗体"),
    ("深蓝悬念", "323566", "fff5d6", "101019", "ffffff", "kai", "粗体"),
    ("冰蓝反问", "a4bce3", "171e32", "f3f2ee", "1a1d27", "hei", "斜体"),
    ("朱红战报", "e54730", "ffffff", "ffe1a6", "1e1410", "bold", "描边"),
    ("琥珀复古", "e4bf87", "ffffff", "305eaa", "ffffff", "kai", "描边"),
    ("亮黄描边", "f3df08", "ffffff", "222221", "fff297", "hei", "描边"),
    ("青绿进阶", "003e3d", "b9ffd2", "acebb3", "102d23", "bold", "斜体"),
    ("热血对抗", "201821", "ffdf68", "da3838", "ffffff", "bold", "粗体"),
    ("冷白极简", "f5f4ef", "162137", "253554", "ffffff", "hei", "粗体"),
    ("橘色号令", "ff822e", "171516", "211c1b", "fff2ca", "bold", "斜体"),
    ("靛蓝发现", "284dbe", "ffffff", "c9e8ff", "112055", "bold", "粗体"),
]
COPY = [
    ("你真以为和看着一样简单？", "你玩你就老实了！"),
    ("过了这关你也过不了第二关", ""),
    ("这游戏真的没人能过关吗", "这怎么可能做得到啊"),
    ("不是哥们，这样玩就没意思了", "开局逆袭他不香吗？"),
    ("家人们，这是人能想出来的关卡？", "别笑，你也未必过得去"),
    ("谁发明的这么宝藏的游戏", "一开局就停不下来"),
    ("真没你想的那么简单好吗", ""),
    ("这波你会先升级哪个？", "选错一步，满盘皆输"),
    ("守住最后一波就能赢！", ""),
    ("这关到底藏了几条路？", ""),
    ("先别动！看清楚再选", ""),
    ("换个思路居然就过了", "原来关键在第一步"),
]


def themed(index, title, sub):
    name, bg, ink, band, small, font, effect = THEMES[index]
    return dict(name=name, title=title, sub=sub, bg='#'+bg, ink='#'+ink,
                band='#'+band, small='#'+small, font=font, effect=effect, kind='text')


PRESETS = [dict(themed(i, *pair), id=f'p{i}') for i, pair in enumerate(COPY)]
SUBJECTS = [
    ('守桥|大桥|断桥', '守桥', '桥头', '堵住桥口', '升级火力', '最后一波'),
    ('塔防|守城|防御|堡垒', '守城', '城门', '先建炮塔', '补满城墙', '这波围攻'),
    ('丧尸|僵尸|末日', '末日求生', '安全区', '省下子弹', '冲出包围', '这片尸潮'),
    ('跑酷|冲刺|闯关', '极限闯关', '终点', '走左边', '往右跳', '最后一跳'),
    ('消除|合成|方块', '消除', '右下角', '消掉中间', '留着道具', '最后三步'),
    ('钓鱼|捕鱼', '钓鱼', '水面', '立刻收杆', '再等一下', '这条大鱼'),
    ('赛车|飙车|漂移', '赛车', '弯道', '踩下油门', '提前漂移', '最后一圈'),
    ('射击|枪战|打怪', '射击', '准星', '换弹', '直接开火', '最后一枪'),
]


def luminance(hex_color):
    r,g,b = bytes.fromhex(hex_color)
    return .2126*r+.7152*g+.0722*b


def generate(keyword, mode, lines, offset=0, brightness=None):
    keyword = keyword.strip()[:16]
    topic, spot, a, b, last = next((row[1:] for row in SUBJECTS if re.search(row[0], keyword)),
                                    ('闯关', '左上角', '稳一点', '赌一把', '最后这关'))
    subject = keyword[:10] or topic
    if topic != '闯关' and len(keyword) > 8:
        subject = topic
    groups = {
        '挑战': [(f'{last}，你能拿下吗？', f'试试先{a}'),
               (f'别说{subject}没难度', f'先过了{last}再说'),
               (f'{subject}高手来试试！', f'不{a}能赢吗？'),
               (f'敢不敢挑战{last}？', f'这次我选{b}')],
        '反转': [(f'以为{a}就稳了？', f'仔细看{spot}'),
               (f'原来{subject}还能这么玩', f'关键一步竟是{b}'),
               (f'早知道就不{a}了', f'差点倒在{last}'),
               (f'差一点就放弃{subject}了', f'直到我试了试{b}')],
        '互动': [(f'{a}还是{b}？', f'{last}就看你了'),
               (f'{subject}开局怎么选？', f'有人和我一样选{a}吗'),
               (f'你注意到{spot}了吗？', f'这里才是{topic}的关键'),
               (f'如果是你，会{b}吗？', f'我在{last}犹豫了')],
    }
    pools = [groups[mode]] if mode in groups else list(groups.values())
    choices = []
    for i in range(min(6,4*len(pools))):
        pool = pools[i%len(pools)]
        choices.append(pool[(i//len(pools)+offset)%len(pool)])
    rng = random.SystemRandom()
    styles = rng.sample(range(len(THEMES)),len(THEMES))
    if brightness is not None:
        # Prefer a contrasting headline band against the area directly below it.
        styles.sort(key=lambda i:abs(luminance(THEMES[i][1])-brightness)+rng.uniform(0,35),
                    reverse=True)
    return [themed(style, title, '' if lines == '单行' or (lines == '混合' and i % 3 == 1) else sub)
            for i, (style, (title, sub)) in enumerate(zip(styles, choices))]
