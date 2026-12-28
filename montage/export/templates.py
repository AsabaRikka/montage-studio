"""Shared local filename templates, independent of the mixer database."""
from dataclasses import dataclass
from datetime import date,datetime
import json
import re
from threading import Lock
from montage.runtime import write_json

INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
LOCK = Lock()


@dataclass(frozen=True)
class Pattern:
    values: tuple
    separator: str
    stamp: str

    @classmethod
    def parse(cls,data):
        rows = data.get('fields')
        if not isinstance(rows,list) or not 1<=len(rows)<=16:
            raise ValueError('请设置 1 至 16 个字段')
        values = []
        for i,row in enumerate(rows,1):
            if not isinstance(row,dict) or not isinstance(row.get('label'),str) or not 1<=len(row['label'].strip())<=24:
                raise ValueError(f'请填写第 {i} 个字段的名称')
            value = row.get('value')
            if not isinstance(value,str) or not 1<=len(value.strip())<=80 or INVALID.search(value):
                raise ValueError(f'请检查第 {i} 个字段，需填写 1–80 个有效文件名字符')
            values.append(value.strip())
        sep = data.get('separator','-')
        if not isinstance(sep,str) or len(sep)>5 or INVALID.search(sep):
            raise ValueError('分隔符最多 5 个有效文件名字符')
        stamp = data.get('stamp','') or date.today().strftime('%y%m%d')
        try:
            if not isinstance(stamp,str) or not re.fullmatch('[0-9]{6}',stamp):
                raise ValueError
            datetime.strptime('20'+stamp,'%Y%m%d')
        except ValueError as exc:
            raise ValueError('日期不存在，请使用年月日六位数字') from exc
        rule = cls(tuple(values),sep,stamp)
        rule.filename(1)
        rule.filename(100000)
        return rule

    def filename(self,number,*,mix=False):
        stem = self.separator.join(self.values).replace('{日期}',self.stamp)
        if '{序号}' in stem:
            stem = stem.replace('{序号}',str(number))
        elif number>1:
            stem += '_'+str(number)
        if (len(stem.encode('utf-16-le'))>320 or not stem.strip('. ') or stem.endswith(('.', ' '))
                or re.match(r'^(con|prn|aux|nul|com\d|lpt\d)(\.|$)',stem,re.I)):
            raise ValueError('请缩短文件名或检查 Windows 保留名与末尾句点')
        return stem+'.mp4'


def templates(root,data):
    path = root/'naming-templates.json'
    with LOCK:
        saved = json.loads(path.read_text('utf8')) if path.exists() else {}
        if not isinstance(saved,dict):
            raise ValueError('无法读取本机命名模板')
        op = data.get('op','list')
        if op=='list':
            return saved
        name = data.get('name','').strip()
        if not 1<=len(name)<=40 or name in ('__proto__','constructor','prototype'):
            raise ValueError('请填写有效的模板名，最多 40 字')
        if op=='save':
            if name in saved and not data.get('replace'):
                raise ValueError('模板名已存在，请另取名称')
            if name not in saved and len(saved)>=100:
                raise ValueError('最多保存 100 个模板')
            rule = data['rule']
            Pattern.parse(rule)
            saved[name] = dict(fields=[dict(label=x['label'],value=x['value']) for x in rule['fields']],
                               separator=rule.get('separator','-'),stamp=rule.get('stamp',''))
        elif op=='delete':
            if name not in saved:
                raise ValueError('模板已移除，请重新打开')
            del saved[name]
        else:
            raise ValueError('未知模板操作')
        write_json(path,saved)
        return saved
