import copy,unittest
from expression_model import seal,digest,start,advance,svg,ExpressionError
from resource_expression import checked_import,MAX_BYTES

def resource(offset=0):
    return seal('FIC-EXPR-EDITOR','handwriting',[dict(at_ms=0,op='pen_down',point=[12+offset,20]),dict(at_ms=240,op='move',point=[36+offset,48]),dict(at_ms=480,op='pen_up'),dict(at_ms=900,op='pen_down',point=[72,52]),dict(at_ms=1260,op='move',point=[88,76]),dict(at_ms=1500,op='pen_up')],duration=3000)
def resign(p):
    for c in p['chunks']:c['sha256']=digest(c['data'])
    p['content_sha256']=digest({k:v for k,v in p.items() if k!='content_sha256'});return p

class ResourceImportTests(unittest.TestCase):
    def reject(self,p):
        with self.assertRaises(ExpressionError):checked_import(p)
    def test_r10_strict_subset_renders_original_timeline_two_separate_paths(self):
        p=checked_import(resource());s=start(p,'FIC-IMPORT-RUN','FIC-IMPORT-MESSAGE')
        for _ in range(25):s,_=advance(p,s,s['run_id'],120)
        self.assertEqual(s['state'],'COMPLETE');self.assertEqual(len(s['paths']),2);self.assertEqual(svg(s).count(b'<polyline'),2)
    def test_r10_import_is_detached_from_mutable_input(self):
        p=resource();accepted=checked_import(p);p['chunks'][0]['data']['point'][0]=0;self.assertEqual(accepted,resource())
    def test_r10_header_rejects_executable_or_external_content_even_with_recomputed_hash(self):
        for field in ('url','script','svg','html','media','confirmation','title'):
            with self.subTest(field=field):p=resource();p[field]='https://FIC.invalid/<script>';self.reject(resign(p))
    def test_r10_chunk_and_pen_fields_are_exact_not_extensible(self):
        for target in ('chunk','pen'):
            p=resource();(p['chunks'][0] if target=='chunk' else p['chunks'][0]['data'])['onload']='FIC-NONEXECUTABLE-REJECT';self.reject(resign(p))
    def test_r10_non_integer_bool_and_float_values_rejected(self):
        for target,value in [('at_ms',True),('at_ms',0.0),('point',True),('point',12.0),('index',False),('chunk_count',6.0),('resource_version',True)]:
            p=resource()
            if target=='at_ms':p['chunks'][0]['data'][target]=value
            elif target=='point':p['chunks'][0]['data']['point'][0]=value
            elif target=='index':p['chunks'][0][target]=value
            else:p[target]=value
            with self.subTest(target=target,value=value):self.reject(resign(p))
    def test_r10_coordinate_and_time_bounds_rejected(self):
        for key,value in [('point',-1),('point',128),('at_ms',-1),('at_ms',3001)]:
            p=resource()
            if key=='point':p['chunks'][0]['data']['point'][0]=value
            else:p['chunks'][0]['data'][key]=value
            self.reject(resign(p))
    def test_r10_exact_64_chunk_limit_accepts_closed_stroke_and_rejects_65(self):
        ops=[dict(at_ms=0,op='pen_down',point=[0,0])]+[dict(at_ms=i*40,op='move',point=[i,i]) for i in range(1,63)]+[dict(at_ms=2600,op='pen_up')]
        p=seal('FIC-EXPR-EDITOR','handwriting',ops,duration=3000);self.assertEqual(len(checked_import(p)['chunks']),64)
        self.assertLess(len(__import__('expression_model').canonical(p).encode()),MAX_BYTES)
        ops.insert(-1,dict(at_ms=2540,op='move',point=[63,63]));self.reject(seal('FIC-EXPR-EDITOR','handwriting',ops,duration=3000))
    def test_r10_full_hash_and_chunk_hash_checked_independently(self):
        p=resource();p['content_sha256']='0'*64;self.reject(p)
        p=resource();p['chunks'][0]['sha256']='0'*64;p['content_sha256']=digest({k:v for k,v in p.items() if k!='content_sha256'});self.reject(p)
    def test_r10_hash_shape_version_kind_canvas_duration_restricted(self):
        for key,value in [('content_sha256','A'*64),('resource_version',2),('kind','animation'),('canvas',[512,512]),('duration_ms',960),('resource_id','FIC-EXPR-OTHER')]:
            p=resource();p[key]=value
            if key!='content_sha256':resign(p)
            self.reject(p)
    def test_r10_pen_order_timeline_and_unclosed_stroke_rejected(self):
        for mutation in ('move_first','descending','no_up','missing_chunk'):
            p=resource()
            if mutation=='move_first':p['chunks'][0]['data']['op']='move'
            elif mutation=='descending':p['chunks'][1]['data']['at_ms']=1000
            else:
                p['chunks'].pop()
                if mutation!='missing_chunk':p['chunk_count']=len(p['chunks'])
            self.reject(resign(p))
    def test_r10_closed_stroke_requires_visible_segment_and_supports_editor_tap(self):
        ops=[dict(at_ms=0,op='pen_down',point=[24,24]),dict(at_ms=0,op='pen_up')]
        self.reject(seal('FIC-EXPR-EDITOR','handwriting',ops,duration=3000))
        ops.insert(1,dict(at_ms=0,op='move',point=[24,24]));self.assertEqual(checked_import(seal('FIC-EXPR-EDITOR','handwriting',ops,duration=3000))['chunk_count'],3)
