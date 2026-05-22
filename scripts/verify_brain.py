import hmac,hashlib,os
from pathlib import Path
p=Path('wednesday_brain.py')
text=p.read_text(encoding='utf-8')
lines=text.splitlines()
if len(lines)<1:
    print('empty')
    raise SystemExit(2)
if not lines[-1].startswith('# wednesday-signature:'):
    print('no-signature')
    raise SystemExit(3)
body='\n'.join(lines[:-1]).rstrip('\n')+'\n'
key=os.getenv('WEDNESDAY_SIGNATURE_KEY','wednesday-local-signature-key-v1').encode('utf-8')
digest=hmac.new(key,body.encode('utf-8'),hashlib.sha256).hexdigest()
provided=lines[-1][len('# wednesday-signature: '):].strip()
print('computed=',digest)
print('provided=',provided)
print('match=',hmac.compare_digest(digest,provided))
