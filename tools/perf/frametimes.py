#!/usr/bin/env python3
"""Present intervals and soak tests of the recompiled Killzone 1 HD (port/kz1hd/perf.cpp).

  frametimes.py show <frames.txt> [<other.txt>]   percentiles and histogram of each file
                                                  (all windows together); with two, the change
  frametimes.py soak <dir>                         a tools/perf/soak.sh run: memory growth per
                                                  hour and fps per loop
  frametimes.py heap <dir|game.log>                the game's heap per level from the [kz-stats]
                                                  lines (KZ_STATS=1): gheap min/max/last, the
                                                  smallest top chunk, host heap max, rumble slots

  --json (either form)                            the same numbers as one JSON document on stdout

A frames file is what KZ_PERF_OUT appends: "# <tag>" and one interval in ms per line.
"""
import json
import re
import sys

EDGES = [4.17, 6.06, 6.94, 8.33, 11.1, 16.7, 33.3]   # 240, 165, 144, 120, 90, 60, 30 Hz


def load(path):
    t = []
    with open(path) as f:
        for line in f:
            if line[:1] not in ('#', '\n'):
                t.append(float(line))
    return t


def stats(t):
    s = sorted(t)
    n = len(s)

    def pct(p):
        return s[min(n - 1, int(p * (n - 1) + 0.5))]

    def low(frac):
        k = max(1, int(n * frac))
        return 1000.0 * k / sum(s[n - k:])

    med = pct(0.5)
    return {'n': n, 'fps': 1000.0 * n / sum(s), 'p50': med, 'p90': pct(0.9), 'p99': pct(0.99),
            'p99.9': pct(0.999), 'max': s[-1], '1% low': low(0.01), '0.1% low': low(0.001),
            'stutters': sum(1 for x in s if x > 2 * med)}


def counts(t):
    """per histogram bucket: (low edge ms, high edge ms or None, share %)"""
    n = [0] * (len(EDGES) + 1)
    for x in t:
        b = 0
        while b < len(EDGES) and x >= EDGES[b]:
            b += 1
        n[b] += 1
    return [(0.0 if b == 0 else EDGES[b - 1], EDGES[b] if b < len(EDGES) else None, 100.0 * c / len(t))
            for b, c in enumerate(n)]


def histogram(t):
    rows = []
    for lo, hi, share in counts(t):
        rows.append('  %6s-%-6s ms %6.2f%% %s' % ('0' if lo == 0 else '%.2f' % lo, 'inf' if hi is None else '%.2f' % hi,
                                                share, '#' * int(share / 2 + 0.5)))
    return rows


CHANGE_KEYS = ('fps', 'p50', 'p99', 'p99.9', '1% low', '0.1% low')


def show_data(paths):
    files = []
    for p in paths:
        t = load(p)
        f = {'file': p, 'stats': stats(t) if t else None,
             'histogram': [{'from_ms': lo, 'to_ms': hi, 'percent': sh} for lo, hi, sh in counts(t)] if t else []}
        files.append(f)
    res = [f['stats'] for f in files if f['stats']]
    change = None
    if len(res) == 2:
        a, b = res
        change = {k: 100.0 * (b[k] - a[k]) / a[k] for k in CHANGE_KEYS if a[k]}
    return {'schema_version': 1, 'report': 'frametimes', 'files': files, 'change_percent': change}


def show(paths):
    d = show_data(paths)
    for f in d['files']:
        p, s = f['file'], f['stats']
        if not s:
            print('%s: no intervals' % p)
            continue
        print('%s: %d frames, %.1f fps; ms p50 %.2f p90 %.2f p99 %.2f p99.9 %.2f max %.2f; '
              '1%% low %.1f fps, 0.1%% low %.1f fps; %d stutters' %
              (p, s['n'], s['fps'], s['p50'], s['p90'], s['p99'], s['p99.9'], s['max'],
               s['1% low'], s['0.1% low'], s['stutters']))
        print('\n'.join(histogram(load(p))))
    if d['change_percent'] is not None:
        print('change (second vs first): ' + ', '.join('%s %+.1f%%' % (k, v) for k, v in d['change_percent'].items()))


def slope(xs, ys):
    """least squares, units of y per unit of x"""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    d = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / d if d else 0.0


def soak_data(d):
    rows = []
    with open(d + '/samples.csv') as f:
        head = f.readline().strip().split(',')   # by name: older runs have only the first six columns
        for line in f:
            if not line.startswith('#'):   # "# soak: thermal abort ..."
                rows.append(dict(zip(head, (float(v) for v in line.strip().split(',')))))
    out = {'schema_version': 1, 'report': 'soak', 'dir': d, 'samples': len(rows), 'series': None, 'loops': []}
    if len(rows) < 3:
        return out
    # the first loop's level load grows memory on its own: from the first loop's end on
    start = next((r for r in rows if r['loops'] >= 1), rows[0])
    rows = [r for r in rows if r['t_s'] >= start['t_s']] or rows
    hours = [r['t_s'] / 3600.0 for r in rows]
    out['hours'] = (rows[-1]['t_s'] - rows[0]['t_s']) / 3600.0
    out['loop_count'] = int(rows[-1]['loops'])
    out['series'] = {}
    for col, name, unit in (('rss_mb', 'RSS', 'MB'), ('vram_mb', 'VRAM', 'MB'), ('threads', 'threads', ''),
                            ('fds', 'fds', ''), ('gheap_mib', 'gheap', 'MiB'), ('gtop_mib', 'gtop', 'MiB'),
                            ('rumble_slots', 'rumble', ''), ('cpu_c', 'CPU', 'C')):
        if col not in rows[0]:
            continue
        ys = [r[col] for r in rows]
        out['series'][name] = {'unit': unit, 'first': ys[0], 'last': ys[-1], 'per_hour': slope(hours, ys)}
    with open(d + '/game.log', errors='replace') as f:
        for line in f:
            m = re.match(r'\[route\] loop (\d+) \w+: (\d+) frames in [\d.]+ s = ([\d.]+) fps, 1% low ([\d.]+)', line)
            if m:
                out['loops'].append({'loop': int(m.group(1)), 'frames': int(m.group(2)), 'fps': float(m.group(3)),
                                     'low1_fps': float(m.group(4))})
    return out


def soak(d):
    o = soak_data(d)
    if o['series'] is None:
        print('soak %s: too few samples (%d)' % (d, o['samples']))
        return
    print('soak %s: %.2f h sampled, %d loops' % (d, o['hours'], o['loop_count']))
    for name, v in o['series'].items():
        print('  %-7s %9.1f -> %9.1f %s, %+.2f %s/h (least squares)' %
              (name, v['first'], v['last'], v['unit'], v['per_hour'], v['unit'] or 'per'))
    loops = o['loops']
    if loops:
        fps = [l['fps'] for l in loops]
        print('  fps per loop: first %.1f, last %.1f, min %.1f, max %.1f (1%% low first %.1f, last %.1f)' %
              (fps[0], fps[-1], min(fps), max(fps), loops[0]['low1_fps'], loops[-1]['low1_fps']))
        if len(loops) > 2:
            print('  fps trend %+.2f per loop' % slope([l['loop'] for l in loops], fps))


STATS_RX = re.compile(r'\[kz-stats\] t=(\d+)s .*?heap=(\d+)MB .*gheap=([\d.]+)MiB gtop=([\d.]+)MiB '
                      r'rumble=(\d+)/(\d+) level=(\S+)')


def heap_data(path):
    """per level, in order of first visit; a visit is a run of lines with the same level= (a level whose name does not
    change between two loads counts as one visit)"""
    log = path + '/game.log' if not path.endswith('.log') else path
    levels, last, prev_t = {}, None, 0
    with open(log, errors='replace') as f:
        for line in f:
            m = STATS_RX.search(line)
            if not m:
                continue
            t, host, g, top, n, cap, lvl = m.groups()
            t, g, top = int(t), float(g), float(top)
            v = levels.setdefault(lvl, {'level': lvl, 'visits': 0, 'samples': 0, 'seconds': 0, 'first_t': t, 'last_t': t,
                                        'gheap_min': g, 'gheap_max': g, 'gtop_min': top, 'host_heap_max': 0,
                                        'rumble_first': int(n), 'rumble_max': 0, 'rumble_cap_max': 0})
            v['visits'] += lvl != last
            v['seconds'] += t - prev_t if lvl == last else 0  # time in this level only, not in levels between visits
            last, prev_t = lvl, t
            v['samples'] += 1
            v['last_t'] = t
            v['gheap_min'], v['gheap_max'], v['gheap_last'] = min(v['gheap_min'], g), max(v['gheap_max'], g), g
            v['gtop_min'] = min(v['gtop_min'], top)
            v['host_heap_max'] = max(v['host_heap_max'], int(host))
            v['rumble_last'] = int(n)
            v['rumble_max'] = max(v['rumble_max'], int(n))
            v['rumble_cap_max'] = max(v['rumble_cap_max'], int(cap))
    return {'schema_version': 1, 'report': 'heap', 'log': log, 'levels': list(levels.values())}


def heap(path):
    d = heap_data(path)
    if not d['levels']:
        print('heap %s: no [kz-stats] lines with gheap= (KZ_STATS=1, a build from 0.9.0 on)' % d['log'])
        return
    print('heap %s (MiB; rumble = slots, first -> last, max, capacity max)' % d['log'])
    print('  %-24s %6s %7s %9s %9s %9s %9s %9s %s' %
          ('level', 'visits', 'minutes', 'gheap min', 'max', 'last', 'gtop min', 'host max', 'rumble'))
    for v in d['levels']:
        print('  %-24s %6d %7.1f %9.1f %9.1f %9.1f %9.1f %9d %d -> %d, %d, %d' %
              (v['level'], v['visits'], v['seconds'] / 60.0, v['gheap_min'], v['gheap_max'],
               v['gheap_last'], v['gtop_min'], v['host_heap_max'], v['rumble_first'], v['rumble_last'],
               v['rumble_max'], v['rumble_cap_max']))


def main():
    args = [a for a in sys.argv[1:] if a != '--json']
    as_json = '--json' in sys.argv[1:]
    if len(args) >= 2 and args[0] == 'show':
        if as_json:
            json.dump(show_data(args[1:3]), sys.stdout, indent=1)
            print()
        else:
            show(args[1:3])
    elif len(args) == 2 and args[0] == 'soak':
        if as_json:
            json.dump(soak_data(args[1]), sys.stdout, indent=1)
            print()
        else:
            soak(args[1])
    elif len(args) == 2 and args[0] == 'heap':
        if as_json:
            json.dump(heap_data(args[1]), sys.stdout, indent=1)
            print()
        else:
            heap(args[1])
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == '__main__':
    main()
