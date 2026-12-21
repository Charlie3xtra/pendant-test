import copy,unittest
from core import A,B
from expression_model import fixtures,digest
from nearby_expression import NearbyExpression,NEAR

class NearbyModelTests(unittest.TestCase):
    def setUp(self):
        self.catalog=fixtures();self.n=NearbyExpression(self.catalog);self.permission={A:1,B:1};self.d=self.select();self.p=self.preview()['payload']
    def select(self,sample='FIC-EXPR-PAPER-STAR'):
        item=self.catalog[sample];p=item['payload'];b=dict(actor=A,sample_id=sample,resource_id=p['resource_id'],resource_version=1,content_sha256=p['content_sha256'],recipient=B,route=NEAR)
        return self.n.select(b,p,item['title'])
    def preview(self,key='FIC-K'):
        code,payload=self.n.preview(A,self.d['draft_id'],key,self.permission,0);return dict(code=code,payload=payload)
    def confirm(self,p=None):
        p=p or self.p;e={k:p[k] for k in ('proposal_id','revision','digest','challenge','draft_id','binding_hash','expression_binding')};e.update(actor=A,input='physical_button');return self.n.confirm(e,self.permission,0)
    def test_r9_link_accept_is_not_receive_or_cloud_save(self):
        code,p=self.confirm();self.assertEqual(code,'TRANSPORT_ACCEPTED_SIMULATED');m=self.n.messages[p['message_id']]
        self.assertFalse(m['server_saved']);self.assertFalse(m['recipient_saved']);self.assertFalse(m['presented'])
    def test_r9_dedup_and_cancel(self):
        self.n.cancel(A,self.p['proposal_id']);self.assertEqual(self.confirm()[0],'NEW_PREVIEW_REQUIRED');self.assertFalse(self.n.messages)
    def test_r9_duplicate_confirmation_original_only(self):
        _,first=self.confirm();code,again=self.confirm();self.assertEqual(code,'QUERY_ORIGINAL_ONLY');self.assertEqual(first['message_id'],again['message_id']);self.assertEqual(len(self.n.messages),1)
    def test_r9_body_and_resource_binding_integrity(self):
        self.n.drafts[A]['payload']['chunks'][0]['data']['wave']=7
        from expression_model import ExpressionError
        with self.assertRaises(ExpressionError):self.confirm()
        self.assertFalse(self.n.messages)
    def test_r9_permission_revision_change_requires_new_preview(self):
        self.permission[B]=2;self.assertEqual(self.confirm()[0],'POLICY_CHANGED_NEW_PREVIEW_REQUIRED');self.assertFalse(self.n.messages)
    def test_r9_withdrawal_barrier_cannot_revive_preview(self):
        self.n.invalidate('KNOWN_PERMISSION_WITHDRAWAL');self.assertEqual(self.confirm()[0],'NEW_PREVIEW_REQUIRED')
    def test_r9_unknown_link_query_is_read_only(self):
        self.confirm();before=self.n.snapshot();code,result=self.n.query(A,self.p['proposal_id'],False)
        self.assertIn('UNKNOWN',code);self.assertIsNone(result['recipient_saved']);self.assertFalse(result['resend']);self.assertEqual(self.n.snapshot(),before)
    def test_r9_restart_clears_proof_and_query_never_says_unsent(self):
        self.confirm();old=self.p['proposal_id'];self.n.reset();code,result=self.n.query(A,old,True)
        self.assertIn('UNKNOWN',code);self.assertFalse(result['resend']);self.assertFalse(self.n.messages);self.assertFalse(self.n.receipts)
    def test_r9_receive_render_complete_replay_stay_ram_and_separate(self):
        _,p=self.confirm();mid=p['message_id'];self.assertEqual(self.n.begin(B,mid)[0],'NOT_RECEIVED');self.n.deliver(B,mid)
        _,r=self.n.begin(B,mid)
        for _ in range(7):self.n.tick(B,r['run_id'],mid,120);self.assertEqual(len(self.n.receipts),1)
        self.n.tick(B,r['run_id'],mid,120);self.assertEqual(len(self.n.receipts),2)
        before=self.n.snapshot();self.assertEqual(self.n.replay(B,mid)['code'],'LOCAL_REPLAY_READ_ONLY');self.assertEqual(self.n.snapshot(),before)
    def test_r9_superseded_callback_cannot_mutate_new_message(self):
        _,p=self.confirm();m1=p['message_id'];self.n.deliver(B,m1);_,r1=self.n.begin(B,m1)
        self.d=self.select('FIC-EXPR-TWO-STROKES');p2=self.preview('FIC-K2')['payload'];_,m2=self.confirm(p2);self.n.deliver(B,m2['message_id']);self.n.begin(B,m2['message_id'])
        self.assertEqual(self.n.tick(B,r1['run_id'],m1,120)[0],'RENDER_NOT_ACTIVE');self.assertFalse(self.n.messages[m1]['presented'])
