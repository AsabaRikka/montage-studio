"""Validate one naming rule before an export starts and keep its date fixed."""
from dataclasses import dataclass
from datetime import date, datetime
import re
from montage.export.templates import Pattern


@dataclass(frozen=True)
class ExportRule:
    game: str
    content: str
    author: str
    stamp: str

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise ValueError('请填写自动重命名规则')
        if 'fields' in data:
            return Pattern.parse(data)
        fields = []
        for key, label in [('game','玩法名称'),('content','素材内容'),('author','名字')]:
            raw = data.get(key)
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f'请填写{label}')
            value = raw.strip()
            if re.search(r'[<>:"/\\|?*\x00-\x1f]',value):
                raise ValueError(f'{label}含有 Windows 文件名不允许的字符')
            if len(value.encode('utf-16-le')) > 80:
                raise ValueError(f'{label}最多 40 个字符')
            fields.append(value)
        stamp = data.get('stamp','')
        if stamp == '':
            stamp = date.today().strftime('%y%m%d')
        if not isinstance(stamp,str) or not re.fullmatch('[0-9]{6}',stamp):
            raise ValueError('日期须为 6 位数字，例如 261228')
        try:
            datetime.strptime('20'+stamp,'%Y%m%d')
        except ValueError as exc:
            raise ValueError('日期不存在，请检查年月日') from exc
        return cls(*fields,stamp)

    def filename(self, number, *, mix=False):
        kind = '混剪' if mix else '横幅'
        return f'{self.game}-展示-{self.content}-{kind}{number}-{self.author}-{self.stamp}.mp4'
