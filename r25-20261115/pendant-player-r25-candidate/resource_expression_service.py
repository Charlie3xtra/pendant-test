"""R10 bounded friend-Web handwriting candidate import over owned loopback HTTP."""
import copy,json,secrets,sqlite3,threading
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit
from core import A,B
from expression_model import canonical,digest,load_catalog,ExpressionError,start,advance,svg
from expression_service import DOMAIN,ROOT
from nearby_expression import NearbyExpression,NEAR
from nearby_expression_service import RouteGateway,RouteStore,RouteJournal,RouteHandler,NEAR_DOMAIN,CLOUD
from provision_bridge import load_provision
from resource_expression import checked_import,SAMPLE_ID,LIMITS
RESOURCE_DOMAIN='expression_resource_experiment'

class ResourceJournal(RouteJournal):
    INTENT_KINDS=RouteJournal.INTENT_KINDS+('expression_edit_fence',)

class ResourceStore(RouteStore):
    def _safety_apply(self,db,intent):
        if intent['kind']=='expression_edit_fence':
            self.tables(db);self.route_tables(db)
            db.execute("UPDATE proposals SET state='NEEDS_NEW_PREVIEW' WHERE actor=? AND state='PREVIEW' AND id IN (SELECT proposal_id FROM expression_proposals)",(intent['actor'],));return
        return super()._safety_apply(db,intent)
    def _apply(self,db,e,device):
        if e['kind'] in ('expression_preview','expression_confirm'):
            self.tables(db)
            if e['kind']=='expression_preview':row=db.execute('SELECT draft_json FROM expression_drafts WHERE actor=?',(e['actor'],)).fetchone();body=json.loads(row[0]) if row else None
            else:
                row=db.execute('SELECT body FROM proposals WHERE id=? AND actor=?',(e.get('proposal_id'),e['actor'])).fetchone();body=json.loads(row[0]).get('draft') if row else None
            if body and body.get('binding',{}).get('sample_id')==SAMPLE_ID:
                try:checked_import(body['payload'])
                except (ExpressionError,TypeError,KeyError):return 'RESOURCE_IMPORT_INTEGRITY_FAILED',{}
        return super()._apply(db,e,device)
    def material(self,db,message_id,actor):
        row,payload=super().material(db,message_id,actor)
        if payload.get('resource_id')=='FIC-EXPR-EDITOR':checked_import(payload)
        return row,payload

class ResourceGateway(RouteGateway):
    def __init__(self,db,provision=None):
        self.editor_epoch='';self.edit_sequence=0
        self.catalog=load_catalog();self.drafts={};self.nearby_engine=NearbyExpression(self.catalog);self.active_routes={A:CLOUD};self.display_heads={};self.head_generation=0
        self.provision=copy.deepcopy(provision if provision is not None else load_provision());self.store=ResourceStore(str(db));self.journal=ResourceJournal(db);self.lock=threading.RLock();self.sequence=0;self.last=None;self.reset(startup=True)
    def reset(self,startup=False):
        with self.lock:
            self.editor_epoch='FIC-EDITOR-EPOCH-'+secrets.token_hex(10);self.edit_sequence=0
            super().reset(startup)
            # A previous process's editor token cannot create a fresh confirmation.
            for draft in self.drafts.values():
                if draft['binding'].get('sample_id')==SAMPLE_ID:draft.update(ready=False,reason='EDITOR_RESTART_REIMPORT_REQUIRED')
            return self.snapshot()
    def snapshot(self):
        with self.lock:
            result=super().snapshot();result['expression']['resource_import']=dict(domain=RESOURCE_DOMAIN,limits=copy.deepcopy(LIMITS),editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence,editor_web_only=True,editor_authentication='PUBLIC_FICTIONAL_FIXTURE_NOT_PHYSICAL_PROOF',a08_editor='HASH_LOCKED_COMPONENT_QA_ONLY_R10_E2E_PENDING',restart='NEW_EDITOR_EPOCH_REIMPORT_REQUIRED_NO_AUTOMATIC_CONFIRMATION')
            return result
    def resource_result(self,e,code,payload):
        self.record(RESOURCE_DOMAIN,e,code,payload)
        return {**self.last,'state':self.engine.snapshot(),'backend':self.backend(),'nearby':self.nearby_engine.snapshot(),'safety':self.safety_status()}
    def check_editor_context(self,e):
        if not isinstance(e.get('editor_epoch'),str) or len(e['editor_epoch'])>100 or type(e.get('edit_sequence')) is not int or not 0<=e['edit_sequence']<=1000000:raise ValueError('bounded editor context required')
        return e['editor_epoch']==self.editor_epoch and e['edit_sequence']==self.edit_sequence
    def route_draft_svg(self,route,actor):
        with self.lock:
            draft=(self.nearby_engine.drafts if route==NEAR else self.drafts).get(actor)
            if not draft or draft['binding'].get('sample_id')!=SAMPLE_ID:return super().route_draft_svg(route,actor)
            if not draft['ready']:return svg(dict(paths=[],frame=None))
            payload=checked_import(draft['payload']);session=start(payload,'FIC-IMPORT-DRAFT-READ-ONLY','FIC-IMPORT-DRAFT-READ-ONLY')
            while session['state']=='PLAYING':session,_=advance(payload,session,session['run_id'],120)
            return svg(session)  # Complete candidate, no message/run/receipt creation.
    def edit_fence(self,e):
        if self.edit_sequence>=1000000:raise ValueError('editor experiment sequence exhausted')
        self.edit_sequence+=1;self.nearby_engine.invalidate('EDITOR_CONTENT_OR_CONTEXT_CHANGED')
        for mapping in (self.drafts,self.nearby_engine.drafts):
            if A in mapping:mapping[A].update(ready=False,reason='EDITOR_CHANGED_REIMPORT_REQUIRED')
        # Restriction metadata only: no new resource or Nearby business content in this journal.
        self.journal.append(dict(kind='expression_edit_fence',actor=A,editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence))
        self.sql()
        return self.resource_result(e,'EDITOR_EDIT_FENCE_APPLIED',dict(editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence,confirmation_invalidated=True,messages_created=0))
    def import_draft(self,e):
        if e.get('route') not in (CLOUD,NEAR) or e.get('recipient')!=B or type(e.get('editor_revision')) is not int or not 0<=e['editor_revision']<=1000000:raise ValueError('fixed recipient, explicit route and bounded revision required')
        payload=checked_import(e.get('resource'));route=e['route']
        binding=dict(actor=A,sample_id=SAMPLE_ID,resource_id=payload['resource_id'],resource_version=1,content_sha256=payload['content_sha256'],recipient=B,route=route,editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence,editor_revision=e['editor_revision'])
        mapping=self.nearby_engine.drafts if route==NEAR else self.drafts;previous=mapping.get(A)
        same=previous and previous['binding']==binding and previous['ready'] and self.active_routes.get(A)==route
        if same:draft=previous
        elif route==NEAR:
            draft=self.nearby_engine.select(binding,payload,'朋友端自由手写候选（虚构）',force=True)
            self.journal.append(dict(kind='expression_route_fence',actor=A,route=NEAR))
        else:
            draft=dict(actor=A,draft_id='FIC-DRAFT-'+secrets.token_hex(10),binding=binding,binding_hash=digest(binding),ready=True,reason='READY',title='朋友端自由手写候选（虚构）',payload=payload,contains_executable_confirmation=False)
            self.drafts[A]=draft;self.nearby_engine.invalidate('EXPLICIT_ROUTE_CHANGED_TO_CLOUD')
            self.journal.append(dict(kind='expression_draft',draft=copy.deepcopy(draft)))
        self.active_routes[A]=route;self.sql()
        return self.resource_result(e,'LOCAL_IMPORTED_DRAFT_ONLY_NOT_QUEUED',dict(draft_id=draft['draft_id'],ready=True,binding=copy.deepcopy(binding),binding_hash=draft['binding_hash'],route=route,editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence,contains_executable_confirmation=False))
    def dispatch(self,request):
        if not isinstance(request,dict):return super().dispatch(request)
        domain=request.get('domain');e=copy.deepcopy(request.get('event'));self.envelope(e)
        with self.lock:
            if domain==RESOURCE_DOMAIN:
                if set(request)!={'domain','event'} or e['actor']!=A or e['kind'] not in ('expression_import_draft','expression_edit_barrier'):raise ValueError('exact sender resource experiment required')
                fields={'scope','protocol_version','kind','actor','editor_epoch','edit_sequence'}
                if e['kind']=='expression_import_draft':fields|={'resource','recipient','route','editor_revision'}
                if set(e)!=fields:raise ValueError('exact import/barrier fields required')
                if not self.check_editor_context(e):return self.resource_result(e,'EDITOR_CONTEXT_CHANGED_REIMPORT_REQUIRED',dict(editor_epoch=self.editor_epoch,edit_sequence=self.edit_sequence,messages_created=0))
                return self.edit_fence(e) if e['kind']=='expression_edit_barrier' else self.import_draft(e)
            if domain==DOMAIN and e['kind']=='expression_draft' and e.get('sample_id') not in self.catalog:raise ValueError('dynamic resources require strict import entry')
            if domain in (DOMAIN,NEAR_DOMAIN) and e['kind'] in ('expression_preview','expression_confirm'):
                drafts=self.nearby_engine.drafts if domain==NEAR_DOMAIN else self.drafts;d=drafts.get(A)
                if d and d['binding'].get('sample_id')==SAMPLE_ID:
                    b=d['binding']
                    if not d['ready'] or b.get('editor_epoch')!=self.editor_epoch or b.get('edit_sequence')!=self.edit_sequence:return self.resource_result(e,'EDITOR_CHANGED_REIMPORT_REQUIRED',{})
            return super().dispatch(request)

class ResourceHandler(RouteHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/api/expression/import-limits':return self.reply(200,LIMITS)
        files={'/':('friend-expression.html','text/html; charset=utf-8'),'/friend-expression-client.js':('friend-expression-client.js','application/javascript; charset=utf-8'),'/friend-editor-core.js':('friend-editor-core.js','application/javascript; charset=utf-8'),'/friend-editor-ui.js':('friend-editor-ui.js','application/javascript; charset=utf-8'),'/r9':('nearby-expression.html','text/html; charset=utf-8')}
        if path in files:
            name,mime=files[path];return self.reply(200,(ROOT/name).read_bytes(),mime)
        return super().do_GET()

def server(db,port=0,provision=None):return _server(ResourceGateway(db,provision),port)
def _server(gateway,port):
    http=ThreadingHTTPServer(('127.0.0.1',port),ResourceHandler);http.gateway=gateway;return http
