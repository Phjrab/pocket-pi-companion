import json,zipfile,hashlib
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
native_hash=sha(B/'Companion_REV_E_CaseFree_DRAFT.FCStd')
validation=json.loads((B/'reports/validation.json').read_text())
assert not validation['unexpected_collisions'] and validation['status']=='NOMINAL_GEOMETRY_PASS_WITH_EXPLICIT_FIT_GATES'
assert validation['native_fcstd_sha256']==native_hash
for name in ['step_roundtrip','local_amplifier_roundtrip']:
 report=json.loads((B/'reports'/f'{name}.json').read_text());assert report['pass'] and report['native_fcstd_sha256']==native_hash
binding=json.loads((B/'reports/final_source_binding.json').read_text())
assert binding['all_footprint_positions_rotations_pad_sizes_and_drills_match']
assert binding['final_native_pcb_sha256']==sha(B.parent/'pi_companion_hat.kicad_pcb')
assert binding['manifest_sha256']==sha(B.parent/'mechanical_manifest.json')
render=json.loads((B/'reports/render_validation.json').read_text())
assert render['source_fcstd_sha256']==native_hash and all(render['source_files_unchanged_during_render'].values())
assert render['source_manifest_sha256']==sha(B/'reports/build_manifest.json')
assert len(render['rendered_png_sha256'])==5
for rel,digest in render['rendered_png_sha256'].items():assert sha(B/'renders'/rel)==digest
paths=[B/'README.md',B/'Companion_REV_E_CaseFree_DRAFT.FCStd',B/'exports/Companion_REV_E_CaseFree_DRAFT.step']
paths+=[p for p in (B/'exports/derived_kicad').glob('*') if not p.name.startswith('REV_D_')]+list((B/'renders').glob('*.png'))+[p for p in (B/'scripts').glob('*.py') if p.name!='preflight_amplifier.py']
paths+=[p for p in (B/'reference').rglob('*') if p.is_file() and 'pre_refresh' not in p.name and 'latest' not in p.name and 'initial' not in p.name]
paths+=[B/'reports'/n for n in ['build_manifest.json','validation.json','step_roundtrip.json','render_validation.json','lcd_support_ports.json','final_source_binding.json','local_amplifier_roundtrip.json'] if (B/'reports'/n).exists()]
checks={str(p.relative_to(B)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths};(B/'FILE_CHECKSUMS.json').write_text(json.dumps(checks,indent=2));paths.append(B/'FILE_CHECKSUMS.json')
out=B/'Companion_REV_E_CaseFree_CAD_DRAFT.zip'
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for p in paths:z.write(p,'Companion_REV_E_CaseFree_CAD_DRAFT/'+str(p.relative_to(B)))
with zipfile.ZipFile(out) as z:assert z.testzip() is None
print(json.dumps({'archive':str(out),'bytes':out.stat().st_size,'files':len(paths),'sha256':hashlib.sha256(out.read_bytes()).hexdigest()},indent=2))
