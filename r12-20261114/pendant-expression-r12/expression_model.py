"""Pure fictional expression fixtures/renderer. No network, SQL or media devices.

All limits and fields are internal experiment data, not a production protocol.
"""
import copy,hashlib,json,math
from pathlib import Path
SCHEMA='FIC-EXPRESSION-EXPERIMENT/1'

class ExpressionError(ValueError):
    def __init__(self,code):self.code=code;super().__init__(code)

def canonical(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def digest(value):return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()
def seal(resource_id,kind,data,duration=960,version=1):
    chunks=[dict(index=i,data=copy.deepcopy(part),sha256=digest(part)) for i,part in enumerate(data)]
    payload=dict(scope='SYNTHETIC_ONLY',schema=SCHEMA,resource_id=resource_id,resource_version=version,kind=kind,canvas=[128,128],duration_ms=duration,chunk_count=len(chunks),chunks=chunks)
    payload['content_sha256']=digest(payload);return payload
def validate(payload):
    if not isinstance(payload,dict) or payload.get('scope')!='SYNTHETIC_ONLY' or payload.get('schema')!=SCHEMA:raise ExpressionError('INVALID_EXPRESSION_SCHEMA')
    if payload.get('resource_version')!=1 or type(payload.get('resource_version')) is not int:raise ExpressionError('UNSUPPORTED_RESOURCE_VERSION')
    if payload.get('kind') not in ('animation','handwriting') or payload.get('canvas')!=[128,128]:raise ExpressionError('UNSUPPORTED_EXPRESSION_RESOURCE')
    if not isinstance(payload.get('resource_id'),str) or not payload['resource_id'].startswith('FIC-EXPR-'):raise ExpressionError('INVALID_RESOURCE_ID')
    duration=payload.get('duration_ms');chunks=payload.get('chunks')
    if type(duration) is not int or not 1<=duration<=3000 or not isinstance(chunks,list) or not 1<=len(chunks)<=64 or type(payload.get('chunk_count')) is not int or payload.get('chunk_count')!=len(chunks):raise ExpressionError('MISSING_OR_INVALID_CHUNKS')
    body={k:v for k,v in payload.items() if k!='content_sha256'}
    if digest(body)!=payload.get('content_sha256'):raise ExpressionError('EXPRESSION_CHECKSUM_MISMATCH')
    items=[]
    for i,chunk in enumerate(chunks):
        if not isinstance(chunk,dict) or chunk.get('index')!=i or type(chunk.get('index')) is not int:raise ExpressionError('CHUNK_ORDER_INVALID')
        if digest(chunk.get('data'))!=chunk.get('sha256'):raise ExpressionError('CHUNK_CHECKSUM_MISMATCH')
        items.append(chunk['data'])
    def point(p):
        if not isinstance(p,list) or len(p)!=2 or any(type(v) is not int or not 0<=v<128 for v in p):raise ExpressionError('COORDINATE_OUT_OF_RANGE')
    last=-1;down=False
    for item in items:
        if not isinstance(item,dict) or type(item.get('at_ms')) is not int or not 0<=item['at_ms']<=duration or item['at_ms']<last:raise ExpressionError('TIMELINE_INVALID')
        last=item['at_ms']
        if payload['kind']=='animation':
            if set(item)!={'at_ms','points','eyes','wave'} or not isinstance(item['points'],list) or not isinstance(item['eyes'],list) or not 3<=len(item['points'])<=16:raise ExpressionError('FRAME_INVALID')
            for p in item['points']+item['eyes']:point(p)
            if len(item['eyes'])!=2 or type(item['wave']) is not int or not 0<=item['wave']<=8:raise ExpressionError('FRAME_INVALID')
        else:
            if item.get('op') not in ('pen_down','move','pen_up'):raise ExpressionError('PEN_OPERATION_INVALID')
            if item['op']=='pen_up':
                if set(item)!={'at_ms','op'} or not down:raise ExpressionError('PEN_ORDER_INVALID')
                down=False
            else:
                if set(item)!={'at_ms','op','point'}:raise ExpressionError('PEN_OPERATION_INVALID')
                point(item['point'])
                if (item['op']=='pen_down' and down) or (item['op']=='move' and not down):raise ExpressionError('PEN_ORDER_INVALID')
                down=True
    if payload['kind']=='handwriting' and down:raise ExpressionError('PEN_LEFT_DOWN')
    return copy.deepcopy(items)
def start(payload,run_id,message_id):
    validate(payload)
    return dict(run_id=run_id,message_id=message_id,content_sha256=payload['content_sha256'],resource_version=payload['resource_version'],elapsed_ms=0,cursor=0,state='PLAYING',paths=[],current_path=None,frame=None,operations=[])
def advance(payload,session,run_id,delta_ms):
    if run_id!=session['run_id']:return copy.deepcopy(session),'STALE_RENDER_CALLBACK'
    if type(delta_ms) is not int or not 1<=delta_ms<=500:raise ExpressionError('INVALID_RENDER_STEP')
    items=validate(payload);s=copy.deepcopy(session)
    if s['content_sha256']!=payload['content_sha256'] or s['resource_version']!=payload['resource_version']:raise ExpressionError('RENDER_RESOURCE_CHANGED')
    if type(s.get('elapsed_ms')) is not int or not 0<=s['elapsed_ms']<=payload['duration_ms']:raise ExpressionError('RENDER_SESSION_INTEGRITY_FAILED')
    expected=start(payload,s['run_id'],s['message_id'])
    if s['elapsed_ms']>0:expected=_consume(payload,items,expected,s['elapsed_ms'])
    if s!=expected:raise ExpressionError('RENDER_SESSION_INTEGRITY_FAILED')
    if s['state']!='PLAYING':return s,'RENDER_ALREADY_COMPLETE'
    s=_consume(payload,items,start(payload,s['run_id'],s['message_id']),min(payload['duration_ms'],s['elapsed_ms']+delta_ms))
    return s,'RENDER_COMPLETE_SIMULATED' if s['state']=='COMPLETE' else 'RENDER_PROGRESS_SIMULATED'
def _consume(payload,items,s,elapsed):
    s['elapsed_ms']=elapsed
    while s['cursor']<len(items) and items[s['cursor']]['at_ms']<=s['elapsed_ms']:
        item=items[s['cursor']];s['cursor']+=1;s['operations'].append(copy.deepcopy(item))
        if payload['kind']=='animation':s['frame']=copy.deepcopy(item)
        elif item['op']=='pen_down':s['paths'].append([item['point']]);s['current_path']=len(s['paths'])-1
        elif item['op']=='move':s['paths'][s['current_path']].append(item['point'])
        else:s['current_path']=None
    if s['elapsed_ms']>=payload['duration_ms'] and s['cursor']==len(items):s['state']='COMPLETE'
    return s
def svg(session):
    shapes=[]
    def point(p):
        if not isinstance(p,list) or len(p)!=2 or any(type(v) is not int or not 0<=v<128 for v in p):raise ExpressionError('RENDER_COORDINATE_INVALID')
    if session.get('frame'):
        f=session['frame']
        if not isinstance(f.get('points'),list) or not isinstance(f.get('eyes'),list) or len(f['points'])>16 or type(f.get('wave')) is not int or not 0<=f['wave']<=8:raise ExpressionError('RENDER_FRAME_INVALID')
        for p in f['points']+f['eyes']:point(p)
        points=' '.join(str(x)+','+str(y) for x,y in f['points'])
        shapes.append(f'<polygon points="{points}" fill="#f2c760" stroke="#70566f" stroke-width="3"/>')
        for x,y in f['eyes']:shapes.append(f'<circle cx="{x}" cy="{y}" r="2" fill="#493c4d"/>')
        shapes.append(f'<path d="M 98 50 l {f["wave"]} -8" fill="none" stroke="#b66978" stroke-width="4"/>')
    for path in session.get('paths',[]):
        if not isinstance(path,list) or len(path)>256:raise ExpressionError('RENDER_PATH_INVALID')
        for p in path:point(p)
        if len(path)>1:shapes.append('<polyline points="'+' '.join(str(x)+','+str(y) for x,y in path)+'" fill="none" stroke="#725b86" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" rx="16" fill="#fcf5e7"/>'+''.join(shapes)+'</svg>').encode()
def replay(payload):
    s=start(payload,'FIC-REPLAY-READ-ONLY','FIC-REPLAY-READ-ONLY');frames=[]
    while s['state']=='PLAYING':s,_=advance(payload,s,s['run_id'],120);frames.append(dict(at_ms=s['elapsed_ms'],svg=svg(s).decode()))
    return frames
def fixtures():
    frames=[]
    for i,radius in enumerate((26,30,34,30,26)):
        points=[]
        for n in range(10):
            angle=-math.pi/2+n*math.pi/5;r=radius if n%2==0 else radius//2
            points.append([round(58+r*math.cos(angle)),round(64+r*math.sin(angle))])
        frames.append(dict(at_ms=i*180,points=points,eyes=[[50,61],[66,61]],wave=i*2))
    ink=[dict(at_ms=0,op='pen_down',point=[22,62]),dict(at_ms=120,op='move',point=[34,45]),dict(at_ms=240,op='move',point=[48,62]),dict(at_ms=300,op='pen_up'),dict(at_ms=420,op='pen_down',point=[75,45]),dict(at_ms=540,op='move',point=[92,54]),dict(at_ms=660,op='move',point=[83,73]),dict(at_ms=780,op='move',point=[68,62]),dict(at_ms=840,op='pen_up')]
    return {'FIC-EXPR-PAPER-STAR':dict(title='纸星向你挥手',payload=seal('FIC-EXPR-PAPER-STAR','animation',frames)), 'FIC-EXPR-TWO-STROKES':dict(title='两笔小心意',payload=seal('FIC-EXPR-TWO-STROKES','handwriting',ink))}
def load_catalog():
    catalog=json.loads((Path(__file__).parent/'expression-fixtures/samples.json').read_text(encoding='utf-8'))
    for item in catalog.values():validate(item['payload'])
    return catalog
