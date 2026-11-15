"""Check the actual Chromium layout without loading assets or measuring FPS.

Usage: python3 software/scripts/three_d/test_benchmark_layout.py /path/to/chromium
"""
import html
import json
from pathlib import Path
import subprocess
import sys
import tempfile

source = Path(__file__).with_name('benchmark.html').read_text()
source = source.replace('<script type="module" src="/benchmark.js"></script>', '')
probe = '''<script>
requestAnimationFrame(() => {
  const view = document.getElementById('view'), results = document.getElementById('results');
  const size = () => [view.clientWidth, view.clientHeight];
  const before = size();
  results.textContent = JSON.stringify({manifest: 'x'.repeat(50000), samples: Array(5).fill({data: 'y'.repeat(2000)})}, null, 2);
  document.getElementById('status').textContent = 'long status '.repeat(1000);
  document.querySelectorAll('button, select, input').forEach(x => x.disabled = true);
  requestAnimationFrame(() => {
    const after = size();
    const output = {before, after, viewport: [innerWidth, innerHeight],
      documentSize: [document.documentElement.scrollWidth, document.documentElement.scrollHeight],
      resultScrollable: results.scrollHeight > results.clientHeight};
    document.body.innerHTML = '<pre id="probe">' + JSON.stringify(output) + '</pre>';
  });
});
</script>'''
source = source.replace('</body>', probe + '</body>')
with tempfile.TemporaryDirectory(prefix='benchmark-layout-') as tmp:
    page = Path(tmp) / 'layout.html'
    page.write_text(source)
    args = [sys.argv[1], '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
            '--password-store=basic', '--user-data-dir=' + str(Path(tmp) / 'profile'),
            '--window-size=1280,887', '--force-device-scale-factor=1', '--virtual-time-budget=3000',
            '--dump-dom', page.as_uri()]
    run = subprocess.run(args, text=True, capture_output=True, timeout=30, check=True)
    import re
    match = re.search(r'<pre id="probe">(.*?)</pre>', run.stdout, re.S)
    if not match:
        raise RuntimeError('Chromium did not produce layout probe output: ' + run.stderr[-1000:])
    output = json.loads(html.unescape(match.group(1)))
    assert output['before'] == output['after'], output
    assert output['before'][0] > 0 and output['before'][1] > 0, output
    assert output['documentSize'] == output['viewport'], output
    assert output['resultScrollable'], output
    print('PASS Chromium layout stays fixed when results and status grow:', output)
