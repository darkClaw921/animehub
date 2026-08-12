import sys, re
from html.parser import HTMLParser

class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth=0
        self.stack=[]
        self.out=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        name=a.get('data-layer-name') or a.get('data-pencil-name')
        if tag in ('br','img','input','hr','meta','link'): 
            return
        self.stack.append(name)
        if name:
            self.out.append(('N', self.depth, name))
            self.depth+=1
    def handle_endtag(self, tag):
        if tag in ('br','img','input','hr','meta','link'): return
        if self.stack:
            n=self.stack.pop()
            if n: self.depth-=1
    def handle_data(self, data):
        t=data.strip()
        if t and not t.startswith('/*') and 'tailwind' not in t.lower()[:40]:
            self.out.append(('T', self.depth, t))

src=open(sys.argv[1]).read()
src=re.sub(r'<style.*?</style>','',src,flags=re.S)
src=re.sub(r'<script.*?</script>','',src,flags=re.S)
src=re.sub(r'<svg.*?</svg>','',src,flags=re.S)
p=P(); p.feed(src)
for kind,d,v in p.out:
    if kind=='N': print('  '*d + '· ' + v)
    else: print('  '*d + '  "' + v.replace('\n',' ') + '"')
