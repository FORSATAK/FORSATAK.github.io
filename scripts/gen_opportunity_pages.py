#!/usr/bin/env python3
"""فُرصتك — مولّد صفحات الفرص العامة (SEO).

يسحب الفرص المنشورة غير المنتهية من Supabase ويولّد صفحة HTML ثابتة لكل فرصة
في o/<id>.html + فهرس o/index.html + sitemap.xml. يعمل في GitHub Actions
(انظر .github/workflows/opportunity-pages.yml) ويُحدَّث تلقائيًا.

المفتاح publishable عام بطبيعته (موزّع داخل التطبيق نفسه) وقراءة الفرص
المنشورة مسموحة للعامة — لا أسرار هنا.
"""
import html
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get(
    'SUPABASE_URL', 'https://dmnwfsaraohbnvadbkri.supabase.co'
)
SUPABASE_KEY = os.environ.get(
    'SUPABASE_ANON_KEY',
    'sb_publishable__QKlvtq10mrj5kN4aEjk8A_KsJ36QOQ',
)
SITE_BASE = os.environ.get('SITE_BASE', 'https://forsatak.github.io')
OUT_DIR = 'o'

TYPES = {
    'course': 'كورس',
    'scholarship': 'منحة دراسية',
    'internship': 'تدريب',
    'job': 'وظيفة',
    'freelance': 'عمل حر',
    'volunteering': 'تطوع',
    'competition': 'مسابقة/فعالية',
    'travel': 'سفر وتبادل ثقافي',
}

PAGE = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — {org} | فُرصتك</title>
<meta name="description" content="{meta_desc}">
<meta property="og:title" content="{title} — {org}">
<meta property="og:description" content="{meta_desc}">
<meta property="og:type" content="article">
<link rel="canonical" href="{canonical}">
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;700;800;900&display=swap" rel="stylesheet">
<style>
body{{font-family:'Cairo',sans-serif;background:#F7F6FB;color:#1F2937;margin:0;line-height:1.8}}
.w{{max-width:760px;margin:0 auto;padding:24px 20px 48px}}
.c{{background:#fff;border-radius:20px;padding:28px 24px;box-shadow:0 4px 18px rgba(29,43,100,.07)}}
h1{{color:#1D2B64;font-size:1.5rem;font-weight:900;margin:0 0 4px}}
.org{{color:#7C3AED;font-weight:700}}
.chips{{margin:14px 0}}
.chip{{display:inline-block;background:#EDE9FE;color:#6D28D9;border-radius:999px;padding:3px 14px;font-size:.85rem;font-weight:700;margin:0 0 6px 6px}}
.chip.free{{background:#DCFCE7;color:#15803D}}
.dl{{font-weight:800;color:#B91C1C;margin:10px 0}}
p.desc{{white-space:pre-line;margin:14px 0}}
a.btn{{display:inline-block;background:#16A34A;color:#fff;font-weight:800;padding:12px 34px;border-radius:999px;text-decoration:none;margin-top:8px}}
a.app{{display:inline-block;color:#7C3AED;font-weight:700;margin-top:18px}}
nav{{font-size:.9rem;margin-bottom:14px}}nav a{{color:#7C3AED;text-decoration:none}}
</style>
<script type="application/ld+json">
{jsonld}
</script>
</head>
<body>
<div class="w">
<nav><a href="{base}/">فُرصتك</a> › <a href="{base}/o/">كل الفرص</a></nav>
<div class="c">
<h1>{title}</h1>
<div class="org">{org}</div>
<div class="chips">{chips}</div>
<div class="dl">⏰ آخر موعد للتقديم: {deadline}</div>
<p class="desc">{desc}</p>
<a class="btn" href="{apply}">قدّم الآن ↗</a>
<br>
<a class="app" href="{base}/">📱 حمّل تطبيق فُرصتك وشوف كل الفرص الجديدة أول بأول — مجانًا</a>
</div>
</div>
</body>
</html>
"""

INDEX = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>كل الفرص المنشورة | فُرصتك</title>
<meta name="description" content="تصفح أحدث الكورسات والمنح والتدريبات والوظايف المنشورة على فُرصتك.">
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;700;800;900&display=swap" rel="stylesheet">
<style>
body{{font-family:'Cairo',sans-serif;background:#F7F6FB;color:#1F2937;margin:0;line-height:1.8}}
.w{{max-width:860px;margin:0 auto;padding:24px 20px 48px}}
h1{{color:#1D2B64;font-weight:900}}
.i{{background:#fff;border-radius:16px;padding:18px 20px;margin-bottom:12px;box-shadow:0 4px 18px rgba(29,43,100,.07)}}
.i a{{color:#1D2B64;font-weight:800;text-decoration:none;font-size:1.05rem}}
.i .m{{color:#6B7280;font-size:.88rem;margin-top:4px}}
nav a{{color:#7C3AED;text-decoration:none}}
</style>
</head>
<body>
<div class="w">
<nav><a href="{base}/">فُرصتك</a> › كل الفرص</nav>
<h1>أحدث الفرص ({count})</h1>
{items}
</div>
</body>
</html>
"""


def fetch_opportunities():
    now = urllib.parse.quote(datetime.now(timezone.utc).isoformat())
    url = (
        f'{SUPABASE_URL}/rest/v1/opportunities'
        '?published=eq.true'
        '&is_demo=eq.false'
        f'&deadline=gt.{now}'
        '&select=id,title,organization,description,type,field,governorate,'
        'is_online,is_free,deadline,apply_url'
        '&order=created_at.desc&limit=200'
    )
    req = urllib.request.Request(
        url,
        headers={
            'apikey': SUPABASE_KEY,
            'Authorization': f'Bearer {SUPABASE_KEY}',
            'Accept': 'application/json',
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode('utf-8'))


def fmt_date(iso):
    try:
        dt = datetime.fromisoformat(iso.replace('Z', '+00:00'))
        return dt.strftime('%Y/%m/%d')
    except Exception:
        return iso


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    opps = fetch_opportunities()
    e = html.escape
    items = []
    urls = []

    for o in opps:
        oid = o['id']
        title = e(o['title'])
        org = e(o['organization'])
        desc = e(o['description'] or '')
        meta_desc = desc[:150] + ('…' if len(desc) > 150 else '')
        chips = [f'<span class="chip">{e(TYPES.get(o["type"], o["type"]))}</span>']
        if o.get('is_free'):
            chips.append('<span class="chip free">مجانية ✅</span>')
        if o.get('is_online'):
            chips.append('<span class="chip">أونلاين</span>')
        elif o.get('governorate'):
            chips.append(f'<span class="chip">📍 {e(o["governorate"])}</span>')
        if o.get('field'):
            chips.append(f'<span class="chip">{e(o["field"])}</span>')

        jsonld = json.dumps(
            {
                '@context': 'https://schema.org',
                '@type': 'JobPosting' if o['type'] == 'job' else 'Event',
                'title': o['title'],
                'description': o['description'] or '',
                'hiringOrganization': {
                    '@type': 'Organization',
                    'name': o['organization'],
                },
                'validThrough': o['deadline'],
                'url': f'{SITE_BASE}/o/{oid}.html',
            },
            ensure_ascii=False,
        )

        page = PAGE.format(
            title=title,
            org=org,
            meta_desc=meta_desc,
            canonical=f'{SITE_BASE}/o/{oid}.html',
            base=SITE_BASE,
            chips=''.join(chips),
            deadline=fmt_date(o['deadline']),
            desc=desc,
            apply=e(o['apply_url'], quote=True),
            jsonld=jsonld,
        )
        with open(f'{OUT_DIR}/{oid}.html', 'w', encoding='utf-8') as f:
            f.write(page)
        urls.append(f'{SITE_BASE}/o/{oid}.html')

        items.append(
            f'<div class="i"><a href="{oid}.html">{title}</a>'
            f'<div class="m">{org} — {e(TYPES.get(o["type"], o["type"]))}'
            f' · ⏰ {fmt_date(o["deadline"])}</div></div>'
        )

    listing = '\n'.join(items) or (
        '<div class="i">لا توجد فرص منشورة حاليًا — '
        'تابعنا قريبًا أو حمّل التطبيق ليصلك الجديد أول بأول.</div>'
    )
    with open(f'{OUT_DIR}/index.html', 'w', encoding='utf-8') as f:
        f.write(
            INDEX.format(
                base=SITE_BASE, count=len(items), items=listing
            )
        )

    with open('sitemap.xml', 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        f.write(f'  <url><loc>{SITE_BASE}/</loc></url>\n')
        f.write(f'  <url><loc>{SITE_BASE}/o/</loc></url>\n')
        for u in urls:
            f.write(f'  <url><loc>{u}</loc></url>\n')
        f.write('</urlset>\n')

    with open('robots.txt', 'w', encoding='utf-8') as f:
        f.write(f'User-agent: *\nAllow: /\nSitemap: {SITE_BASE}/sitemap.xml\n')

    print(f'generated {len(urls)} opportunity pages')


if __name__ == '__main__':
    main()
