"""On-demand public RSS / Crossref journal metadata. No PDF downloads."""
import hashlib
import html
import ipaddress
import json
import re
import socket
import time
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import httpx


class JournalError(Exception):
    pass


def validate_public_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 80, 443):
        raise JournalError('请输入公共 HTTP(S) 地址，不要包含账号、密码或自定义端口。')
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise JournalError('期刊地址必须指向公共网络，不能访问本机或内网。')
    except (ValueError, OSError) as exc:
        raise JournalError('期刊域名无法解析，请检查地址。') from exc
    return url


def clean(text):
    text = html.unescape(re.sub(r'<[^>]*>', ' ', text or ''))
    # Crossref JATS often carries line breaks and soft hyphens inside titles.
    text = text.replace('­', '').replace('‌', '').replace('‍', '')
    return re.sub(r'\s+', ' ', text).strip()


def fetch_public(url):
    for _ in range(4):
        validate_public_url(url)
        with httpx.Client(timeout=25, follow_redirects=False, trust_env=False, headers={'User-Agent': 'PaperRoulette/0.1 (local academic exploration)'}) as client:
            with client.stream('GET', url) as response:
                if response.is_redirect:
                    url = str(response.url.join(response.headers['location']))
                    continue
                response.raise_for_status()
                chunks = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > 4_000_000:
                        raise JournalError('期刊目录超过 4 MB，请缩小订阅范围。')
                    chunks.append(chunk)
                return b''.join(chunks)
    raise JournalError('期刊地址重定向次数过多。')


def doi_from(text):
    m = re.search(r'10\.\d{4,9}/[^\s<>"\u200b]+', text or '', re.I)
    return m.group(0).rstrip('.,;)') if m else ''


def rss_items(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise JournalError('订阅包含不支持的 XML 声明。')
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise JournalError('没有读到 RSS 或 Atom 目录，请检查订阅地址。') from exc
    result = []
    for element in root.iter():
        if element.tag.rsplit('}', 1)[-1] not in ('item', 'entry'):
            continue
        fields = {}
        for child in element:
            tag = child.tag.rsplit('}', 1)[-1]
            value = ''.join(child.itertext())
            if tag == 'link':
                value = child.attrib.get('href', value)
            fields.setdefault(tag, value)
        title = clean(fields.get('title'))
        if not title:
            continue
        link = fields.get('link', fields.get('id', ''))
        abstract = clean(fields.get('abstract', fields.get('description', fields.get('summary', fields.get('encoded', '')))))
        result.append({'title': title, 'abstract': abstract, 'url': link if link.startswith(('https://', 'http://')) else '', 'doi': fields.get('doi', '') or doi_from(link), 'date': fields.get('published', fields.get('pubDate', fields.get('date', ''))), 'authors': [clean(fields.get('creator', fields.get('author', '')))], 'coverage': 'abstract' if abstract else 'metadata', 'source': 'RSS'})
    if not result:
        raise JournalError('订阅中没有可识别的论文条目。')
    return result[:100]


def crossref_items(issn):
    if not re.fullmatch(r'\d{4}-\d{3}[\dXx]', issn):
        raise JournalError('ISSN 格式应为 1234-567X。')
    raw = json.loads(fetch_public(f'https://api.crossref.org/journals/{issn}/works?sort=published&order=desc&rows=50'))
    result = []
    for item in raw.get('message', {}).get('items', []):
        parts = (item.get('published', {}).get('date-parts') or [[]])[0]
        date = '-'.join(str(x).zfill(2) if i else str(x) for i, x in enumerate(parts))
        abstract = clean(item.get('abstract', ''))
        result.append({'title': clean((item.get('title') or ['未提供标题'])[0]), 'abstract': abstract, 'doi': item.get('DOI', ''), 'url': item.get('URL', ''), 'date': date, 'journal': (item.get('container-title') or [''])[0], 'volume': item.get('volume', ''), 'issue': item.get('issue', ''), 'authors': [(a.get('given', '') + ' ' + a.get('family', '')).strip() for a in item.get('author', [])], 'coverage': 'abstract' if abstract else 'metadata', 'source': 'Crossref'})
    return result


def refresh(subscription, store):
    cache_id = 'journal:' + subscription['id']
    cached = store.cached(cache_id)
    if cached and time.time() - cached.get('fetched_at', 0) < 900:
        return cached | {'cached': True}
    try:
        items = rss_items(fetch_public(subscription['url'])) if subscription.get('url') else crossref_items(subscription['issn'])
    except (httpx.HTTPError, ValueError) as exc:
        raise JournalError('期刊目录暂时无法读取：' + str(exc)[:180]) from exc
    for paper in items:
        paper['external_id'] = hashlib.sha256((paper.get('doi') or paper.get('url') or paper['title']).encode()).hexdigest()[:16]
    result = {'items': items, 'fetched_at': time.time(), 'cached': False, 'warnings': ['期刊接口可能延迟收录；目录与摘要不等同于全文。']}
    store.cache(cache_id, result)
    return result
