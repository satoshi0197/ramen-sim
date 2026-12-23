"""国土交通省「全国の人流オープンデータ（1kmメッシュ）」から data/jinryu.js を作る。
出どころ: https://www.geospatial.jp/ckan/dataset/mlit-1km-fromto （政府標準利用規約）
使い方: python3 build_jinryu.py <作業フォルダ> <出力フォルダ> [年=2019]
  作業フォルダに 47都道府県分の monthly_mdp_mesh1km_XX.zip を取ってきて、年平均を出す。
  dayflag: 0=休日 1=平日 2=全日 / timezone: 0=昼(11〜14時台) 1=深夜(1〜4時台) 2=終日
"""
import sys, os, io, csv, json, zipfile, urllib.request, collections

work, out = sys.argv[1], sys.argv[2]
year = sys.argv[3] if len(sys.argv) > 3 else '2019'
os.makedirs(work, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0'}
pkg = json.loads(urllib.request.urlopen(urllib.request.Request(
    'https://www.geospatial.jp/ckan/api/3/action/package_show?id=mlit-1km-fromto', headers=UA), timeout=60).read())['result']
res = [r for r in pkg['resources'] if r['name'].startswith('monthly_mdp_mesh1km_')]
assert len(res) == 47, len(res)

# (mesh) -> [平日昼の合計, 休日昼の合計, 平日深夜の合計]、月ごとに足して最後に月数で割る
tot = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
months = set()
for r in sorted(res, key=lambda r: r['name']):
    fn = os.path.join(work, r['url'].split('/')[-1])
    if not os.path.exists(fn) or os.path.getsize(fn) < 1000:
        import time
        for attempt in range(5):          # 続けて取ると断られることがあるので、間をあけて取り直す
            try:
                body = urllib.request.urlopen(urllib.request.Request(r['url'], headers=UA), timeout=300).read(); break
            except Exception as e:
                print('  取り直し', r['name'], e, flush=True); time.sleep(20 * (attempt + 1))
        else:
            raise SystemExit('取れませんでした: ' + r['name'])
        open(fn, 'wb').write(body)
    z = zipfile.ZipFile(fn)
    for n in z.namelist():
        parts = n.split('/')
        if not n.endswith('.zip') or parts[1] != year: continue
        months.add(parts[2])
        inner = zipfile.ZipFile(io.BytesIO(z.read(n)))
        rd = csv.reader(io.StringIO(inner.read(inner.namelist()[0]).decode('utf-8-sig')))
        next(rd)
        for mesh, pref, city, y, m, day, tz, pop in rd:
            k = {('1', '0'): 0, ('0', '0'): 1, ('1', '1'): 2}.get((day, tz))
            if k is not None: tot[mesh][k] += float(pop)
    print(r['name'], len(tot), flush=True)
nm = len(months)
data = {m: [round(v[0] / nm), round(v[1] / nm), round(v[2] / nm)] for m, v in tot.items()}
open(os.path.join(out, 'jinryu.js'), 'w', encoding='utf-8').write(
    '/* 出典: 全国の人流オープンデータ（1kmメッシュ別の滞在人口）国土交通省。%s年の%dか月の平均。{メッシュ番号:[平日の昼,休日の昼,平日の深夜]}（人。昼=11〜14時台、深夜=1〜4時台） */\nwindow.JINRYU_YEAR=%s;\nwindow.JINRYU=%s;\n'
    % (year, nm, year, json.dumps(data, separators=(',', ':'))))
print('meshes', len(data), 'months', nm)
