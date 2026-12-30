#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
益生菌情报看板 · GitHub 共享增量写入脚本（零第三方依赖，仅用 Python 标准库）

用途：把新增益生菌情报作为「独立小文件」追加写入共享仓库 inbox/ 目录。
     不同工具写不同文件，永不互相覆盖；网页浏览器会自动拉取并合并展示。

仓库：Jimmy-jpghhh/probiotic-board-data  分支：main  目录：inbox/

Token 来源优先级：
  1) 参数 --token
  2) 环境变量 GITHUB_TOKEN 或 GH_TOKEN
  3) 用户目录配置文件 ~/.probiotic_board_config.json （Windows 即 %USERPROFILE%\\.probiotic_board_config.json）
     文件内容示例：{"token": "github_pat_你的Token"}

常用法：
  # 完整写入（需 Token）：自动拉仓库现有底稿索引 + inbox 全部批次做去重后推送
  python probiotic_inbox_push.py --input new_items.json --channel "WorkBuddy"

  # 只干跑看会新增/跳过哪些，不写入
  python probiotic_inbox_push.py --input new_items.json --dry-run

  # 准备模式（无需 Token、不请求 GitHub API，供豆包用 GitHub MCP push_files 上传）：
  # 只按本地 board_data.json 去重并生成批次文件到指定路径
  python3 probiotic_inbox_push.py --input new_items.json --channel "豆包对话" --prepare-only --out .pending_inbox/batch.json

输入 JSON 支持三种结构：
  {"entries":[...], "note":"本次说明（可选）"}  或  [ {...}, {...} ]  或 单个 {...}
"""
import argparse
import base64
import datetime
import hashlib
import io
import json
import os
import random
import re
import string
import sys
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher

OWNER = 'Jimmy-jpghhh'
REPO = 'probiotic-board-data'
BRANCH = 'main'
API_ROOT = 'https://api.github.com/repos/%s/%s' % (OWNER, REPO)
INBOX_DIR = 'inbox'
TZ_CN = datetime.timezone(datetime.timedelta(hours=8))

CATS = ['市场大盘', '功效细分', '品牌竞品', '产品形态', '菌株技术', '法规标准', '渠道营销']
EVIDENCES = ['官方文件', '第三方调研', '共识/综述', '行业报告口径', '行业媒体整理', '企业/品牌口径', '待核实']

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass


def now_iso():
    return datetime.datetime.now(TZ_CN).replace(microsecond=0).isoformat()


def today_str():
    return datetime.datetime.now(TZ_CN).strftime('%Y-%m-%d')


def norm_title(s):
    return re.sub(r'[\s_\-—·:：,，。.;；!！?？（）()\[\]【】「」《》/\\|+~～\'"“”]+', '', (s or '').lower())


def norm_cat(s):
    s = (s or '').strip()
    if s in CATS:
        return s
    for k, target in [('法规', '法规标准'), ('标准', '法规标准'), ('监管', '法规标准'), ('审批', '法规标准'),
                      ('渠道', '渠道营销'), ('营销', '渠道营销'), ('小红书', '渠道营销'), ('抖音', '渠道营销'),
                      ('形态', '产品形态'), ('剂型', '产品形态'), ('包装', '产品形态'),
                      ('菌株', '菌株技术'), ('专利', '菌株技术'), ('临床', '菌株技术'),
                      ('市场', '市场大盘'), ('规模', '市场大盘'), ('份额', '市场大盘'), ('大盘', '市场大盘'),
                      ('竞品', '品牌竞品'), ('品牌', '品牌竞品'), ('新品', '品牌竞品')]:
        if k in s:
            return target
    return '功效细分'


def norm_ev(s):
    s = (s or '').strip()
    if s in EVIDENCES:
        return s
    for k, target in [('官方', '官方文件'), ('卫健委', '官方文件'), ('市监', '官方文件'), ('公告', '官方文件'),
                      ('综述', '共识/综述'), ('共识', '共识/综述'), ('文献', '共识/综述'),
                      ('媒体', '行业媒体整理'), ('FoodTalks', '行业媒体整理'), ('Foodaily', '行业媒体整理'),
                      ('报告', '行业报告口径'), ('调研', '第三方调研'), ('问卷', '第三方调研'),
                      ('品牌', '企业/品牌口径'), ('官方旗舰', '企业/品牌口径'), ('企业', '企业/品牌口径'),
                      ('参赛', '企业/品牌口径')]:
        if k in s:
            return target
    return '行业媒体整理'


def clean_date(s):
    s = (s or '').strip()
    if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
        return s
    if re.match(r'^\d{4}-\d{2}$', s):
        return s
    if re.match(r'^\d{4}$', s):
        return s
    m = re.search(r'(\d{4})[年/-](\d{1,2})', s)
    if m:
        return '%s-%02d' % (m.group(1), int(m.group(2)))
    m = re.search(r'(20\d{2})', s)
    if m:
        return m.group(1)
    return datetime.datetime.now(TZ_CN).strftime('%Y-%m')


def clean_highlights(hl, summary):
    out = []
    if isinstance(hl, dict):
        hl = [{'k': k, 'v': v} for k, v in hl.items()]
    if isinstance(hl, list):
        for item in hl[:4]:
            if isinstance(item, dict) and item.get('v') is not None:
                out.append({'k': str(item.get('k') or '关键数据')[:14], 'v': str(item['v'])[:24]})
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                out.append({'k': str(item[0])[:14], 'v': str(item[1])[:24]})
    if not out:
        for m in re.findall(r'[^，。；;]{0,8}\d+(?:\.\d+)?\s*(?:%|亿|万|元|亿元|CFU|mg|g|条|株|亿CFU)[^，。；;]{0,6}', summary or '')[:3]:
            parts = re.split(r'[:：]', m, 1)
            out.append({'k': parts[0][:12] if len(parts) > 1 else '数据', 'v': (parts[-1] if len(parts) > 1 else m)[:22]})
    return out


def clean_tags(t):
    if isinstance(t, str):
        t = re.split(r'[,，、\s]+', t)
    if not isinstance(t, list):
        return []
    return [str(x).strip() for x in t if str(x).strip()][:6]


def clean_entry(raw, default_channel):
    if not isinstance(raw, dict):
        return None
    title = re.sub(r'\s+', ' ', str(raw.get('title') or '').strip())
    summary = re.sub(r'\s+', ' ', str(raw.get('summary') or raw.get('desc') or '').strip())
    if len(title) < 4 or not summary:
        return None
    source_url = str(raw.get('source_url') or raw.get('url') or '').strip()
    sources = raw.get('sources') if isinstance(raw.get('sources'), list) else []
    sources = [str(s) for s in sources if isinstance(s, str) and s.startswith('http')]
    if source_url and source_url not in sources:
        sources.insert(0, source_url)
    if not source_url and sources:
        source_url = sources[0]
    if not source_url:
        return None
    url_hash = hashlib.sha1((title + '|' + source_url).encode('utf-8')).hexdigest()[:10]
    eid = str(raw.get('id') or '').strip()
    if not eid or len(eid) > 80 or not re.match(r'^[A-Za-z0-9_\-]+$', eid):
        eid = 'wb-' + url_hash
    item = {
        'id': eid,
        'title': title[:80],
        'summary': summary[:600],
        'category': norm_cat(raw.get('category')),
        'brand': str(raw.get('brand') or '行业通用').strip()[:40],
        'date': clean_date(raw.get('date')),
        'evidence': norm_ev(raw.get('evidence')),
        'highlights': clean_highlights(raw.get('highlights'), summary),
        'tags': clean_tags(raw.get('tags')),
        'source_url': source_url,
        'sources': sources[:6],
        'added_at': str(raw.get('added_at') or today_str())[:10],
        'channel': str(raw.get('channel') or default_channel)[:24],
        'submitted_at': now_iso(),
    }
    for k in ['source_name', 'dr_note', 'image', 'price', 'spec', 'form', 'status', 'form_type', 'product_name']:
        v = raw.get(k)
        if isinstance(v, str) and v.strip():
            item[k] = v.strip()[:500]
    if isinstance(raw.get('gallery'), list) and raw['gallery']:
        item['gallery'] = [str(x) for x in raw['gallery'] if str(x).startswith('http')][:6]
    return item


def load_token(cli_token):
    if cli_token:
        return cli_token.strip()
    for env in ('GITHUB_TOKEN', 'GH_TOKEN'):
        v = os.environ.get(env)
        if v and v.strip():
            return v.strip()
    cfg_path = os.path.join(os.path.expanduser('~'), '.probiotic_board_config.json')
    if os.path.exists(cfg_path):
        try:
            cfg = json.load(io.open(cfg_path, encoding='utf-8'))
            if cfg.get('token'):
                return str(cfg['token']).strip()
        except Exception:
            pass
    return ''


def gh_api(method, path_or_url, token=None, body=None, timeout=30):
    url = path_or_url if path_or_url.startswith('http') else (API_ROOT + path_or_url)
    headers = {
        'User-Agent': 'ProbioticBoard-Sync/1.0',
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
    }
    data = None
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json; charset=utf-8'
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8')
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as ex:
        raw = ex.read().decode('utf-8', errors='replace')
        try:
            j = json.loads(raw)
            msg = j.get('message', raw[:200])
        except Exception:
            msg = raw[:200]
        rem = ex.headers.get('X-RateLimit-Remaining')
        raise RuntimeError('GitHub API %s %s 失败：HTTP %s %s（剩余配额 %s）' % (method, path_or_url, ex.code, msg, rem))


def decode_content_obj(obj):
    content = obj.get('content', '')
    if obj.get('encoding') == 'base64' or (content and obj.get('type') == 'file'):
        s = str(content).replace('\n', '').replace('\r', '')
        return base64.b64decode(s).decode('utf-8')
    return str(content or '')


def get_repo_file_json(path, token):
    status, obj = gh_api('GET', '/contents/' + urllib.parse.quote(path) + '?ref=' + BRANCH, token=token)
    return json.loads(decode_content_obj(obj))


def collect_remote_seen(token):
    seen_ids = set()
    seen_titles = set()
    seen_urls = set()
    try:
        idx = get_repo_file_json('dedupe_index.json', token)
        seen_ids.update(idx.get('ids') or [])
        seen_titles.update(t for t in (idx.get('titles') or []) if t)
        seen_urls.update(u for u in (idx.get('source_urls') or []) if u)
    except Exception as ex:
        sys.stderr.write('[warn] 读取 dedupe_index.json 失败，将继续拉 inbox 去重：%s\n' % ex)

    status, listing = gh_api('GET', '/contents/%s?ref=%s' % (INBOX_DIR, BRANCH), token=token)
    files = [x for x in (listing if isinstance(listing, list) else []) if x.get('type') == 'file' and x['name'].endswith('.json')]
    files.sort(key=lambda x: x['name'])
    for f in files:
        try:
            batch = get_repo_file_json(f['path'], token)
            entries = batch.get('entries') if isinstance(batch, dict) else batch
            if isinstance(entries, dict):
                entries = [entries]
            for e in entries or []:
                if not isinstance(e, dict):
                    continue
                if e.get('id'):
                    seen_ids.add(e['id'])
                nt = norm_title(e.get('title'))
                if nt:
                    seen_titles.add(nt)
                if e.get('source_url'):
                    seen_urls.add(e['source_url'])
        except Exception as ex:
            sys.stderr.write('[warn] 跳过读取已有批次 %s：%s\n' % (f['name'], ex))
    return seen_ids, seen_titles, seen_urls


def collect_local_seen(local_json_path):
    seen_ids, seen_titles, seen_urls = set(), set(), set()
    if os.path.exists(local_json_path):
        try:
            d = json.load(io.open(local_json_path, encoding='utf-8'))
            for e in d.get('entries', []):
                if e.get('id'):
                    seen_ids.add(e['id'])
                nt = norm_title(e.get('title'))
                if nt:
                    seen_titles.add(nt)
                if e.get('source_url'):
                    seen_urls.add(e['source_url'])
        except Exception:
            pass
    return seen_ids, seen_titles, seen_urls


def filter_new(entries, seen_ids, seen_titles, seen_urls):
    new_list, skipped = [], []
    seen_title_list = list(seen_titles)
    for e in entries:
        nt = norm_title(e['title'])
        dup_reason = ''
        if e['id'] in seen_ids:
            dup_reason = 'id相同'
        elif nt in seen_titles:
            dup_reason = '标题相同'
        elif e['source_url'] in seen_urls:
            for nt2 in seen_title_list:
                if nt and nt2 and (nt in nt2 or nt2 in nt or SequenceMatcher(None, nt, nt2).ratio() >= 0.65):
                    dup_reason = '同源链接且标题近似'
                    break
        elif nt:
            for nt2 in seen_title_list[-400:]:
                if nt and nt2 and SequenceMatcher(None, nt, nt2).ratio() >= 0.88:
                    dup_reason = '标题高度近似'
                    break
        if dup_reason:
            skipped.append({'title': e['title'], 'reason': dup_reason})
            continue
        new_list.append(e)
        seen_ids.add(e['id'])
        seen_titles.add(nt)
        seen_title_list.append(nt)
        seen_urls.add(e['source_url'])
    return new_list, skipped


def parse_input(args):
    raw_list, note = [], ''
    payload = None
    if args.input:
        if args.input == '-':
            payload = json.loads(sys.stdin.read())
        else:
            payload = json.load(io.open(args.input, encoding='utf-8'))
    elif args.json:
        payload = json.loads(args.json)
    elif args.title and args.summary:
        payload = {
            'title': args.title, 'summary': args.summary, 'category': args.category,
            'brand': args.brand, 'date': args.date, 'evidence': args.evidence,
            'source_url': args.url, 'tags': args.tags, 'dr_note': args.dr_note,
            'highlights': json.loads(args.highlights) if args.highlights else None,
            'image': args.image,
        }
    else:
        raise SystemExit('请用 --input 文件、--json 字符串 或 --title/--summary/--url 参数提供内容')
    if isinstance(payload, list):
        raw_list = payload
    elif isinstance(payload, dict):
        if isinstance(payload.get('entries'), list):
            raw_list = payload['entries']
            note = str(payload.get('note') or '')
        else:
            raw_list = [payload]
    cleaned = []
    for r in raw_list:
        c = clean_entry(r, args.channel)
        if c:
            cleaned.append(c)
        else:
            sys.stderr.write('[warn] 跳过缺 title/summary/source_url 的条目：%s\n' % str(r)[:80])
    return cleaned, note


def main():
    ap = argparse.ArgumentParser(description='写入益生菌情报看板共享 GitHub inbox')
    ap.add_argument('--input', help='输入 JSON 文件路径（- 代表 stdin）')
    ap.add_argument('--json', help='直接传入 JSON 字符串')
    ap.add_argument('--title')
    ap.add_argument('--summary')
    ap.add_argument('--category')
    ap.add_argument('--brand')
    ap.add_argument('--date')
    ap.add_argument('--evidence')
    ap.add_argument('--url')
    ap.add_argument('--tags')
    ap.add_argument('--dr-note')
    ap.add_argument('--highlights')
    ap.add_argument('--image')
    ap.add_argument('--channel', default='WorkBuddy', help='来源标记，默认 WorkBuddy')
    ap.add_argument('--note', default='', help='本批次说明')
    ap.add_argument('--token', default='', help='GitHub PAT（也可放环境变量 GITHUB_TOKEN 或 ~/.probiotic_board_config.json）')
    ap.add_argument('--dry-run', action='store_true', help='只返回去重后的新增结果，不写仓库')
    ap.add_argument('--prepare-only', action='store_true', help='离线模式：只对本地 board_data.json 去重并生成批次文件，由调用方走 MCP push_files')
    ap.add_argument('--out', default='', help='--prepare-only 输出文件路径')
    ap.add_argument('--local-data', default='', help='本地 board_data.json 路径（prepare-only 去重基准）')
    args = ap.parse_args()

    cleaned, input_note = parse_input(args)
    if not cleaned:
        print(json.dumps({'ok': False, 'error': '清洗后无有效条目（每条必须含 title、summary、真实 source_url）'}, ensure_ascii=False))
        return 2

    ts = datetime.datetime.now(TZ_CN).strftime('%Y-%m-%d_%H%M%S')
    if args.prepare_only:
        local_data = args.local_data or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'board_data.json')
        sids, stitles, surls = collect_local_seen(local_data)
        new_list, skipped = filter_new(cleaned, sids, stitles, surls)
        batch_name = 'inbox/%s-%s-doubao.json' % (ts, ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(5)))
        batch_obj = {'note': args.note or input_note, 'source_tool': args.channel, 'created_at': now_iso(), 'entries': new_list}
        out_path = args.out or os.path.join(os.path.dirname(os.path.abspath(__file__)), '.pending_inbox', os.path.basename(batch_name))
        if new_list:
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
            io.open(out_path, 'w', encoding='utf-8').write(json.dumps(batch_obj, ensure_ascii=False))
        print(json.dumps({
            'ok': True, 'mode': 'prepare-only', 'added': len(new_list), 'skipped_dup': len(skipped),
            'skipped_detail': skipped, 'local_file': out_path if new_list else None, 'github_path': batch_name if new_list else None,
        }, ensure_ascii=False))
        return 0

    token = load_token(args.token)
    if not token:
        print(json.dumps({
            'ok': False,
            'error': '未找到 GitHub Token。请设置环境变量 GITHUB_TOKEN、传入 --token，或在用户目录创建 ~/.probiotic_board_config.json（{"token":"..."}）；'
                     '也可不用本脚本，改用已登录的 GitHub MCP 连接器直接把 JSON 文件写入 inbox/ 目录。'
        }, ensure_ascii=False))
        return 2

    sids, stitles, surls = collect_remote_seen(token)
    new_list, skipped = filter_new(cleaned, sids, stitles, surls)
    if args.dry_run:
        print(json.dumps({'ok': True, 'dry_run': True, 'added': len(new_list), 'skipped_dup': len(skipped),
                          'skipped_detail': skipped, 'new_titles': [e['title'] for e in new_list]}, ensure_ascii=False))
        return 0
    if not new_list:
        print(json.dumps({'ok': True, 'added': 0, 'skipped_dup': len(skipped), 'skipped_detail': skipped, 'path': None}, ensure_ascii=False))
        return 0

    batch_obj = {'note': args.note or input_note, 'source_tool': args.channel, 'created_at': now_iso(), 'entries': new_list}
    b64 = base64.b64encode(json.dumps(batch_obj, ensure_ascii=False).encode('utf-8')).decode('ascii')
    last_err = None
    for attempt in range(4):
        rand = ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(6))
        gh_path = '%s/%s-%s.json' % (INBOX_DIR, ts, rand)
        try:
            status, resp = gh_api('PUT', '/contents/' + urllib.parse.quote(gh_path), token=token, body={
                'message': 'add inbox batch: %d probiotic entries (%s)' % (len(new_list), args.channel),
                'content': b64, 'branch': BRANCH,
            })
            print(json.dumps({
                'ok': True, 'added': len(new_list), 'skipped_dup': len(skipped), 'skipped_detail': skipped,
                'path': gh_path, 'commit_url': ((resp or {}).get('commit') or {}).get('html_url'),
                'view_url': 'https://github.com/%s/%s/blob/%s/%s' % (OWNER, REPO, BRANCH, gh_path),
            }, ensure_ascii=False))
            return 0
        except RuntimeError as ex:
            last_err = str(ex)
            if '422' in last_err or '409' in last_err:
                continue
            raise
    print(json.dumps({'ok': False, 'error': last_err}, ensure_ascii=False))
    return 1


if __name__ == '__main__':
    sys.exit(main())
