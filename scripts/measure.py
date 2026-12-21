#!/usr/bin/env python3
"""
Count main-thread Time Profiler samples spent drawing border images.

Usage: scripts/measure.py <trace.trace> [list-mounts=5]

Exports the time-profile table with `xctrace export`, keeps samples from the
main thread of the app, groups them into bursts of mounting work (samples under
RCTMountingManager, split on gaps > 300ms), and reports for each burst the
main-thread time spent in mounting, in RCTGetSolidBorderImage, and in
UIGraphicsImageRenderer under it (the actual bitmap drawing). Samples are 1ms.
"""
import io
import subprocess
import sys
import xml.etree.ElementTree as ET

MOUNT_FRAME = 'RCTMountingManager'
BORDER_FRAME = 'RCTGetSolidBorderImage'
RENDER_FRAME = 'UIGraphicsImageRenderer'
GAP_NS = 300_000_000


def export(trace):
    xpath = '/trace-toc/run[@number="1"]/data/table[@schema="time-profile"]'
    return subprocess.run(
        ['xcrun', 'xctrace', 'export', '--input', trace, '--xpath', xpath],
        check=True, capture_output=True,
    ).stdout


def rows(xml):
    # xctrace dedupes repeated values: the first occurrence has id="N", later
    # ones are <tag ref="N"/>.
    by_id = {}

    def resolve(el):
        if el is None:
            return None
        ref = el.get('ref')
        return by_id[ref] if ref is not None else el

    for _, el in ET.iterparse(io.BytesIO(xml), events=('end',)):
        if el.get('id') is not None:
            by_id[el.get('id')] = el
        if el.tag != 'row':
            continue
        time = resolve(el.find('sample-time'))
        thread = resolve(el.find('thread'))
        weight = resolve(el.find('weight'))
        backtrace = el.find('tagged-backtrace')
        if backtrace is None:
            backtrace = el.find('backtrace')
        backtrace = resolve(backtrace)
        frames = []
        if backtrace is not None:
            for f in backtrace.findall('frame'):
                f = resolve(f)
                frames.append(f.get('name') or '')
        yield (
            int(time.text),
            thread.get('fmt', '') if thread is not None else '',
            int(weight.text) if weight is not None else 1_000_000,
            frames,
        )


def main():
    trace = sys.argv[1]
    mounts = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    process = 'ReproducerApp'
    samples = sorted(
        (t, w, frames)
        for t, thread, w, frames in rows(export(trace))
        if thread.startswith('Main Thread') and process in thread
    )

    bursts = []
    last_mount_t = None
    for t, w, frames in samples:
        if not any(MOUNT_FRAME in f for f in frames):
            continue
        if last_mount_t is None or t - last_mount_t > GAP_NS:
            bursts.append({'start': t, 'kind': 'update', 'mount': 0, 'border': 0, 'render': 0})
        last_mount_t = t
        b = bursts[-1]
        b['mount'] += w
        if any('unmountChildComponentView' in f for f in frames):
            b['kind'] = 'unmount'
        elif b['kind'] == 'update' and any(' mountChildComponentView' in f for f in frames):
            b['kind'] = 'mount'
        if any(BORDER_FRAME in f for f in frames):
            b['border'] += w
            if any(RENDER_FRAME in f for f in frames):
                b['render'] += w

    ms = lambda ns: ns / 1e6
    print(f'{"t (s)":>7} {"kind":>8} {"mount ms":>9} {"border ms":>10} {"render ms":>10}')
    for b in bursts:
        print(f'{b["start"] / 1e9:7.2f} {b["kind"]:>8} {ms(b["mount"]):9.1f} '
              f'{ms(b["border"]):10.1f} {ms(b["render"]):10.1f}')

    # The first mount burst is the app's initial render; the last `mounts`
    # ones are the list mounts.
    lists = [b for b in bursts if b['kind'] == 'mount'][-mounts:]
    if not lists:
        return
    avg = lambda k, bs: sum(ms(b[k]) for b in bs) / len(bs)
    print(f'\nlist mounts: {len(lists)}')
    print(f'  avg main-thread mount time: {avg("mount", lists):.1f} ms')
    print(f'  avg in {BORDER_FRAME}: {avg("border", lists):.1f} ms '
          f'({avg("render", lists):.1f} ms of it in {RENDER_FRAME})')
    print(f'  first list mount: {ms(lists[0]["mount"]):.1f} ms mount, '
          f'{ms(lists[0]["border"]):.1f} ms border')


if __name__ == '__main__':
    main()
