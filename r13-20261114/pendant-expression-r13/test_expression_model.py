import copy,unittest
from expression_model import fixtures,validate,seal,start,advance,replay,digest,ExpressionError,svg

class ExpressionModelTests(unittest.TestCase):
    def setUp(self):self.catalog=fixtures();self.ink=self.catalog['FIC-EXPR-TWO-STROKES']['payload'];self.star=self.catalog['FIC-EXPR-PAPER-STAR']['payload']
    def reject(self,p,code):
        with self.assertRaises(ExpressionError) as caught:validate(p)
        self.assertEqual(caught.exception.code,code)
    def test_r8_both_original_fixtures_are_complete_and_deterministic(self):
        self.assertEqual(fixtures(),self.catalog)
        for item in self.catalog.values():self.assertEqual(len(replay(item['payload'])),8)
    def test_r8_missing_chunk_is_not_presentable(self):
        p=copy.deepcopy(self.ink);p['chunks'].pop();self.reject(p,'MISSING_OR_INVALID_CHUNKS')
    def test_r8_changed_bytes_fail_overall_checksum(self):
        p=copy.deepcopy(self.ink);p['chunks'][0]['data']['point'][0]+=1;self.reject(p,'EXPRESSION_CHECKSUM_MISMATCH')
    def test_r8_chunk_checksum_checked_even_if_outer_hash_recomputed(self):
        p=copy.deepcopy(self.ink);p['chunks'][0]['data']['point'][0]+=1;p['content_sha256']=digest({k:v for k,v in p.items() if k!='content_sha256'});self.reject(p,'CHUNK_CHECKSUM_MISMATCH')
    def test_r8_reordered_indices_rejected(self):
        p=copy.deepcopy(self.ink);p['chunks'][0],p['chunks'][1]=p['chunks'][1],p['chunks'][0];p['content_sha256']=digest({k:v for k,v in p.items() if k!='content_sha256'});self.reject(p,'CHUNK_ORDER_INVALID')
    def test_r8_unsupported_resource_version_rejected(self):
        p=seal('FIC-EXPR-TWO-STROKES','handwriting',[c['data'] for c in self.ink['chunks']],version=2);self.reject(p,'UNSUPPORTED_RESOURCE_VERSION')
    def test_r8_out_of_bounds_and_boolean_coordinates_rejected(self):
        for value in (-1,128,True):
            data=[copy.deepcopy(c['data']) for c in self.ink['chunks']];data[0]['point'][0]=value;self.reject(seal('FIC-EXPR-TWO-STROKES','handwriting',data),'COORDINATE_OUT_OF_RANGE')
    def test_r8_pen_up_keeps_two_paths_without_bridge(self):
        s=start(self.ink,'FIC-R','FIC-M')
        for _ in range(8):s,_=advance(self.ink,s,'FIC-R',120)
        self.assertEqual(s['state'],'COMPLETE');self.assertEqual(len(s['paths']),2)
        self.assertEqual(s['paths'][0],[[22,62],[34,45],[48,62]])
        self.assertEqual(s['paths'][1][0],[75,45]);self.assertEqual(s['operations'],[c['data'] for c in self.ink['chunks']])
    def test_r8_move_without_pen_down_rejected(self):
        data=[copy.deepcopy(c['data']) for c in self.ink['chunks']];data[0]['op']='move';self.reject(seal('FIC-EXPR-TWO-STROKES','handwriting',data),'PEN_ORDER_INVALID')
    def test_r8_negative_or_reversed_timeline_rejected(self):
        data=[copy.deepcopy(c['data']) for c in self.ink['chunks']];data[0]['at_ms']=-1;self.reject(seal('FIC-EXPR-TWO-STROKES','handwriting',data),'TIMELINE_INVALID')
    def test_r8_stale_callback_cannot_advance_new_run(self):
        s=start(self.star,'FIC-NEW','FIC-M-NEW');after,code=advance(self.star,s,'FIC-OLD',120)
        self.assertEqual(code,'STALE_RENDER_CALLBACK');self.assertEqual(after,s)
    def test_r8_resource_change_cannot_reuse_session(self):
        s=start(self.star,'FIC-R','FIC-M')
        with self.assertRaises(ExpressionError):advance(self.ink,s,'FIC-R',120)
    def test_r8_partial_render_not_complete_and_duplicate_complete_does_not_advance(self):
        s=start(self.star,'FIC-R','FIC-M');s,code=advance(self.star,s,'FIC-R',120);self.assertEqual(s['state'],'PLAYING')
        for _ in range(7):s,_=advance(self.star,s,'FIC-R',120)
        done=copy.deepcopy(s);s,code=advance(self.star,s,'FIC-R',120);self.assertEqual(code,'RENDER_ALREADY_COMPLETE');self.assertEqual(s,done)
    def test_r8_svg_is_code_native_and_has_no_active_or_external_elements(self):
        s=start(self.star,'FIC-R','FIC-M');s,_=advance(self.star,s,'FIC-R',120);data=svg(s)
        self.assertIn(b'<polygon',data);self.assertNotIn(b'<script',data);self.assertNotIn(b'href',data)
    def test_r8_corrupt_cursor_cannot_fake_render_completion(self):
        s=start(self.ink,'FIC-R','FIC-M');s['cursor']=len(self.ink['chunks'])
        with self.assertRaises(ExpressionError) as caught:advance(self.ink,s,'FIC-R',120)
        self.assertEqual(caught.exception.code,'RENDER_SESSION_INTEGRITY_FAILED')
