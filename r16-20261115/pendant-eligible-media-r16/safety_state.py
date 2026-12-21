"""Durable restrictive intents independent of the contended fictional SQLite DB.

Only state/safety transitions are replayed. Message sends and receipts are never queued.
The caller holds the gateway lock. One gateway owns a DB and its sidecar.
"""
import hashlib,json,os
from pathlib import Path

class SafetyJournalError(OSError):pass

class SafetyJournal:
    INTENT_KINDS=('reset','offline','network','policy','cancel')
    def __init__(self,db):
        self.path=Path(str(db)+'.safety.json');self.entries=[];self.failed=False
        try:
            if self.path.exists():
                value=json.loads(self.path.read_text(encoding='utf-8'))
                if value.get('version')!=1 or value.get('scope')!='SYNTHETIC_ONLY':raise ValueError('journal schema')
                self.entries=value['entries']
                for seq,entry in enumerate(self.entries,1):
                    if entry['seq']!=seq or entry['digest']!=self.digest(seq,entry['intent']):raise ValueError('journal integrity')
                    if entry['intent']['kind'] not in self.INTENT_KINDS:raise ValueError('journal intent')
        except (OSError,ValueError,KeyError,TypeError) as exc:
            self.failed=True;raise SafetyJournalError('Safety journal unavailable; startup refused') from exc
    @staticmethod
    def digest(seq,intent):
        return hashlib.sha256(json.dumps(dict(seq=seq,intent=intent),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    def append(self,intent):
        if self.failed:raise SafetyJournalError('Safety journal fault latched; restart requires valid journal')
        seq=len(self.entries)+1
        entry=dict(seq=seq,intent=intent,digest=self.digest(seq,intent))
        entries=self.entries+[entry];temporary=self.path.with_suffix(self.path.suffix+'.tmp')
        try:
            with temporary.open('w',encoding='utf-8') as handle:
                json.dump(dict(version=1,scope='SYNTHETIC_ONLY',entries=entries),handle,ensure_ascii=False)
                handle.flush();os.fsync(handle.fileno())
            os.replace(temporary,self.path)
        except OSError as exc:
            self.failed=True;raise SafetyJournalError('Safety intent could not be persisted; cloud writes closed') from exc
        self.entries=entries
        return seq
    def restore_policy(self,engine):
        for entry in self.entries:
            intent=entry['intent']
            if intent['kind']=='policy':
                for actor,enabled in intent['friends'].items():engine.devices[actor]['local_friends']=enabled
                if not intent['authority_message']:
                    engine.authority.update(message=False,encounter=False,revision=intent['authority_revision'])
