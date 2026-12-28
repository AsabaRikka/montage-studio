"""V2.2 shared output defaults, validation and disk persistence."""
from contextlib import closing
from datetime import date
from threading import Event
import json
import pytest

from montage.export.canvas import canvas
from montage.export.templates import Pattern, templates
from montage.history.store import Store
from montage.studio.catalog import Catalog
from montage.studio.jobs import Jobs, create_mix


def rule(*values):
    return dict(fields=[dict(label=str(i),value=v) for i,v in enumerate(values)])


def test_templates(tmp_path):
    data = rule('守桥','C','福利解说','教你获得上百抽','原录屏','名字{日期}')
    data['stamp']='260618'
    saved=templates(tmp_path,dict(op='save',name='示例',rule=data))
    assert templates(tmp_path,{})==saved==json.loads((tmp_path/'naming-templates.json').read_text('utf8'))
    selected=Pattern.parse(saved['示例'])
    assert selected.filename(1)=='守桥-C-福利解说-教你获得上百抽-原录屏-名字260618.mp4'
    assert selected.filename(2)==selected.filename(1).removesuffix('.mp4')+'_2.mp4'
    with pytest.raises(ValueError):
        templates(tmp_path,dict(op='save',name='示例',rule=data))
    data=dict(rule('第{序号}条','{日期}'),separator='_')
    templates(tmp_path,dict(op='save',name='示例',rule=data,replace=True))
    assert Pattern.parse(templates(tmp_path,{})['示例']).filename(3)==date.today().strftime('第3条_%y%m%d.mp4')
    assert templates(tmp_path,dict(op='delete',name='示例'))=={}


@pytest.mark.parametrize('data',[rule(),rule('NUL'),rule('bad/name'),rule('x.'),rule(' '),
                               rule(*(['x']*17)),dict(rule('abc'),stamp='260229'),dict(rule('x'),separator='|')])
def test_invalid_names(data):
    with pytest.raises(ValueError):
        Pattern.parse(data)


def test_canvas():
    assert canvas(None)=={}
    valid=dict(width=720,height=960,fit='pad')
    assert canvas(valid)==dict(resolution='720x960',fit='pad')
    for fields in [dict(width=721),dict(width=0),dict(height=4100),dict(fit='bad')]:
        with pytest.raises(ValueError):
            canvas(valid|fields)


def test_queue_page_boundary(tmp_path,monkeypatch):
    catalog=Catalog(tmp_path)
    assets={'a':{'a':dict(name='A')},'b':{str(n):dict(name=str(n)) for n in range(51)}}
    monkeypatch.setattr(catalog,'resolve',lambda role,*args:assets[role])
    jobs=Jobs(catalog)
    assert jobs.queue(0)==[]
    with closing(Store(tmp_path)) as store:
        data=dict(a=[],b=[],count=51,naming=rule('第{序号}条'))
        jobs.update(bid=create_mix(store,catalog,data,Event(),lambda _:None))
    assert [r['number'] for r in jobs.queue(0)]==list(range(1,51))
    assert [r['name'] for r in jobs.queue(50)]==['第51条.mp4']
    assert jobs.queue(100)==[]
