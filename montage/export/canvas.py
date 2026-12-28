"""Explicit output dimensions for mixed clips and banner exports."""


def canvas(data):
    if data is None:
        return {}
    w,h = data.get('width'),data.get('height')
    if any(type(x)!=int or x%2 or not 64<=x<=4096 for x in (w,h)):
        raise ValueError('宽高需为 64–4096 之间的偶数')
    if data.get('fit') not in ('crop','pad'):
        raise ValueError('请选择画面适配方式')
    return dict(resolution=f'{w}x{h}',fit=data['fit'])
