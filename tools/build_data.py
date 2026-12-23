"""国土数値情報（国土交通省）の2つのデータから、シミュレーターが読む data/*.js を作る。
使い方: python3 build_data.py <S12の.geojson> <L01の.geojson> <出力フォルダ>
  S12 = 駅別乗降客数データ  https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-S12-2024.html
  L01 = 地価公示データ      https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-L01-2026.html
tools/update_data.py からは build_stations / build_chika を1つずつ呼ぶ。
"""
import json, sys, collections, re

def build_stations(s12, out):
    # ---- 駅別乗降客数: 駅グループ（乗換駅をまとめた単位）ごとに合計 ----
    fs = json.load(open(s12, encoding='utf-8'))['features']
    keys = sorted(k for k in fs[0]['properties'] if re.fullmatch(r'S12_\d{3}', k))
    last = int(keys[-1][4:])                      # 最新年の乗降客数の列番号
    first = 9                                     # 2011年の乗降客数の列番号
    year_of = lambda col: 2011 + (col - first) // 4
    latest_year = year_of(last)
    g = collections.defaultdict(lambda: {'n': '', 'x': 0.0, 'y': 0.0, 'c': 0, 'rid': collections.Counter()})
    for f in fs:
        p = f['properties']; geo = f['geometry']
        cs = geo['coordinates'] if geo['type'] == 'LineString' else [c for part in geo['coordinates'] for c in part]
        mx = sum(c[0] for c in cs) / len(cs); my = sum(c[1] for c in cs) / len(cs)
        e = g[p['S12_001g']]; e['n'] = e['n'] or p['S12_001']; e['x'] += mx; e['y'] += my; e['c'] += 1
        for col in range(first, last + 1, 4):
            v = p.get('S12_%03d' % col)
            if v: e['rid'][col] += v
    st = []
    for e in g.values():
        cols = [c for c in sorted(e['rid'], reverse=True) if e['rid'][c] > 0]
        if not cols: continue
        col = cols[0]
        st.append([e['n'], round(e['y'] / e['c'], 5), round(e['x'] / e['c'], 5), int(e['rid'][col]), year_of(col)])
    st.sort(key=lambda r: -r[3])
    open(out + '/stations.js', 'w', encoding='utf-8').write(
        '/* 出典: 国土数値情報（駅別乗降客数データ）国土交通省。最新年=%d年。[駅名,緯度,経度,1日の乗降客数,年] */\nwindow.KSJ_ST_YEAR=%d;\nwindow.KSJ_ST=%s;\n'
        % (latest_year, latest_year, json.dumps(st, ensure_ascii=False, separators=(',', ':'))))
    return len(st), latest_year


def build_chika(l01, out):
    # ---- 地価公示: 標準地ごとの価格（円/㎡） ----
    fs = json.load(open(l01, encoding='utf-8'))['features']
    USE = {'000': '住宅地', '003': '宅地見込地', '005': '商業地', '007': '準工業地', '009': '工業地', '010': '調整区域内宅地', '013': '林地'}
    rows = []; year = 0
    for f in fs:
        p = f['properties']; x, y = f['geometry']['coordinates'][:2]
        year = p['L01_007']
        addr = (p.get('L01_025') or '').replace('\u3000', ' ').strip()
        addr = re.sub(r'^\S+[都道府県]\s*', '', addr)[:28]
        rows.append([round(y, 5), round(x, 5), int(p['L01_008']), USE.get(p['L01_002'], 'その他'), int(p.get('L01_058') or 0), p.get('L01_051') or '', addr])
    open(out + '/chika.js', 'w', encoding='utf-8').write(
        '/* 出典: 国土数値情報（地価公示データ）国土交通省。%d年。[緯度,経度,価格(円/㎡),用途,容積率(%%),用途地域,所在] */\nwindow.KSJ_L01_YEAR=%d;\nwindow.KSJ_L01=%s;\n'
        % (year, year, json.dumps(rows, ensure_ascii=False, separators=(',', ':'))))
    return len(rows), year


if __name__ == '__main__':
    s12, l01, out = sys.argv[1:4]
    print('stations', *build_stations(s12, out), '| chika', *build_chika(l01, out))
