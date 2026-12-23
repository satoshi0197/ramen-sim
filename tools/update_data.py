"""データに新しい版が出ていないかを見て、出ていたら data/*.js を作り直す。毎月1回、GitHub の予約実行が動かす。
見るもの:
  1. 地価公示（国土数値情報 L01）       … 次の版の zip があるか
  2. 駅別乗降客数（国土数値情報 S12）   … 次の版の zip があるか
  3. 全国の人流オープンデータ            … 新しい年（settei.json の min_new_year 以降）が入ったか
  4. アットホームの貸店舗レポート        … 新しい号のページがあるか（数字の読み取りは人がやるので、知らせるだけ）
入れ替える前に点検し、通らなければ入れ替えない。知らせることは update_notes.md に書く（予約実行が Issue にする）。
使い方: python3 tools/update_data.py                … ふだん
        python3 tools/update_data.py --pretend L01=25 … 試し。今の版を1つ古いことにして、作り直しと点検を通す
"""
import io, json, math, os, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
SETTEI = os.path.join(HERE, 'settei.json')
NOTES = os.path.join(ROOT, 'update_notes.md')
UA = {'User-Agent': 'Mozilla/5.0'}
sys.path.insert(0, HERE)
import build_data

# 点検に使う5か所（名前、緯度、経度）
SPOTS = [('渋谷', 35.6595, 139.7005), ('新橋', 35.6664, 139.7583), ('高円寺', 35.7053, 139.6497), ('初台', 35.6813, 139.6859), ('松本', 36.2307, 137.9642)]
notes, changed = [], []


def get(url, timeout=300):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def exists(url):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA, method='HEAD'), timeout=60)
        return r.status == 200 and 'zip' in (r.headers.get('Content-Type') or '')
    except Exception:
        return False


def load_js(path, var):
    s = open(path, encoding='utf-8').read()
    return json.loads(s[s.index('window.' + var + '=') + len(var) + 8:].split(';\n')[0].rstrip().rstrip(';'))


def hav(a, b, c, d):
    r = math.pi / 180
    h = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def mesh(lat, lon):
    p = int(lat * 1.5); u = int(lon - 100); a = (lat * 60) % 40; q = int(a / 5)
    b = (lon - int(lon)) * 60; v = int(b / 7.5); r = int((a % 5) * 2); w = int((b % 7.5) * 60 / 45)
    return '%d%d%d%d%d%d' % (p, u, q, v, r, w)


def check(kind, new_path, old_path):
    """入れ替える前の点検。だめな理由の一覧を返す（空なら合格）"""
    bad = []
    var = {'stations': 'KSJ_ST', 'chika': 'KSJ_L01', 'jinryu': 'JINRYU'}[kind]
    new = load_js(new_path, var)
    old = load_js(old_path, var) if os.path.exists(old_path) else []
    if old and len(new) < len(old) * 0.8:
        bad.append('件数が前の版の8割より少ない（前 %d → 今 %d）' % (len(old), len(new)))
    for name, lat, lon in SPOTS:
        if kind == 'stations' and not any(s[0] == name and hav(lat, lon, s[1], s[2]) < 1500 and s[3] > 0 for s in new):
            bad.append('%s駅の乗降客数が取れない' % name)
        if kind == 'chika' and not any(hav(lat, lon, c[0], c[1]) < 1500 and c[2] > 0 for c in new):
            bad.append('%sの近く1.5kmに地価の地点がない' % name)
        if kind == 'jinryu' and not (new.get(mesh(lat, lon)) or [0])[0] > 0:
            bad.append('%sのメッシュに平日昼の人数がない' % name)
    return bad


def swap(kind, tmpdir, label):
    fn = kind + '.js'
    bad = check(kind, os.path.join(tmpdir, fn), os.path.join(DATA, fn))
    if bad:
        notes.append('### %s：新しい版がありましたが、点検で止めました（入れ替えていません）\n' % label + '\n'.join('- ' + b for b in bad))
        print('点検で止めました', label, bad)
        return False
    shutil.move(os.path.join(tmpdir, fn), os.path.join(DATA, fn))
    changed.append(label)
    print('入れ替えました', label)
    return True


def ksj(code, cur, pick, builder, kind, label):
    """国土数値情報。今の版より新しい版の zip があれば、いちばん新しいものを取って作り直す"""
    url = lambda v: 'https://nlftp.mlit.go.jp/ksj/gml/data/%s/%s-%02d/%s-%02d_GML.zip' % (code, code, v, code, v)
    new = cur
    while exists(url(new + 1)):
        new += 1
    if new == cur:
        print('%s：新しい版なし（今は %s-%02d）' % (label, code, cur))
        return cur
    print('%s：新しい版 %s-%02d を取ります' % (label, code, new))
    with tempfile.TemporaryDirectory() as t:
        z = zipfile.ZipFile(io.BytesIO(get(url(new))))
        names = [n for n in z.namelist() if n.endswith('.geojson') and pick(n)]
        if not names:
            notes.append('### %s：%s-%02d の中に読めるファイル（geojson）が見つかりません（入れ替えていません）' % (label, code, new))
            return cur
        z.extract(names[0], t)
        try:
            print(' ', builder(os.path.join(t, names[0]), t))
        except Exception as e:
            notes.append('### %s：%s-%02d から作り直せませんでした（入れ替えていません）\n- %r' % (label, code, new, e))
            return cur
        return new if swap(kind, t, '%s（%s-%02d）' % (label, code, new)) else cur


def jinryu(cfg):
    pkg = json.loads(get('https://www.geospatial.jp/ckan/api/3/action/package_show?id=mlit-1km-fromto', 60))['result']
    if pkg['metadata_modified'] == cfg.get('modified'):
        print('人流データ：変わりなし（今は %s年）' % cfg['year'])
        return
    res = sorted((r for r in pkg['resources'] if r['name'].startswith('monthly_mdp_mesh1km_')), key=lambda r: int(r.get('size') or 0))
    z = zipfile.ZipFile(io.BytesIO(get(res[0]['url'])))          # いちばん小さい県の zip で、入っている年を見る
    years = sorted({int(n.split('/')[1]) for n in z.namelist() if n.endswith('.zip') and n.split('/')[1].isdigit()})
    newest = years[-1]
    print('人流データ：ページが更新されています。入っている年', years)
    if newest >= cfg.get('min_new_year', 2022) and newest > cfg['year']:
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, 'out'); os.makedirs(out)
            subprocess.run([sys.executable, os.path.join(HERE, 'build_jinryu.py'), os.path.join(t, 'work'), out, str(newest)], check=True)
            if swap('jinryu', out, '人流データ（%d年）' % newest):
                cfg['year'] = newest
    cfg['modified'] = pkg['metadata_modified']


def athome(cfg):
    html = get('https://www.athome.co.jp/corporate/news/data/market/', 60).decode('utf-8', 'ignore')
    found = sorted(set(re.findall(r'kashitenpo-\d{4}-[a-z]+half', html)))
    new = [s for s in found if s not in cfg['known']]
    if not new:
        print('アットホームの貸店舗レポート：新しい号なし')
        return
    for s in new:
        notes.append('### アットホームの貸店舗レポートに新しい号が出ています\n- https://www.athome.co.jp/corporate/news/data/market/%s/\n- 表の数字を tools/rent_data.json に入れて `python3 tools/fit_rent.py` を動かすと、家賃の式が新しくなります（Claude に「募集賃料の新しい号を取り込んで」と頼めます）' % s)
        cfg['known'].append(s)
    print('アットホームの貸店舗レポート：新しい号', new)


def main():
    cfg = json.load(open(SETTEI, encoding='utf-8'))
    before = json.dumps(cfg, sort_keys=True)
    if '--pretend' in sys.argv:                                  # 試し：今の版を古いことにする
        for kv in sys.argv[sys.argv.index('--pretend') + 1].split(','):
            k, v = kv.split('='); cfg['ksj'][k] = int(v)
    steps = [
        ('地価公示', lambda: cfg['ksj'].__setitem__('L01', ksj('L01', cfg['ksj']['L01'], lambda n: True, build_data.build_chika, 'chika', '地価公示'))),
        ('駅別乗降客数', lambda: cfg['ksj'].__setitem__('S12', ksj('S12', cfg['ksj']['S12'], lambda n: 'Shift-JIS' not in n, build_data.build_stations, 'stations', '駅別乗降客数'))),
        ('人流データ', lambda: jinryu(cfg['jinryu'])),
        ('アットホーム', lambda: athome(cfg['athome'])),
    ]
    for label, fn in steps:
        try:
            fn()
        except Exception as e:                                   # 1つ見られなくても、ほかは続ける
            print('%s：見られませんでした %r' % (label, e))
            notes.append('### %s：新しい版があるかを見られませんでした\n- %r' % (label, e))
    if any(c.startswith(('地価公示', '駅別乗降客数')) for c in changed):   # 地価や駅が変わったら、家賃の式も合わせ直す
        subprocess.run([sys.executable, os.path.join(HERE, 'fit_rent.py'), DATA], check=True)
    if changed:
        notes.insert(0, '### データを新しい版に入れ替えました\n' + '\n'.join('- ' + c for c in changed))
    if json.dumps(cfg, sort_keys=True) != before:
        open(SETTEI, 'w', encoding='utf-8').write(json.dumps(cfg, ensure_ascii=False, indent=1))
    if notes:
        open(NOTES, 'w', encoding='utf-8').write('\n\n'.join(notes) + '\n')
    elif os.path.exists(NOTES):
        os.remove(NOTES)
    print('入れ替えたもの:', changed or 'なし', '／ 知らせること:', len(notes), '件')


if __name__ == '__main__':
    main()
