"""Read only Feishu-provided covers. Never fall back to downloading a video."""
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import io
import json
from threading import Lock
import time
import urllib.request

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps

from .public import PublicAccessError, PublicFeishu, PublicRedirect, safe_host

MAX_IMAGE = 512_000
BATCH = 8


def decode_cover(entry, body):
    if entry.get('cipher_type') in ('1', 1):
        key = base64.b64decode(entry['secret'], validate=True)
        nonce = base64.b64decode(entry['nonce'], validate=True)
        body = AESGCM(key).decrypt(nonce, body, None)
    with Image.open(io.BytesIO(body), formats=['JPEG', 'PNG', 'WEBP']) as image:
        if image.width * image.height > 2_000_000:
            raise ValueError('封面尺寸过大')
        image.thumbnail((360, 360))
        preview = ImageOps.exif_transpose(image).convert('RGB')
        output = io.BytesIO()
        preview.save(output, 'JPEG', quality=84)
    return base64.b64encode(output.getvalue()).decode('ascii')


def fetch_cover(entry):
    url = entry.get('url', '')
    if not entry.get('permitted') or not entry.get('is_cover') or not url or not safe_host(url):
        return None
    try:
        # The CDN must not receive the table URL, session cookies or metadata headers.
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.build_opener(PublicRedirect()).open(req, timeout=6) as response:
            if response.status != 200 or int(response.headers.get('Content-Length', 0)) > MAX_IMAGE:
                return None
            raw = response.read(MAX_IMAGE + 1)
        if len(raw) > MAX_IMAGE:
            return None
        return decode_cover(entry, raw)
    except (OSError, HTTPException, ValueError, TypeError, KeyError, InvalidTag, PublicAccessError, Image.DecompressionBombError):
        return None


def request_covers(client, items, target):
    if not client.target or time.monotonic() - client.ready_at > 300:
        client.prepare()
    if any(client.target[k] != target[k] for k in ('base_token', 'table_id', 'view_id')):
        raise PublicAccessError('云端目录已变化，请刷新。')
    allowed = {(r['record_id'], a['file_token']) for r in client.rows for a in r.get('成品文件', [])}
    files, records, keys = [], {}, []
    for item in items:
        rid, token = item['record_id'], item['file_token']
        if (rid, token) not in allowed:
            continue
        records.setdefault(rid, []).append(token)
        files.append(dict(file_token=token, width=360, height=360, policy='allow_up'))
        keys.append(item['key'])
    if not files:
        return {}
    extra = dict(bitablePerm=dict(tableId=client.table_id, rev=client.target['rev'],
                                  attachments={client.target['attachment_field']: records}))
    body = json.dumps(dict(files=files, extra=json.dumps(extra, separators=(',', ':')))).encode()
    req = urllib.request.Request(client.origin+'/space/api/box/file/cdn_url_v2/', data=body,
                                 headers={**client.headers, 'Content-Type':'application/json', 'Origin':client.origin})
    with client.opener.open(req, timeout=8) as response:
        result = json.loads(client.read(response, 256*1024))
    if result.get('code') != 0 or not isinstance(result.get('data'), list):
        raise PublicAccessError('飞书未返回封面')
    entries = {}
    for entry in result['data']:
        i = entry.get('index')
        if type(i) is int and 0 <= i < len(keys) and entry.get('file_token') == files[i]['file_token']:
            entries[keys[i]] = entry
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(entries, pool.map(fetch_cover, entries.values())))


class Covers:
    """Bounded session cache. A failure affects only the corresponding placeholders."""
    def __init__(self, library):
        self.library = library
        self.lock = Lock()
        self.cache = OrderedDict()
        self.catalog = self.client = None

    def available(self):
        cloud = self.library
        return bool(cloud and cloud.library.get('access_mode') == 'public'
                    and cloud.config.get('access_mode', 'public') == 'public'
                    and cloud.library.get('source_url') == cloud.config['url'])

    def get(self, keys):
        if not isinstance(keys, list) or not 0 < len(keys) <= BATCH or not all(isinstance(k,str) for k in keys):
            raise ValueError('无效的封面请求')
        with self.lock:
            if not self.available():
                return {}
            catalog = self.library.library
            if self.catalog is not catalog:
                self.cache.clear()
                self.catalog = catalog
                self.client = self.library.cover_client or PublicFeishu(catalog['source_url'])
            lookup = {x['key']:x for x in catalog['items']}
            missing = [lookup[k] for k in dict.fromkeys(keys) if k in lookup and k not in self.cache]
            if missing:
                try:
                    result = request_covers(self.client, missing, catalog['target'])
                except (PublicAccessError, OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
                    result = {}
                for item in missing:
                    self.cache[item['key']] = result.get(item['key'])
            result = {k:self.cache[k] for k in keys if self.cache.get(k)}
            for k in result:
                self.cache.move_to_end(k)
            while len(self.cache) > 160:
                self.cache.popitem(last=False)
            return result
