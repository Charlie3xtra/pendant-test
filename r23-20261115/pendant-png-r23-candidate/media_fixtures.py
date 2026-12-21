"""Two fixed generated PNG originals. No arbitrary file path or user media input."""
from pathlib import Path
import base64,hashlib,secrets
from identity_service import IdentityError

ROOT=Path(__file__).resolve().parent
FIXTURES={
    'FIC-PIXELS-A':dict(sha256='c2cf7013aa9fdbc8f8127fe2d2dd6043211a40503a9aaed7e67de023e8f478c5',byte_count=98),
    'FIC-PIXELS-B':dict(sha256='88ba0754cb5138a344bcbc6c21cb8af3c7e73d65dab597d40cbf77786c60e389',byte_count=98),
}
MAX_DECODED=32768
MEDIA_SCOPE='SYNTHETIC_PNG_ORIGINAL_BYTES_AND_METADATA'
def original(ident):
    spec=FIXTURES[ident];data=(ROOT/'media-fixtures'/(ident+'.png')).read_bytes()
    if len(data)!=spec['byte_count'] or hashlib.sha256(data).hexdigest()!=spec['sha256']:raise ValueError('FIXED_SYNTHETIC_FIXTURE_INTEGRITY_FAILED')
    return data
def asset_key(ident,user):return ident+'-'+user
def asset(photo):
    for ident,spec in FIXTURES.items():
        if photo['asset_key']==asset_key(ident,photo['uploader']) and photo['uploader'] in ('FIC-U-A','FIC-U-B','FIC-U-C'):
            return dict(fixture_id=ident,asset_key=photo['asset_key'],uploader=photo['uploader'],kind=MEDIA_SCOPE,media_type='image/png',media_sha256=spec['sha256'],byte_count=spec['byte_count'],width=16,height=16)
    return None
def decode(fields):
    ident=fields['fixture_id'];value=fields['data_base64']
    if ident not in FIXTURES or fields['media_type']!='image/png':raise IdentityError(400,'FIXED_SYNTHETIC_PNG_REQUIRED')
    if not isinstance(value,str) or len(value)>4*((MAX_DECODED+2)//3):raise IdentityError(413,'MEDIA_BYTES_TOO_LARGE')
    try:
        raw=base64.b64decode(value,validate=True)
        if base64.b64encode(raw).decode('ascii')!=value:raise ValueError('noncanonical')
    except (ValueError,UnicodeEncodeError):raise IdentityError(400,'CANONICAL_BASE64_REQUIRED') from None
    if len(raw)>MAX_DECODED:raise IdentityError(413,'MEDIA_BYTES_TOO_LARGE')
    if fields['content_sha256']!=FIXTURES[ident]['sha256'] or not secrets.compare_digest(raw,original(ident)):raise IdentityError(400,'FIXED_SYNTHETIC_BYTES_AND_SHA_REQUIRED')
    return raw
