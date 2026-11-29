#!/usr/bin/env python3
"""Measure active right panels and paused render states in one Tk/Chromium session.

Run on Linux X11 or XWayland with a window large enough for the native panels.
Use both harnesses from the release under test. For historical menu-occlusion
results, use that revision's companion harnesses and matching --source-root.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urljoin

from check_reference_app_session import Acceptance, REFERENCES, digest, window_size
from reference_capture_evidence import EvidenceError, attach, original_script_hashes


class Mismatch(RuntimeError):
    """A measured violation with a fixed, public diagnostic."""


class DocumentCounter:
    def __init__(self, browser):
        self.browser = browser
        response = browser.call('Runtime.evaluate', expression='''({
          stage:window.pocketReferenceStage, bridge:window.pocketPiReference, doc:document,
          sampleCanvas:new OffscreenCanvas(64,64)
        })''')
        self.handle = response['result']['objectId']

    def sample(self):
        response = self.browser.call('Runtime.callFunctionOn', objectId=self.handle, returnByValue=True,
                                     functionDeclaration='''function() {
          if (this.stage !== window.pocketReferenceStage || this.bridge !== window.pocketPiReference ||
              this.doc !== document || !this.stage || !this.bridge) return null;
          const d=this.stage.diagnostics(), b=this.bridge;
          const ctx = this.sampleCanvas.getContext('2d', {willReadFrequently:true});
          ctx.globalCompositeOperation = 'copy';
          ctx.drawImage(document.getElementById('reference-art'), 0, 0, 64, 64);
          const pixels = ctx.getImageData(0, 0, 64, 64).data;
          let checksum = 2166136261;
          for (const byte of pixels) checksum = Math.imul(checksum ^ byte, 16777619);
          return {pixels:checksum >>> 0, ready:d.ready && b.ready, character:d.character, draws:d.frames, frame:d.frame,
                  bridge_draws:b.frames, mood:b.mood, animation:b.animation,
                  presentation:b.presentation, bridge_visible:b.visible, document_hidden:document.hidden};
        }''')
        value = response['result'].get('value')
        if value is None:
            raise Mismatch('browser document or renderer identity changed')
        if not value['ready'] or any(type(value[k]) is not int for k in ('frame', 'draws', 'bridge_draws', 'pixels')):
            raise Mismatch('live renderer diagnostics unavailable')
        return value


def measure(session, view, counter):
    proc = session.views[view]['process']
    window = view._window
    generation = view.generation
    canvas = session.display.canvas.winfo_id()
    selected = session.app.state.character
    started = time.monotonic()
    last_draws = None

    def read():
        nonlocal last_draws
        if (session.display.original_ascii is not view or view._process is not proc or proc.poll() is not None
                or view.generation != generation or view._snapshot.get('generation') != generation or view._window != window):
            raise Mismatch('owned browser session changed')
        child = session.child(view)
        if not child or child['parent'] != canvas:
            raise Mismatch('renderer detached from original canvas')
        map_observed = time.monotonic() - started
        row = counter.sample()
        if row['character'] != selected or row['presentation'] != 'companion':
            raise Mismatch('selected character or presentation changed')
        if last_draws is not None and row['draws'] < last_draws:
            raise Mismatch('stage counter reset')
        last_draws = row['draws']
        ui = session.display.touch_ui
        dialog = session.display.chat_dialog
        settings = session.display.ai_settings_dialog
        sheet = ui.current_sheet() if ui.drawer.winfo_viewable() else None
        return dict(row, t_s=round(time.monotonic()-started, 4), map_observed_s=round(map_observed, 4),
                    map_state=child['map_state'],
                    action_selected=view._snapshot.get('action') is not None,
                    presenting=session.display.reference_presenting, active=view._snapshot.get('active'),
                    sheet=sheet, side_panel=session.side_panel(sheet) if sheet else None,
                    modal=bool(settings and not settings.closed),
                    modal_mapped=bool(settings and not settings.closed and settings.window.winfo_viewable()),
                    cleaning=bool(session.app.clean_until),
                    chat=bool(dialog and not dialog.closed and dialog.window.winfo_viewable()))

    def phase(name, *, sheet=None, chat=False, modal=False, cleaning=False, rest=False, action=None):
        entry = {'name': name, 'samples': [], 'status': 'pending'}
        session.result['phases'].append(entry)
        if action:
            action()
        hidden = modal or cleaning
        def matches(row):
            return (row['map_state'] == (0 if hidden else 2) and row['active'] is (not hidden)
                    and row['presenting'] is (not hidden) and row['sheet'] == sheet
                    and (sheet is None or row['side_panel'] is not None)
                    and row['chat'] is chat and row['modal'] is modal and row['cleaning'] is cleaning
                    and (hidden or not row['document_hidden'])
                    and not row['action_selected']
                    and row['animation'] is (not rest) and row['mood'] == 'idle' and (not rest or row['frame'] == 72))

        deadline = time.monotonic() + 6
        settling = []
        first_unmapped = None
        while first_unmapped is not None or time.monotonic() < deadline:
            row = read()
            entry['last_transition_sample'] = row
            if hidden and row['map_state'] == 0 and first_unmapped is None:
                first_unmapped = row['map_observed_s']
                entry.update(first_unmapped_s=first_unmapped, settling_samples=settling,
                             last_draw_change_interval_s_after_unmap=None)
            if first_unmapped is not None:
                previous = settling[-1] if settling else None
                settling.append(row)
                if row['map_state'] != 0:
                    entry.update(status='failed', reason='remapped before bridge hidden signal')
                    return
                elapsed = round(row['t_s'] - first_unmapped, 4)
                entry['settling_draws_delta'] = row['draws'] - settling[0]['draws']
                changed = previous and any(row[k] != previous[k] for k in ('draws', 'bridge_draws', 'frame', 'pixels'))
                if changed:
                    entry['last_draw_change_interval_s_after_unmap'] = [
                        round(previous['map_observed_s']-first_unmapped, 4), round(elapsed, 4)]
                # The bridge clears visible on inputEpoch changes. This browser-side
                # signal supplements the X11 unmap. It is not an active-state ACK.
                if row['bridge_visible'] is False:
                    entry['first_bridge_hidden_s_after_unmap'] = elapsed
                    if elapsed <= 1.2:
                        break  # This exact row is the first sample of the plateau.
                if elapsed >= 1.2:
                    entry.update(status='failed', reason='no bridge hidden signal observed within 1.2s of unmap')
                    return
            elif not hidden and matches(row) and row['bridge_visible'] is True:
                break
            session.pump(.08)
        else:
            entry.update(status='failed', reason='did not reach requested UI and renderer state')
            return
        if not hidden:
            session.pump(.35)
            row = read()
        samples = entry['samples']
        modal_mapped = False
        while True:
            samples.append(row)
            elapsed = round(row['t_s'] - samples[0]['t_s'], 4)
            entry['elapsed_s'] = elapsed
            if (hidden or rest) and any(row[k] != samples[0][k] for k in ('draws', 'bridge_draws', 'frame', 'pixels')):
                entry.update(status='failed', reason='draw count, source frame or pixels changed during pause')
                return
            if not matches(row) or row['bridge_visible'] is not (not hidden):
                entry.update(status='failed', reason='lost requested UI or renderer state during measurement')
                return
            if modal:
                if row['modal_mapped']:
                    modal_mapped = True
                    entry.setdefault('modal_mapped_s_after_signal', elapsed)
                elif modal_mapped or elapsed >= 1.2:
                    entry.update(status='failed', reason='AI settings modal did not remain mapped')
                    return
            if hidden and len(samples) >= 3 and elapsed >= .25:
                entry.setdefault('quiet_confirmed_s_after_signal', elapsed)
            if elapsed >= 1.5:
                break
            session.pump(.12)
            row = read()
        if elapsed > 2 or len(samples) < 5:
            entry.update(status='unverified', reason='insufficient sampling cadence')
            return
        for key in ('draws', 'bridge_draws'):
            counts = [item[key] for item in samples]
            entry[key + '_delta'] = counts[-1] - counts[0]
            if counts != sorted(counts) or (counts[-1] == counts[0]) != bool(hidden or rest):
                entry.update(status='failed', reason='unexpected ' + key + ' progression')
                return
        if (len({r['pixels'] for r in samples}) == 1) != bool(hidden or rest):
            entry.update(status='failed', reason='unexpected character canvas pixel progression')
            return
        entry['status'] = 'passed'

    phase('visible_idle')
    ui = session.display.touch_ui
    if ui.active:
        for sheet in ('settings', 'characters', 'reactions'):
            phase(f'{sheet}_panel_visible', sheet=sheet, action=ui.primary[sheet].invoke)
            ui.dismiss()
            session.pump(.2)
    else:
        session.result['phases'].append({'name': 'right_panels', 'status': 'unverified',
                                         'reason': 'window is too small for the native panels'})
    phase('side_chat_visible', chat=True, action=session.display.open_chat)
    dialog = session.display.chat_dialog
    if dialog is not None and not dialog.closed:
        phase('side_chat_folded', action=dialog.close)
    else:
        session.result['phases'].append({'name': 'side_chat_folded', 'status': 'unverified',
                                         'reason': 'no open chat dialog to close'})
    phase('ai_settings_modal_hidden', modal=True, action=session.display.open_ai_settings)
    settings = session.display.ai_settings_dialog
    if settings is not None and not settings.closed:
        phase('ai_settings_modal_resumed', action=settings.close)
    else:
        session.result['phases'].append({'name': 'ai_settings_modal_resumed', 'status': 'unverified',
                                         'reason': 'no open AI settings dialog to close'})
    phase('screen_clean_hidden', cleaning=True, action=lambda: session.display.dispatch_app_event('clean'))
    phase('screen_clean_resumed', action=lambda: session.display.dispatch_app_event('cancel'))
    if ui.active:
        ui.primary['settings'].invoke()
        if not session.pump(3, lambda: session.side_panel('settings') and 'animation' in ui.buttons):
            raise Mismatch('animation setting control unavailable in right panel')
        phase('animation_off_rest', sheet='settings', rest=True, action=ui.buttons['animation'].invoke)
    else:
        phase('animation_off_rest', rest=True, action=lambda: session.app.settings.update(animation=False))


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[2])
    for name in ('original-ascii-assets', 'assets', 'output'):
        cli.add_argument('--' + name, required=True, type=Path)
    cli.add_argument('--ascii-cache', type=Path)
    cli.add_argument('--character', choices=REFERENCES, default='chiikawa')
    cli.add_argument('--size', type=window_size, default=(1280, 800))
    args = cli.parse_args()
    args.characters = [args.character]
    args.local_config = args.three_d_assets = None
    args.no_capture = False  # Enables the harness-owned loopback CDP endpoint.
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    result = {'status': 'unverified', 'phase': 'setup', 'character': args.character,
              'protocol': 'right-panel-counter-v1', 'bridge_hidden_deadline_s': 1.2,
              'hidden_quiet_s': .25, 'measurement_s': 1.5,
              'harness_sha256': digest(Path(__file__).read_bytes()), 'phases': [], 'checks': [], 'frames': []}
    try:
        if sys.platform != 'linux' or not os.environ.get('DISPLAY'):
            raise EvidenceError('Linux X11/XWayland desktop required')
        root = args.source_root.resolve(strict=True)
        sys.path[:0] = [str(root/'software'), str(root/'software/scripts')]
        import capture_stage_session
        from pocket_pi.original_ascii import verify
        result.update(capture_stage_session.source_identity(root))
        member = args.character + '/index.html'
        expected = digest(verify(args.original_ascii_assets, character=args.character)[member])
        with tempfile.TemporaryDirectory(prefix='reference-counter-') as scratch:
            session = Acceptance(args, result, Path(scratch), capture_stage_session)
            try:
                with session.browser_inspection():
                    result['phase'] = 'product_startup'
                    session.create()
                    session.mode('ascii')
                    view = session.ready()
                    if not session.pump(5, lambda: bool((view.diagnostics or {}).get('visible'))):
                        raise EvidenceError('no initial visible browser draw report')
                    result['phase'] = 'verify_source'
                    address = session.owned_address(view)
                    resources = session.views[view]
                    result['session'] = {'pid': resources['process'].pid, 'chromium_xid': view._window,
                                         'canvas_xid': session.display.canvas.winfo_id()}
                    status, raw = session.read_reference_source(view, member)
                    if status != 200 or digest(raw) != expected:
                        raise Mismatch('served original source mismatch')
                    result['phase'] = 'attach_owned_tab'
                    with attach(resources['profile'], address.geturl()) as browser:
                        url = urljoin(address.geturl(), '../reference/' + member + '?export')
                        result['loaded_source'] = browser.loaded_scripts(url, original_script_hashes(raw))
                        result['original_html_sha256'] = expected
                        result['phase'] = 'live_counter'
                        measure(session, view, DocumentCounter(browser))
                        result['phase'] = 'cleanup'
            finally:
                try:
                    session.cleanup()
                except Exception as exc:
                    result['cleanup_error'] = type(exc).__name__
                cleanup = [c for c in result['checks'] if c['name'] == 'owned Chromium, server and profile cleaned']
                result['cleanup_verified'] = bool(result.get('session') and session.display.closed
                                                  and len(cleanup) == 1 and cleanup[0]['status'] == 'passed'
                                                  and 'cleanup_error' not in result)
        if not result['cleanup_verified'] or any(c['status'] == 'failed' for c in result['checks']):
            raise Mismatch('product check or resource cleanup failed')
        result.update(status='passed', phase='complete')
    except (Mismatch, AssertionError) as exc:
        result.update(status='failed', reason=str(exc) if isinstance(exc, Mismatch) else 'product assertion failed')
    except Exception as exc:
        result['reason'] = str(exc) if isinstance(exc, EvidenceError) else type(exc).__name__
    if result['phases'] and result['phases'][-1]['status'] == 'pending':
        result['phases'][-1]['status'] = result['status']
    failed = [p['name'] for p in result['phases'] if p['status'] == 'failed']
    if failed:
        result['failed_phases'] = failed
        result['status'] = 'failed'
        result.setdefault('reason', 'failed phase: ' + ', '.join(failed))
    elif result['status'] == 'passed' and any(p['status'] != 'passed' for p in result['phases']):
        result.update(status='unverified', reason='incomplete phase evidence')
    (args.output/'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(result['status'], result.get('reason', ''))
    return int(result['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
