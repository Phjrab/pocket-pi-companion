from pathlib import Path
import re
C=Path(__file__).resolve().parents[1];p=C/'pi_companion_hat.kicad_pcb';s=p.read_text();changed=[]
def repl(m):
 stem=Path(m.group(1)).name
 if (C/'models3d/kicad_generic'/stem).exists():
  changed.append(stem);return '(model "${KIPRJMOD}/models3d/kicad_generic/'+stem+'"'
 return m.group(0)
s=re.sub(r'\(model "([^"\n]+)"',repl,s);p.write_text(s)
print('Linked',len(changed),'nominal models')
