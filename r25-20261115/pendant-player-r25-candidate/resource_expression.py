"""Strict non-executable handwriting import subset; pure, bounded and fictional.
This narrows the unchanged r8 validator. No URLs, text, scripts, media or I/O.
"""
import copy,re
from expression_model import canonical,validate,ExpressionError
RESOURCE_ID='FIC-EXPR-EDITOR';SAMPLE_ID='FIC-EXPR-EDITOR-CANDIDATE';MAX_BYTES=16384;MAX_CHUNKS=64
HEADER={'scope','schema','resource_id','resource_version','kind','canvas','duration_ms','chunk_count','chunks','content_sha256'}
HASH=re.compile(r'[0-9a-f]{64}')

def reject(code):raise ExpressionError(code)
def checked_import(value):
    if not isinstance(value,dict) or set(value)!=HEADER:reject('IMPORT_EXACT_SCHEMA_REQUIRED')
    if value['scope']!='SYNTHETIC_ONLY' or value['schema']!='FIC-EXPRESSION-EXPERIMENT/1' or value['resource_id']!=RESOURCE_ID or value['kind']!='handwriting':reject('IMPORT_HANDWRITING_ONLY')
    if type(value['resource_version']) is not int or value['resource_version']!=1:reject('IMPORT_RESOURCE_VERSION_UNSUPPORTED')
    if value['canvas']!=[128,128] or not isinstance(value['canvas'],list) or any(type(n) is not int for n in value['canvas']):reject('IMPORT_FIXED_CANVAS_REQUIRED')
    if type(value['duration_ms']) is not int or value['duration_ms']!=3000:reject('IMPORT_FIXED_DURATION_REQUIRED')
    chunks=value['chunks']
    if not isinstance(chunks,list) or not 1<=len(chunks)<=MAX_CHUNKS or type(value['chunk_count']) is not int or value['chunk_count']!=len(chunks):reject('IMPORT_CHUNK_LIMIT')
    if not isinstance(value['content_sha256'],str) or not HASH.fullmatch(value['content_sha256']):reject('IMPORT_HASH_FORMAT')
    stroke_points=0
    for i,c in enumerate(chunks):
        if not isinstance(c,dict) or set(c)!={'index','data','sha256'} or type(c['index']) is not int or c['index']!=i:reject('IMPORT_EXACT_CHUNK_REQUIRED')
        if not isinstance(c['sha256'],str) or not HASH.fullmatch(c['sha256']):reject('IMPORT_HASH_FORMAT')
        item=c['data']
        if not isinstance(item,dict) or item.get('op') not in ('pen_down','move','pen_up'):reject('IMPORT_PEN_OPERATION_ONLY')
        if set(item)!=({'op','at_ms'} if item['op']=='pen_up' else {'op','at_ms','point'}):reject('IMPORT_EXACT_PEN_FIELDS_REQUIRED')
        if type(item['at_ms']) is not int or not 0<=item['at_ms']<=3000:reject('IMPORT_TIME_OUT_OF_RANGE')
        if item['op']!='pen_up':
            p=item['point']
            if not isinstance(p,list) or len(p)!=2 or any(type(n) is not int or not 0<=n<128 for n in p):reject('IMPORT_COORDINATE_OUT_OF_RANGE')
            stroke_points=1 if item['op']=='pen_down' else stroke_points+1
        elif stroke_points<2:reject('IMPORT_VISIBLE_STROKE_REQUIRED')
    if len(canonical(value).encode('utf-8'))>MAX_BYTES:reject('IMPORT_RESOURCE_TOO_LARGE')
    validate(value)  # Original r8 chunk/full hashes, timeline and pen ordering.
    return copy.deepcopy(value)

LIMITS=dict(scope='SYNTHETIC_ONLY',schema='FIC-EXPRESSION-EXPERIMENT/1',resource_id=RESOURCE_ID,resource_version=1,kind='handwriting',canvas=[128,128],duration_ms=3000,max_chunks=MAX_CHUNKS,max_canonical_utf8_bytes=MAX_BYTES,allowed_operations=['pen_down','move','pen_up'],content='INTEGER_DRAWING_OPERATIONS_ONLY_NO_TEXT_URL_SCRIPT_OR_MEDIA',confirmation='SEPARATE_FICTIONAL_DEVICE_PREVIEW_AND_PHYSICAL_BUTTON_FIXTURE_REQUIRED')
