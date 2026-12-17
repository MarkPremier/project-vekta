#!/usr/bin/env python3
"""Host test for tools/perf/presentmon_csv.py: synthetic PresentMon CSVs, their headers the column names of the
console application's README (2.6.1, 2.3.0 and 1.9.2, checked 2026-12-11; the tool writes them in another order,
which does not matter as columns are looked up by name), turned into a frames file that tools/perf/frametimes.py
reads. Two swap chains (the busiest is kept), an NA row (left out), --app, --displayed."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONV = os.path.join(ROOT, 'tools/perf/presentmon_csv.py')
FT = os.path.join(ROOT, 'tools/perf/frametimes.py')
fails = 0

# PresentMon 2.6.1, default options (VidPnSourceId, LayerIndex, FrameType, VideoBusy and PresentId need options)
V261 = ('Application,ProcessID,SwapChainAddress,PresentRuntime,SyncInterval,PresentFlags,AllowsTearing,PresentMode,'
        'CPUStartTime,MsCPUBusy,MsCPUWait,MsGPULatency,MsGPUTime,MsGPUBusy,MsGPUWait,DisplayLatency,DisplayedTime,'
        'MsAnimationError,AnimationTime,MsClickToPhotonLatency,MsAllInputToPhotonLatency,InstrumentedLatency,'
        'MsBetweenPresents,MsInPresentAPI,MsBetweenDisplayChange,MsUntilDisplayed,MsRenderPresentLatency,'
        'MsBetweenSimulationStart,MsPCLatency,MsBetweenAppStart')
V230 = ('Application,ProcessID,SwapChainAddress,PresentRuntime,SyncInterval,PresentFlags,AllowsTearing,PresentMode,'
        'CPUStartTime,FrameTime,CPUBusy,CPUWait,GPULatency,GPUTime,GPUBusy,GPUWait,DisplayLatency,DisplayedTime,'
        'AnimationError,ClickToPhotonLatency,AllInputToPhotonLatency')
V192 = ('Application,ProcessID,SwapChainAddress,Runtime,SyncInterval,PresentFlags,PresentMode,AllowsTearing,'
        'TimeInSeconds,QPCTime,msInPresentAPI,msUntilRenderComplete,msUntilDisplayed,Dropped,msBetweenPresents,'
        'msBetweenDisplayChange,WasBatched,DwmNotified')


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print('FAIL:', what)


def write_csv(path, header, present_col, display_col=None):
    cols = header.split(',')
    rows = []

    def row(app, pid, chain, present, display='NA'):
        r = dict.fromkeys(cols, '0')
        r.update(Application=app, ProcessID=pid, SwapChainAddress=chain)
        r[present_col] = present
        if display_col:
            r[display_col] = display
        rows.append(','.join(r[c] for c in cols))
    # KZ1HD.exe's swap chain: 6 frames, one with NA; a second small swap chain; another process with more frames
    for v in ('4.000', '4.000', '5.000', 'NA', '10.000', '4.000'):
        row('KZ1HD.exe', '1234', '0x00000210ABCD0000', v, '16.667')
    row('KZ1HD.exe', '1234', '0x00000210FFFF0000', '50.000')
    for _ in range(8):
        row('dwm.exe', '88', '0x0000000000000001', '16.667')
    with open(path, 'w', newline='') as f:
        f.write(header + '\n' + '\n'.join(rows) + '\n')


def run(*args):
    return subprocess.run([sys.executable, CONV, *args], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as t:
    for name, header, col, disp in (('2.6.1', V261, 'MsBetweenPresents', 'MsBetweenDisplayChange'),
                                    ('2.3.0', V230, 'FrameTime', 'DisplayedTime'),
                                    ('1.9.2', V192, 'msBetweenPresents', 'msBetweenDisplayChange')):
        csv_path = os.path.join(t, name + '.csv')
        write_csv(csv_path, header, col, disp)
        out = os.path.join(t, name + '.txt')
        r = run(csv_path, '-o', out, '--app', 'kz1hd.EXE')
        check(r.returncode == 0, '%s: exit 0, got %d: %s' % (name, r.returncode, r.stderr))
        lines = open(out).read().splitlines() if os.path.exists(out) else []
        check(lines[:1] == ['# presentmon KZ1HD.exe 1234 0x00000210ABCD0000 ' + col], '%s: tag line %r' % (name, lines[:1]))
        check(lines[1:] == ['4.000', '4.000', '5.000', '10.000', '4.000'], '%s: intervals %r' % (name, lines[1:]))
        check('0x00000210FFFF0000, 1 frames' in r.stderr, '%s: the other swap chain named on stderr' % name)
        d = json.loads(subprocess.run([sys.executable, FT, 'show', '--json', out], capture_output=True,
                                      text=True).stdout)
        s = d['files'][0]['stats']
        check(s['n'] == 5 and s['p50'] == 4.0 and s['max'] == 10.0 and s['stutters'] == 1,
              '%s: frametimes.py reads it: %r' % (name, s))
        # no --app: the busiest swap chain of any process
        r = run(csv_path)
        check(r.stdout.startswith('# presentmon dwm.exe 88 ') and r.stdout.count('\n') == 9, '%s: busiest' % name)
        r = run(csv_path, '--app', 'KZ1HD.exe', '--displayed')
        check(r.returncode == 0 and r.stdout.splitlines()[1:] == ['16.667'] * 6, '%s: --displayed' % name)
    # a CSV with no displayed-frame column: --displayed refuses it
    bare = os.path.join(t, 'bare.csv')
    write_csv(bare, 'Application,ProcessID,SwapChainAddress,MsBetweenPresents', 'MsBetweenPresents')
    r = run(bare, '--displayed')
    check(r.returncode == 1 and 'no MsBetweenDisplayChange or msBetweenDisplayChange or DisplayedTime column'
          in r.stderr, '--displayed refused without the column: %s' % r.stderr)
    r = run(os.path.join(t, '2.6.1.csv'), '--app', 'game.exe')
    check(r.returncode == 1 and 'no frames of game.exe' in r.stderr, 'an absent --app fails: %s' % r.stderr)

if fails:
    sys.exit(1)
print('ok   test_presentmon_csv')
