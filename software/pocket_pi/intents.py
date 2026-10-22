"""Small exact-match animation requests. Never executes commands or tool calls."""
import unicodedata
CLEANING_PHRASES=frozenset(('청소해','청소해줘','청소해 줘','닦아줘','닦아 줘','바닥 닦아줘','바닥 닦아 줘','바닥 청소해줘','바닥 청소해 줘'))
def animation_intent(text):
    if not isinstance(text,str) or len(text)>40:return None
    text=' '.join(unicodedata.normalize('NFKC',text).strip().split()).rstrip('.!~ ')
    for prefix in ('스핔이 ','스피키 '):
        if text.startswith(prefix):text=text[len(prefix):];break
    return 'cleaning' if text in CLEANING_PHRASES else None
