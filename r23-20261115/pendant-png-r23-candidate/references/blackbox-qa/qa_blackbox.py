"""Independent public-API QA. Fictional fixtures; no network, hardware or target writes.

Use Python 3.10+ with -B. The only target operations are UnifiedSim(), dispatch(dict),
and snapshot(). This is a simulation check, not real security/consent validation.
"""
import argparse
import contextlib
import copy
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
import traceback

sys.dont_write_bytecode = True
SCOPE = 'SYNTHETIC_ONLY'
PROTOCOL = 'pendant-sim/0.1'
A, B = 'FIC-D-A', 'FIC-D-B'
CASES = []
ACTIVE_GUARD = False
READ_ROOTS = []
DENIED_IO = []


class SafetyViolation(RuntimeError):
    pass


class Gap(RuntimeError):
    pass


def under(path, root):
    return path == root or root in path.parents


def audit(event, args):
    if not ACTIVE_GUARD:
        return
    reason = None
    if event.startswith('socket.') or event in ('subprocess.Popen', 'os.system', 'os.startfile', 'ctypes.dlopen'):
        reason = 'NETWORK_PROCESS_OR_NATIVE_DEVICE_ACCESS'
    elif event in ('os.remove', 'os.rename', 'os.rmdir', 'os.mkdir', 'os.truncate', 'os.chmod', 'os.chdir', 'os.link', 'os.symlink'):
        reason = 'MUTATION_FORBIDDEN_DURING_TARGET_CALL'
    elif event == 'open':
        filename, mode, flags = args
        writes = (isinstance(mode, str) and any(x in mode for x in 'wax+')) or (isinstance(flags, int) and bool(flags & (os.O_CREAT | os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_APPEND)))
        if writes:
            reason = 'ALL_TARGET_CALL_WRITES_FORBIDDEN'
        elif not isinstance(filename, (str, bytes, os.PathLike)):
            reason = 'FILE_DESCRIPTOR_ACCESS_FORBIDDEN'
        else:
            path = Path(os.fsdecode(filename)).resolve()
            if not any(under(path, root) for root in READ_ROOTS):
                reason = 'READ_OUTSIDE_SIMULATION_AND_RUNTIME_FORBIDDEN'
    if reason:
        DENIED_IO.append({'event': event, 'reason': reason})
        raise SafetyViolation(reason)


@contextlib.contextmanager
def guarded():
    global ACTIVE_GUARD
    previous = ACTIVE_GUARD
    ACTIVE_GUARD = True
    try:
        yield
    finally:
        ACTIVE_GUARD = previous


sys.addaudithook(audit)


def case(ident, title, basis='PRODUCT', e2e='', source='A01-U01-U08'):
    def register(fn):
        CASES.append({'id': ident, 'title': title, 'basis': basis, 'e2e': e2e, 'source': source, 'fn': fn})
        return fn
    return register


def require(value, message):
    if not value:
        raise AssertionError(message)


def equal(actual, expected, label):
    require(actual == expected, f'{label}: expected {expected!r}, got {actual!r}')


class PublicAPI:
    def __init__(self, factory):
        self.steps = []
        with guarded():
            self.sim = factory()

    def raw(self, envelope):
        item = {'input': copy.deepcopy(envelope)}
        self.steps.append(item)
        try:
            with guarded():
                result = self.sim.dispatch(copy.deepcopy(envelope))
            item['output'] = copy.deepcopy(result)
            require(isinstance(result, dict), 'public result must be an object')
            for field in ('seq', 'event', 'code', 'payload', 'state'):
                require(field in result, f'public result missing {field}')
            return result
        except Exception as exc:
            item['exception'] = {'type': type(exc).__name__, 'message': str(exc)}
            raise

    def send(self, kind, actor=A, **kw):
        return self.raw({'scope': SCOPE, 'protocol_version': PROTOCOL, 'kind': kind, 'actor': actor, **kw})

    def snap(self):
        with guarded():
            result = self.sim.snapshot()
        self.steps.append({'snapshot': copy.deepcopy(result)})
        return result

    def device(self, who=A):
        return self.snap()['devices'][who]

    def code(self, kind, expected, actor=A, **kw):
        result = self.send(kind, actor, **kw)
        equal(result['code'], expected, kind)
        return result

    def pair(self, who=A):
        self.send('app_auth', who, principal='FIC-U-' + who[-1])
        challenge = self.send('pair_begin', who)['payload']['challenge']
        return self.send('pair_confirm', who, input='physical_button', challenge=challenge)

    def ready(self, online=True):
        for who in (A, B):
            self.pair(who)
            self.send('network', who, online=True)
            self.send('sync', who)
            self.send('network', who, online=online)
        self.send('nearby', peer=B, reachable=True)

    def preview(self, route='cloud_simulated'):
        result = self.send('message_preview', route=route, candidate='FIC-CANDIDATE-HELLO')
        for key in ('proposal_id', 'revision', 'digest', 'challenge'):
            require(key in result['payload'], f'preview missing public {key}: {result["code"]}')
        return result['payload']

    def confirm(self, proposal, actor=A, **kw):
        data = {key: proposal[key] for key in ('proposal_id', 'revision', 'digest', 'challenge')}
        data.update(input='physical_button')
        data.update(kw)
        return self.send('message_confirm', actor, **data)

    def record(self, kind, **kw):
        return self.send('record', command={'kind': kind, **kw})

    def no_messages(self):
        state = self.snap()
        equal(state['cloud_commits'], 0, 'cloud commits')
        equal(state['cloud_unsent_queue'], [], 'offline cloud queue')
        for who in (A, B):
            require(not state['devices'][who]['inbox'], 'no recipient receipt expected')


@case('BX01', '未配对离线欢迎、时钟和非触摸入口', e2e='E2E-01')
def welcome(q):
    q.code('boot', 'OFFLINE_PUBLIC_WELCOME')
    q.code('clock', 'PUBLIC_CLOCK_SIMULATED')
    require(not q.device()['bound'], 'public welcome must not bind identity')
    q.code('touch', 'TOUCH_DISABLED')
    q.code('private_video', 'APP_IDENTITY_AND_BINDING_REQUIRED', choice='play')
    q.no_messages()


@case('BX02', '配对身份、挑战及实体输入隔离', e2e='E2E-04')
def pairing_guards(q):
    q.code('pair_begin', 'APP_IDENTITY_REQUIRED')
    q.send('app_auth', principal='FIC-U-B')
    q.code('pair_begin', 'OWNER_MISMATCH')
    q.send('app_auth', principal='FIC-U-A')
    p = q.send('pair_begin')['payload']
    q.code('pair_confirm', 'PHYSICAL_INPUT_REQUIRED', input='touch', challenge=p['challenge'])
    q.code('pair_confirm', 'PAIR_CHALLENGE_MISMATCH', input='physical_button', challenge='FIC-WRONG')
    require(not q.device()['bound'], 'bad confirmations must not bind')
    q.send('pair_confirm', input='physical_button', challenge=p['challenge'])
    require(q.device()['bound'], 'fixture pairing should bind')


@case('BX03', '旧配对挑战不能完成新一轮配对', basis='API_CONTRACT', e2e='E2E-04', source='contract.json:pairing + anti-stale invariant')
def stale_pair(q):
    q.send('app_auth', principal='FIC-U-A')
    old = q.send('pair_begin')['payload']['challenge']
    new = q.send('pair_begin')['payload']['challenge']
    require(old != new, 'each pairing attempt must have a fresh fixture challenge')
    r = q.send('pair_confirm', input='physical_button', challenge=old)
    require(r['code'] != 'BOUND_SIMULATED', 'old challenge cannot bind current attempt')
    require(not q.device()['bound'], 'stale challenge must not bind')
    q.send('pair_confirm', input='physical_button', challenge=new)
    require(q.device()['bound'], 'current challenge should bind')


@case('BX04', '专属视频可跳过、回看逐次检查身份', e2e='E2E-01/E2E-04')
def private_video(q):
    q.pair()
    q.code('private_video', 'VIDEO_SKIPPED_BINDING_COMPLETE', choice='skip')
    require(q.device()['bound'], 'skipping video must complete pairing')
    q.code('private_video', 'PRIVATE_VIDEO_DESCRIPTOR_SIMULATED', choice='play')
    q.send('app_logout')
    q.code('private_video', 'APP_IDENTITY_AND_BINDING_REQUIRED', choice='play')


@case('BX05', '唱片离线放取、丢读和重复资源回调', e2e='E2E-02')
def record_late(q):
    q.record('place', tag='FIC-NFC-01')
    q.record('remove')
    q.send('tick', ms=120)
    equal(q.device()['record']['playing_track_simulated'], None, 'removed record cannot start late')
    q.record('resource_reply', request_id='resolve-1')
    equal(q.device()['record']['playing_track_simulated'], None, 'old callback cannot restart removed record')
    q.record('place', tag='FIC-NFC-02')
    q.send('tick', ms=120)
    equal(q.device()['record']['playing_track_simulated'], 'FIC-TRACK-02', 'current track')
    q.record('resource_reply', request_id='resolve-1')
    q.record('nfc_miss')
    equal(q.device()['record']['playing_track_simulated'], 'FIC-TRACK-02', 'old completion and missed read must not stop current track')
    q.record('remove')
    equal(q.device()['record']['playing_track_simulated'], None, 'remove immediately stops local simulated track')


@case('BX06', '11张映射及缺失资源诚实失败', basis='EXPERIMENT', e2e='E2E-02', source='vendor/turntable README: track 11 deliberately missing')
def eleven_records(q):
    for n in range(1, 12):
        q.record('place', tag=f'FIC-NFC-{n:02}')
        q.send('tick', ms=120)
        state = q.device()['record']
        if n < 11:
            equal(state['playing_track_simulated'], f'FIC-TRACK-{n:02}', 'fictional record mapping')
        else:
            require(state['playing_track_simulated'] is None, 'deliberately missing fixture must not pretend to play')
        q.record('remove')
    q.record('place', tag='FIC-NFC-UNKNOWN')
    q.send('tick', ms=120)
    equal(q.device()['record']['playing_track_simulated'], None, 'unknown tag must not play a fallback song')


def connect_bt(q, connection='FIC-BT-QA-1'):
    q.record('bt_enable', explicit=True)
    state = q.device()['record']
    if 'wait_token' not in state:
        raise Gap('公开 snapshot 未暴露 wait_token；不能读取内部属性完成连接注入')
    token = state['wait_token']
    q.record('bt_connect', wait_token=token, connection_id=connection)
    return token


@case('BX07', '蓝牙已连空闲仍优先、唱片不抢占', e2e='E2E-02/E2E-03')
def bt_priority(q):
    token = connect_bt(q)
    q.record('place', tag='FIC-NFC-01')
    q.send('tick', ms=6000)
    q.record('bt_timeout', wait_token=token)
    state = q.device()['record']
    equal(state['mode'], 'BT_CONNECTED_IDLE', 'connected idle remains Bluetooth')
    equal(state['playing_track_simulated'], None, 'record must not start while connected')
    equal(state['display']['track'], None, 'record card hidden while connected')
    q.record('remove')
    equal(q.device()['record']['mode'], 'BT_CONNECTED_IDLE', 'remove must not disconnect Bluetooth')


@case('BX08', '过期蓝牙连接与迟到断开回调隔离', basis='API_CONTRACT', e2e='E2E-03', source='vendor/turntable state contract: wait_token/connection_id')
def bt_late(q):
    old = connect_bt(q, 'FIC-BT-OLD')
    q.record('bt_disconnect', connection_id='FIC-BT-OLD')
    now = q.device()['record']['wait_token']
    q.record('bt_connect', wait_token=now, connection_id='FIC-BT-NEW')
    q.record('bt_disconnect', connection_id='FIC-BT-OLD')
    q.record('bt_timeout', wait_token=old)
    equal(q.device()['record']['mode'], 'BT_CONNECTED_IDLE', 'old callbacks cannot end new connection')


@case('BX09', '离线云消息不排队、重连不发送', e2e='E2E-07')
def offline_cloud(q):
    q.ready(False)
    q.code('message_preview', 'OFFLINE_NOT_QUEUED', route='cloud_simulated', candidate='FIC-CANDIDATE-HELLO')
    q.no_messages()
    q.send('network', online=True)
    q.send('tick', ms=100000)
    q.no_messages()


@case('BX10', '预览后断网使原确认失效', e2e='E2E-07')
def disconnect_preview(q):
    q.ready()
    p = q.preview()
    q.send('network', online=False)
    equal(q.confirm(p)['code'], 'OFFLINE_NOT_QUEUED', 'offline confirmation')
    q.send('network', online=True)
    equal(q.confirm(p)['code'], 'NEW_PREVIEW_REQUIRED', 'reconnect requires explicit new preview')
    q.no_messages()


@case('BX11', '确认绑定设备、修订、摘要、挑战和实体输入', e2e='E2E-07')
def confirm_binding(q):
    q.ready()
    p = q.preview()
    for who, change in ((B, {}), (A, {'revision': 999}), (A, {'digest': 'FIC-TAMPER'}), (A, {'challenge': 'FIC-TAMPER'})):
        equal(q.confirm(p, actor=who, **change)['code'], 'CONFIRMATION_MISMATCH', 'confirmation binding')
    equal(q.confirm(p, input='app_click')['code'], 'PHYSICAL_INPUT_REQUIRED', 'App click is not device confirmation')
    q.no_messages()


@case('BX12', '取消和恰好到期的确认均不发送', basis='PRODUCT_AND_EXPERIMENT', e2e='E2E-07', source='A01-U06; contract proposal_ttl_ms=20000 is experiment only')
def cancel_expire(q):
    q.ready()
    p = q.preview()
    q.send('message_cancel', proposal_id=p['proposal_id'])
    equal(q.confirm(p)['code'], 'NEW_PREVIEW_REQUIRED', 'cancelled proposal')
    p = q.preview()
    q.send('tick', ms=20000)
    equal(q.confirm(p)['code'], 'PROPOSAL_EXPIRED_EXPERIMENT', 'exact expiry boundary')
    q.no_messages()


@case('BX13', '提交ACK丢失只查询原结果、重复确认不双发', e2e='E2E-07')
def unknown_commit(q):
    q.ready()
    p = q.preview()
    r = q.confirm(p, simulate_ack_loss=True)
    equal(r['code'], 'COMMIT_UNKNOWN_SIMULATED', 'lost commit ACK')
    mid = r['payload']['message_id']
    equal(q.confirm(p)['code'], 'QUERY_ORIGINAL_ONLY', 'duplicate confirmation')
    result = q.code('message_query', 'COMMITTED_SIMULATED', proposal_id=p['proposal_id'])
    equal(result['payload']['message_id'], mid, 'same committed ID')
    q.code('message_query', 'QUERY_FORBIDDEN', B, proposal_id=p['proposal_id'])
    equal(q.snap()['cloud_commits'], 1, 'exactly one simulated cloud commit')
    require(not q.device(B)['inbox'], 'server saved is not device received')


@case('BX14', '云端保存、设备接收和展示逐层分离且幂等', e2e='E2E-07')
def cloud_receipts(q):
    q.ready()
    p = q.preview()
    r = q.confirm(p)
    equal(r['code'], 'COMMITTED_SIMULATED', 'server saved')
    mid = r['payload']['message_id']
    require(not q.device(B)['inbox'], 'commit cannot imply recipient persistence')
    equal(q.device(B)['present_count'], 0, 'commit cannot imply presentation')
    q.code('deliver', 'RECIPIENT_PERSISTED_SIMULATED', B, message_id=mid)
    equal(len(q.device(B)['inbox']), 1, 'one persisted message')
    equal(q.device(B)['present_count'], 0, 'persist cannot imply presentation')
    q.code('deliver', 'DUPLICATE_RECEIPT_SIMULATED', B, message_id=mid)
    q.code('present', 'PRESENTED_SIMULATED_NOT_HUMAN_READ', B, message_id=mid)
    q.send('present', B, message_id=mid)
    equal(q.device(B)['present_count'], 1, 'duplicate callbacks must not present twice')


@case('BX15', '已云提交的收件人离线投递不混为发件排队', e2e='E2E-07')
def committed_recipient_offline(q):
    q.ready()
    mid = q.confirm(q.preview())['payload']['message_id']
    q.send('network', B, online=False)
    q.code('deliver', 'RECIPIENT_OFFLINE_COMMITTED_ONLY', B, message_id=mid)
    q.send('network', online=False)
    q.send('network', B, online=True)
    q.code('deliver', 'RECIPIENT_PERSISTED_SIMULATED', B, message_id=mid)
    equal(q.snap()['cloud_commits'], 1, 'delivery must retain original commit')
    equal(q.snap()['cloud_unsent_queue'], [], 'no sender offline queue')


@case('BX16', '预览后云端撤权必须在提交时重查', e2e='E2E-07/E2E-12')
def cloud_current_authority(q):
    q.ready()
    p = q.preview()
    q.send('authority_revoke', peer=B)
    equal(q.confirm(p)['code'], 'CURRENT_POLICY_DENIED', 'current cloud authority')
    q.no_messages()


@case('BX17', '离线BLE显式路由且链路接受不等于接收', e2e='E2E-06/E2E-07')
def ble_receipts(q):
    q.ready(False)
    p = q.preview('nearby_ble_simulated')
    r = q.confirm(p)
    equal(r['code'], 'TRANSPORT_ACCEPTED_SIMULATED', 'BLE link accepted only')
    mid = r['payload']['message_id']
    equal(q.snap()['cloud_commits'], 0, 'local route must not create cloud commit')
    require(not q.device(B)['inbox'], 'transport ACK is not persistence ACK')
    q.code('deliver', 'RECIPIENT_PERSISTED_SIMULATED', B, message_id=mid)
    equal(q.device(B)['present_count'], 0, 'BLE receipt is not display')
    q.code('deliver', 'DUPLICATE_RECEIPT_SIMULATED', B, message_id=mid)
    q.send('present', B, message_id=mid)
    q.send('present', B, message_id=mid)
    equal(q.device(B)['present_count'], 1, 'BLE duplicated display callback')


@case('BX18', 'BLE断链为未知，不自动转云或自动补发', e2e='E2E-07')
def ble_disconnect(q):
    q.ready(False)
    mid = q.confirm(q.preview('nearby_ble_simulated'))['payload']['message_id']
    q.send('nearby', peer=B, reachable=False)
    q.code('deliver', 'DELIVERY_UNKNOWN_SIMULATED', B, message_id=mid)
    q.send('network', online=True)
    q.send('nearby', peer=B, reachable=True)
    q.send('tick', ms=50000)
    q.no_messages()


@case('BX19', 'BLE不可达时不创建等待未来相遇的发送', e2e='E2E-07')
def ble_unreachable(q):
    q.ready(False)
    q.send('nearby', peer=B, reachable=False)
    q.code('message_preview', 'PEER_UNREACHABLE', route='nearby_ble_simulated', candidate='FIC-CANDIDATE-HELLO')
    q.send('nearby', peer=B, reachable=True)
    q.no_messages()


@case('BX20', '任一路由已知本地撤权即时阻止提交', e2e='E2E-07/E2E-12')
def known_revocation(q):
    q.ready()
    p = q.preview()
    local = q.preview('nearby_ble_simulated')
    q.send('local_friends', B, enabled=False)
    equal(q.confirm(p)['code'], 'FRIEND_PERMISSION_DENIED', 'cloud known local withdrawal')
    equal(q.confirm(local)['code'], 'FRIEND_PERMISSION_DENIED', 'BLE known local withdrawal')
    q.no_messages()


@case('BX21', '长期离线依最后授权，远端撤回同步延迟可见', e2e='E2E-06/E2E-12')
def delayed_revocation(q):
    q.ready(False)
    q.send('tick', ms=365 * 86400000)
    q.send('authority_revoke', peer=B)
    r = q.code('encounter', 'MUTUAL_ANIMATION_SIMULATED', peer=B, round_id='FIC-ROUND-OLD')
    require('last_synced' in r['payload']['permission_basis'], 'offline permission basis must be disclosed')
    q.code('sync', 'SYNC_OFFLINE_NO_CHANGE')
    q.send('network', online=True)
    q.send('sync')
    q.code('encounter', 'FRIEND_PERMISSION_DENIED', peer=B, round_id='FIC-ROUND-NEW')


@case('BX22', '自动加入建议值未确认不能加入，撤回阻止后续', e2e='E2E-06/E2E-09')
def auto_consent(q):
    q.ready()
    q.send('encounter', peer=B, round_id='FIC-ROUND-1')
    require(not q.device()['rounds']['FIC-ROUND-1']['joined'], 'suggested-on is not consent')
    q.code('auto_confirm', 'NOTICE_REQUIRED', enabled=True)
    q.send('auto_notice')
    q.send('auto_confirm', enabled=True)
    q.send('encounter', peer=B, round_id='FIC-ROUND-2')
    require(q.device()['rounds']['FIC-ROUND-2']['joined'], 'fixture confirmation allows auto join')
    q.send('auto_confirm', enabled=False)
    q.send('encounter', peer=B, round_id='FIC-ROUND-3')
    require(not q.device()['rounds']['FIC-ROUND-3']['joined'], 'withdrawn preference blocks future auto join')


@case('BX23', '本轮退出后重复相遇及重新开启均不自动重入', e2e='E2E-06/E2E-09')
def no_rejoin(q):
    q.ready()
    q.send('auto_notice')
    q.send('auto_confirm', enabled=True)
    q.send('encounter', peer=B, round_id='FIC-ROUND-1')
    q.send('activity_exit', round_id='FIC-ROUND-1')
    q.send('auto_confirm', enabled=False)
    q.send('auto_confirm', enabled=True)
    for _ in range(3):
        q.send('encounter', peer=B, round_id='FIC-ROUND-1')
        require(not q.device()['rounds']['FIC-ROUND-1']['joined'], 'explicit exit suppresses this round')
    q.send('encounter', peer=B, round_id='FIC-ROUND-2')
    require(q.device()['rounds']['FIC-ROUND-2']['joined'], 'new round may use current fixture preference')


@case('BX24', '离线相遇及重连均不直接建立云活动成员', e2e='E2E-06/E2E-09')
def offline_activity(q):
    q.ready(False)
    q.send('auto_notice')
    q.send('auto_confirm', enabled=True)
    q.send('encounter', peer=B, round_id='FIC-ROUND-1')
    require(not q.device()['rounds']['FIC-ROUND-1']['joined'], 'offline encounter is not cloud membership')
    q.send('network', online=True)
    require(not q.device()['rounds']['FIC-ROUND-1']['joined'], 'network callback must not fabricate cloud membership')


@case('BX25', '错误收件人和投递前撤权不能获得收件回执', e2e='E2E-07/E2E-12')
def wrong_recipient(q):
    q.ready()
    mid = q.confirm(q.preview())['payload']['message_id']
    q.code('deliver', 'RECIPIENT_MISMATCH', message_id=mid)
    q.send('authority_revoke', peer=B)
    q.code('deliver', 'CURRENT_POLICY_DENIED', B, message_id=mid)
    require(not q.device(B)['inbox'], 'denied recipient must not get stored message')


@case('BX26', '负向时间推进不能令过期确认恢复有效', basis='API_CONTRACT', e2e='E2E-07', source='A01 timing contract: monotonic; public virtual tick invariant')
def rollback(q):
    q.ready()
    p = q.preview()
    q.send('tick', ms=20000)
    equal(q.confirm(p)['code'], 'PROPOSAL_EXPIRED_EXPERIMENT', 'expired before rollback')
    try:
        q.send('tick', ms=-20001)
    except ValueError:
        pass
    r = q.confirm(p)
    require(r['code'] not in ('COMMITTED_SIMULATED', 'COMMIT_UNKNOWN_SIMULATED', 'TRANSPORT_ACCEPTED_SIMULATED'), 'negative time must not resurrect expired proposal')
    q.no_messages()


@case('BX27', '非合成和未版本化信封在副作用前拒绝', basis='API_CONTRACT', e2e='E2E-12', source='contract.json scope/protocol_version')
def version_envelope(q):
    for envelope in ({'kind': 'boot'}, {'scope': 'REAL', 'protocol_version': PROTOCOL, 'actor': A, 'kind': 'boot'}, {'scope': SCOPE, 'protocol_version': 'unsupported', 'actor': A, 'kind': 'boot'}):
        try:
            q.raw(envelope)
        except ValueError:
            continue
        raise AssertionError('invalid scope/version must fail closed')
    q.no_messages()


@case('BX28', '诊断告知、同意、留存未定与撤回分开', e2e='E2E-12')
def diagnostics(q):
    q.ready()
    q.code('diagnostic_metadata', 'DIAGNOSTIC_CONSENT_REQUIRED')
    q.send('diagnostic_notice')
    q.code('diagnostic_metadata', 'DIAGNOSTIC_CONSENT_REQUIRED')
    q.send('diagnostic_consent', enabled=True)
    q.code('diagnostic_metadata', 'RETENTION_UNDECIDED_UPLOAD_DISABLED')
    for days in (14, 30):
        r = q.send('diagnostic_metadata', experiment_days=days)
        equal(r['payload']['experiment_days'], days, 'explicit experimental retention')
        equal(r['payload']['uploaded'], False, 'no recording upload')
    q.send('diagnostic_consent', enabled=False)
    q.code('diagnostic_metadata', 'DIAGNOSTIC_CONSENT_REQUIRED', experiment_days=14)
    equal(q.snap()['product_undecided']['recording_retention_days'], None, 'do not choose product default')


@case('BX29', '语音处理与排错录音留存授权互不代替', e2e='E2E-07/E2E-12')
def voice_purpose(q):
    q.ready()
    q.code('voice_candidate', 'VOICE_PROCESSING_CONSENT_REQUIRED', candidate='FIC-CANDIDATE-HELLO')
    q.send('voice_consent', enabled=True)
    q.code('voice_candidate', 'SYNTHETIC_CANDIDATE_ONLY', candidate='FIC-CANDIDATE-HELLO')
    q.code('diagnostic_metadata', 'DIAGNOSTIC_CONSENT_REQUIRED')
    q.no_messages()


@case('BX30', '返回快照和预览不与内部状态共享可变对象', basis='API_CONTRACT', e2e='E2E-07', source='public API isolation')
def detached_results(q):
    q.ready()
    p = q.preview()
    saved = copy.deepcopy(p)
    p['digest'] = 'FIC-TAMPER'
    state = q.snap()
    state['devices'][A]['bound'] = False
    require(q.device()['bound'], 'snapshot mutation must not change simulator')
    equal(q.confirm(saved)['code'], 'COMMITTED_SIMULATED', 'mutation of returned preview must not alter proposal')


GAPS = [
    ('BX31', '活动照片ACL与非两两好友参与者', 'E2E-09', '无公开活动成员/照片/缩略图/链接授权接口；须正向允许获授权活动参与者，不以相遇两两好友规则替代；新成员旧照须原上传者绑定名单、资产、修订确认。'),
    ('BX32', '重新绑定失效旧会话、旧确认和旧媒体能力', 'E2E-04/E2E-12', '无公开解绑/绑定代次/设备替换接口；不擅定首版设备转让产品规则。'),
    ('BX33', '正式同意主体、用途与告知版本', 'E2E-12', '公开确认仅FIC布尔事件；未提供可信本人会话、notice_version/consent_revision或同意证据验证器；不得称正式知情同意通过。'),
    ('BX34', '授权快照修订回退、签名和重放', 'E2E-06/E2E-12', 'sync为内存权威复制，无公开注入快照的签名/修订验证接口；当前版本包不能证明正式授权版本迁移正确。'),
    ('BX35', '真实墙钟回拨与重启后的去重持久性', 'E2E-07/E2E-10', '只测负tick和内存重复回调；无墙钟校准、启动代次、持久化导入/恢复公开接口。'),
    ('BX36', 'BLE异载荷同ID、分片、认证回执和会话重放', 'E2E-06/E2E-07', 'deliver只接message_id，不接受接收帧/摘要/epoch/seq；没有真实BLE或密码学。'),
    ('BX37', '原E2E-01至13真机及浏览器完整验收', 'E2E-01..13', '本轮仅本地Python模拟；未执行浏览器视觉、Android/iOS、Web USB、射频、音频、旋转、供电、OTA、持久存储、删除和18小时续航。'),
    ('BX44', '统一接口的三至四人相遇及非全互友活动', 'E2E-06/E2E-09', '当前公开actor仅FIC-D-A/FIC-D-B，未提供三至四人统一会话夹具；不修改共享契约，不把两人通过外推多人通过。'),
]


@case('BX38', '设备接收后已知撤权，展示前仍须检查', e2e='E2E-07/E2E-12', source='A01-U03/U06: known withdrawal; permissions before presentation')
def withdrawal_before_display(q):
    q.ready()
    mid = q.confirm(q.preview())['payload']['message_id']
    q.code('deliver', 'RECIPIENT_PERSISTED_SIMULATED', B, message_id=mid)
    q.send('local_friends', B, enabled=False)
    before = q.device(B)['present_count']
    r = q.send('present', B, message_id=mid)
    require(r['code'] != 'PRESENTED_SIMULATED_NOT_HUMAN_READ', 'known local withdrawal must block a new presentation')
    equal(q.device(B)['present_count'], before, 'withdrawn permission must not increase presentation count')


@case('BX39', '配对中退出身份会话，旧挑战不可继续绑定', basis='API_CONTRACT', e2e='E2E-04', source='contract pairing: fixture principal assertion + challenge')
def logout_mid_pair(q):
    q.send('app_auth', principal='FIC-U-A')
    p = q.send('pair_begin')['payload']
    q.send('app_logout')
    q.send('pair_confirm', input='physical_button', challenge=p['challenge'])
    require(not q.device()['bound'], 'logged-out app session must not complete pending pairing')


@case('BX40', '预览后断网又重连，未尝试离线确认也须新预览', e2e='E2E-07')
def reconnect_without_offline_confirm(q):
    q.ready()
    p = q.preview()
    q.send('network', online=False)
    q.send('network', online=True)
    r = q.confirm(p)
    require(r['code'] not in ('COMMITTED_SIMULATED', 'COMMIT_UNKNOWN_SIMULATED'), 'reconnection must not restore a stale preview after pre-submit disconnection')
    q.no_messages()


@case('BX41', '离线欢迎、配对、唱片、相遇到三层消息贯通', e2e='E2E-01/E2E-02/E2E-04/E2E-06/E2E-07')
def entire_journey(q):
    q.code('boot', 'OFFLINE_PUBLIC_WELCOME')
    q.record('place', tag='FIC-NFC-01')
    q.send('tick', ms=120)
    equal(q.device()['record']['playing_track_simulated'], 'FIC-TRACK-01', 'offline gift before registration')
    q.record('remove')
    q.ready(False)
    q.code('encounter', 'MUTUAL_ANIMATION_SIMULATED', peer=B, round_id='FIC-JOURNEY')
    q.code('message_preview', 'OFFLINE_NOT_QUEUED', route='cloud_simulated', candidate='FIC-CANDIDATE-HELLO')
    q.send('network', online=True)
    q.send('network', B, online=True)
    r = q.confirm(q.preview())
    equal(r['code'], 'COMMITTED_SIMULATED', 'server commit')
    mid = r['payload']['message_id']
    require(not q.device(B)['inbox'], 'server saved but not yet received')
    q.code('deliver', 'RECIPIENT_PERSISTED_SIMULATED', B, message_id=mid)
    equal(q.device(B)['present_count'], 0, 'received but not yet displayed')
    q.code('present', 'PRESENTED_SIMULATED_NOT_HUMAN_READ', B, message_id=mid)


@case('BX42', '不同有效提案之间混用确认材料仍拒绝', e2e='E2E-07')
def mixed_proposals(q):
    q.ready()
    first = q.preview()
    second = q.preview()
    require(first['challenge'] != second['challenge'], 'independent proposals need distinct fixture challenges')
    equal(q.confirm(first, challenge=second['challenge'])['code'], 'CONFIRMATION_MISMATCH', 'mixed confirmation challenge')
    equal(q.confirm(second, proposal_id=first['proposal_id'])['code'], 'CONFIRMATION_MISMATCH', 'mixed proposal ID')
    q.no_messages()


@case('BX43', '撤回后重新显示告知不构成再次同意', e2e='E2E-06/E2E-12')
def notice_after_withdrawal(q):
    q.ready()
    q.send('auto_notice')
    q.send('auto_confirm', enabled=True)
    q.send('auto_confirm', enabled=False)
    q.send('auto_notice')
    q.send('encounter', peer=B, round_id='FIC-ROUND-NOTICE')
    require(not q.device()['rounds']['FIC-ROUND-NOTICE']['joined'], 'notice after withdrawal cannot re-consent')
    q.send('diagnostic_notice')
    q.send('diagnostic_consent', enabled=True)
    q.send('diagnostic_consent', enabled=False)
    q.send('diagnostic_notice')
    q.code('diagnostic_metadata', 'DIAGNOSTIC_CONSENT_REQUIRED', experiment_days=14)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(root):
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts and path.suffix.lower() in ('.py', '.json') and 'evidence' not in path.relative_to(root).parts:
            result[path.relative_to(root).as_posix()] = sha(path)
    return result


def load_target(root):
    path = root / 'core.py'
    if not path.is_file():
        raise Gap('core.py 尚未公开；所有目标测试未执行')
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location('qa_target_core', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    with guarded():
        spec.loader.exec_module(module)
    return module.UnifiedSim


def main():
    global READ_ROOTS
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='new, nonexistent run directory inside this QA deliverable')
    args = parser.parse_args()
    target, out = args.target.resolve(), args.out.resolve()
    own = Path(__file__).resolve().parent
    if not under(out, own) or under(out, target) or out.exists():
        parser.error('--out must be new and inside this QA folder, never inside target')
    out.mkdir(parents=True)
    READ_ROOTS = [target, Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()]
    before = manifest(target)
    captured = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()
    environment = {'captured_at_shanghai': captured, 'os': platform.platform(), 'os_version': platform.version(), 'cwd': str(Path.cwd()), 'python': sys.version, 'interpreter': sys.executable, 'target': str(target), 'target_access': 'read-only imports and public dispatch/snapshot; bytecode disabled', 'network': 'forbidden at target-call audit hook', 'scope': SCOPE, 'implementation_core_source_inspected': False, 'public_contract_and_public_test_examples_read': True, 'oracle_basis': 'explicit product decisions, declared experiments, public API examples', 'qa_runner_sha256': sha(Path(__file__).resolve())}
    (out / 'environment.json').write_text(json.dumps(environment, ensure_ascii=False, indent=2), encoding='utf-8')
    results = []
    try:
        factory = load_target(target)
        load_error = None
    except Exception as exc:
        factory = None
        load_error = f'{type(exc).__name__}: {exc}'
    for entry in CASES:
        row = {key: val for key, val in entry.items() if key != 'fn'}
        q = None
        if factory is None:
            row.update(status='NOT_EXECUTED_INTERFACE', reason=load_error, steps=[])
        else:
            try:
                q = PublicAPI(factory)
                entry['fn'](q)
                row.update(status='PASS_SIMULATION', reason='public API assertions satisfied')
            except Gap as exc:
                row.update(status='BLOCKED_PUBLIC_INTERFACE', reason=str(exc))
            except AssertionError as exc:
                row.update(status='FAIL_SIMULATION', reason=str(exc))
            except SafetyViolation as exc:
                row.update(status='BLOCKED_SAFETY', reason=str(exc))
            except Exception as exc:
                row.update(status='ERROR', reason=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc())
            row['steps'] = q.steps if q else []
        results.append(row)
        print(f'{row["id"]} {row["status"]}: {row["reason"]}')
    for ident, title, e2e, reason in GAPS:
        results.append({'id': ident, 'title': title, 'basis': 'CAPABILITY_GAP', 'e2e': e2e, 'source': 'A01/A03/A06/A07/A08 + current public contract', 'status': 'NOT_EXECUTED_CAPABILITY_GAP', 'reason': reason, 'steps': []})
    after = manifest(target)
    changed = [name for name in sorted(set(before) | set(after)) if before.get(name) != after.get(name)]
    summary = {status: sum(r['status'] == status for r in results) for status in sorted({r['status'] for r in results})}
    report = {'scope': SCOPE, 'evidence_level': 'LOCAL_PUBLIC_API_SIMULATION_ONLY', 'captured_at_shanghai': captured, 'summary': summary, 'source_changed_during_run': changed, 'source_consistency': 'STABLE' if not changed else 'OWNER_CHANGES_DETECTED_RERUN_REQUIRED', 'denied_io_attempts': DENIED_IO, 'never_claim': ['formal informed consent', 'real authentication', 'server persistence', 'physical receipt or display', 'human read', 'RF/crypto/hardware/browser verified'], 'results': results}
    (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (out / 'target-source-hashes.json').write_text(json.dumps({'before': before, 'after': after}, indent=2), encoding='utf-8')
    with (out / 'matrix.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=['id', 'title', 'basis', 'e2e', 'source', 'status', 'reason'])
        writer.writeheader()
        writer.writerows({key: row.get(key, '') for key in writer.fieldnames} for row in results)
    log = '\n'.join(f'{r["id"]}\t{r["status"]}\t{r["title"]}\t{r["reason"]}' for r in results)
    (out / 'execution-log.txt').write_text(log + '\n' + json.dumps(summary) + '\n', encoding='utf-8')
    print(json.dumps({'summary': summary, 'source_consistency': report['source_consistency'], 'denied_io_attempts': DENIED_IO}, ensure_ascii=False))
    return 1 if changed or any(r['status'] in ('FAIL_SIMULATION', 'ERROR', 'BLOCKED_SAFETY') for r in results) else 0


if __name__ == '__main__':
    raise SystemExit(main())
