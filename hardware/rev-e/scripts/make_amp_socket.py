from helpers import *
from pathlib import Path
# Adafruit1542 /4UCON18166 cut7 reference. Numeric labels intentionally reverse
# the +localY physical order so J6 logical1VIN mates the official Adafruit3006 row.
name='Adafruit1542_Cut7_Reversed_3006'
s=['(footprint "'+name+'" (version 20241229) (generator "pcbnew") (layer "F.Cu") (descr "Adafruit1542 cut7;4UCON18166 nominal9.86mm mouth offset;1.25mm inferred axis. Hand-cut20.32mm envelope conditional. Pad1 VIN at far end; mating range unverified.") (attr through_hole)', '(property "Reference" "J6" (at 2 7.62 90) (layer "F.SilkS") (effects (font (size .8 .8))))', '(property "Value" "Adafruit1542 cut7 /3006" (at -5.6 7.62 90) (layer "F.Fab") (effects (font (size .8 .8))))']
for layer,x1,y1,x2,y2,width in [('F.Fab',-9.86,-2.54,-1.36,17.78,.1),('F.CrtYd',-10.36,-3.04,1.5,18.28,.05)]:
 for a,b,c,d in [(x1,y1,x2,y1),(x2,y1,x2,y2),(x2,y2,x1,y2),(x1,y2,x1,y1)]:s.append(f'(fp_line (start {a} {b}) (end {c} {d}) (stroke (width {width}) (type default)) (layer "{layer}"))')
for i in range(7):
 num=7-i;s.append(f'(pad "{num}" thru_hole {"rect" if num==1 else "oval"} (at 0 {i*2.54:.2f}) (size 1.7 1.7) (drill 1.02) (layers "*.Cu" "*.Mask"))')
s+=[')'];Path(BASE+'/Companion.pretty/'+name+'.kicad_mod').write_text('\n'.join(s)+'\n')
print(name)
