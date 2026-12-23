"""地価公示（円/㎡）から店舗の坪単価を出す式を、実際の募集賃料に合わせて、data/rent.js に書き出す。
募集賃料は tools/rent_data.json（アットホームの貸店舗レポートから読み取った数字）。
新しい号が出たら rent_data.json の数字・issue・slug・title・url を書き換えて、これを動かす。
使い方: python3 tools/fit_rent.py [data フォルダ]
"""
import json, math, os, sys, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
D = (sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'data')).rstrip('/') + '/'
R = json.load(open(os.path.join(HERE, 'rent_data.json'), encoding='utf-8'))
def load(f, var):
    s = open(D + f, encoding='utf-8').read()
    return json.loads(s[s.index(var + '=') + len(var) + 1:].rstrip().rstrip(';'))
ST = load('stations.js', 'KSJ_ST'); CH = load('chika.js', 'KSJ_L01')
def hav(a, b, c, d):
    r = math.pi / 180; h = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))
xs, ys, rows = [], [], []
for name, (rent, rent1f, sts, lat0) in R['areas'].items():
    pts = [s for s in ST if s[0] in sts and abs(s[1] - lat0) < 0.05]
    near = [c for c in CH if c[3] == '商業地' and any(hav(c[0], c[1], s[1], s[2]) <= 800 for s in pts)]
    if not near: print('地点なし', name); continue
    price = statistics.median(c[2] for c in near)
    xs.append(math.log(price)); ys.append(math.log(rent)); rows.append((name, len(near), price, rent))
n = len(xs); mx = sum(xs) / n; my = sum(ys) / n
b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
a = my - b * mx
print('坪単価(円) = %.1f × 地価(円/㎡)^%.3f   （%dエリア）' % (math.exp(a), b, n))
err = []
for (name, k, price, rent), x in zip(rows, xs):
    est = math.exp(a + b * x); err.append((abs(est / rent - 1), name))
    print('%-12s 地点%3d 地価の中央値 %6d万円/㎡  募集賃料 %6d円  式 %6d円  差 %+5.1f%%' % (name, k, price / 1e4, rent, est, (est / rent - 1) * 100))
avg = sum(e for e, _ in err) / n * 100; mxe, mxn = max(err)
print('差の平均 %.1f%%  最大 %.1f%%（%s）' % (avg, mxe * 100, mxn))
fit = {'a': round(math.exp(a), 4), 'b': round(b, 5), 'range': [int(min(r[2] for r in rows)), int(max(r[2] for r in rows))], 'n': n,
       'errAvg': round(avg, 1), 'errMax': round(mxe * 100, 1), 'errMaxArea': mxn, 'issue': R['issue'], 'title': R['title'], 'url': R['url']}
open(D + 'rent.js', 'w', encoding='utf-8').write(
    '/* 家賃の式: 坪単価(円) = a × 地価(円/㎡)^b。アットホーム「%s」の飲食店可の募集賃料（%dエリア）に、国土数値情報の地価公示を合わせたもの。tools/fit_rent.py が作る */\nwindow.RENT_FIT=%s;\n'
    % (R['title'], n, json.dumps(fit, ensure_ascii=False, separators=(',', ':'))))
