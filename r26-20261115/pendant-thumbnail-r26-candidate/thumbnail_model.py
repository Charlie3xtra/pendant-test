"""Bounded opaque PNG -> deterministic RGB8 thumbnail, no general image library."""
from collections import OrderedDict
from pathlib import Path
import copy,hashlib,json,struct,zlib
from png_subset_service import inspect_subset,SEMANTIC
from identity_service import IdentityError
from vendor.a06_png_r3.png_guard import paeth,SIGNATURE

ROOT=Path(__file__).resolve().parent
PROFILE={
    'scope':'SYNTHETIC_ONLY','version':'pendant-thumbnail-r26/0.1',
    'source_semantic_profile':SEMANTIC,'max_width':64,'max_height':64,
    'max_cache_entries':32,'algorithm':'NEAREST_TOP_LEFT_ASPECT_FLOOR_RGB8_V1',
    'upscale':False,'cache':'PRIVATE_PROCESS_MEMORY_LRU_NOT_AUTHORITY',
    'production_defaults':False,'EXIF_processing':False,
}
def load_profile():return json.loads((ROOT/'THUMBNAIL-PROFILE.json').read_text(encoding='utf-8'))
def validate_profile(profile):
    if profile!=PROFILE:raise ValueError('EXACT_EXPLICIT_R26_THUMBNAIL_PROFILE_REQUIRED')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def chunk(kind,data):
    return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
def dimensions(w,h,profile):
    mw,mh=profile['max_width'],profile['max_height']
    if w<=mw and h<=mh:return w,h
    if w*mh>=h*mw:return mw,max(1,h*mw//w)
    return max(1,w*mh//h),mh

def derive(raw,source_sha,limits,profile):
    validate_profile(profile)
    spec=inspect_subset(raw,source_sha,limits)
    w,h,bits,color=(spec[k] for k in ('width','height','bit_depth','color_type'))
    palette=None;compressed=[];pos=8
    while pos<len(raw):
        size=int.from_bytes(raw[pos:pos+4],'big');kind=raw[pos+4:pos+8];body=raw[pos+8:pos+8+size]
        if kind==b'IDAT':compressed.append(body)
        if kind==b'PLTE':palette=[tuple(body[i:i+3]) for i in range(0,len(body),3)]
        pos+=size+12
    channels=3 if color==2 else 1
    rowbytes=(w*channels*bits+7)//8;bpp=max(1,(channels*bits+7)//8)
    expected=(rowbytes+1)*h
    decoder=zlib.decompressobj();data=decoder.decompress(b''.join(compressed),expected+1)
    if len(data)!=expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:raise ValueError('BOUNDED_PNG_DECODE_FAILED')
    tw,th=dimensions(w,h,profile);wanted={y*h//th:y for y in range(th)};pixels=bytearray(tw*th*3)
    prior=bytearray(rowbytes)
    for y in range(h):
        start=y*(rowbytes+1);kind=data[start];line=bytearray(data[start+1:start+1+rowbytes])
        if kind>4:raise ValueError('INVALID_PNG_FILTER')
        for j in range(rowbytes):
            a=line[j-bpp] if j>=bpp else 0;b=prior[j];c=prior[j-bpp] if j>=bpp else 0
            pred=0 if kind==0 else a if kind==1 else b if kind==2 else (a+b)//2 if kind==3 else paeth(a,b,c)
            line[j]=(line[j]+pred)&255
        if y in wanted:
            for x in range(tw):
                sx=x*w//tw
                if bits<8:
                    sample=(line[sx*bits//8]>>(8-bits-sx*bits%8))&((1<<bits)-1)
                    rgb=palette[sample] if color==3 else (sample*255//((1<<bits)-1),)*3
                elif color==3:rgb=palette[line[sx]]
                else:
                    values=[]
                    for c in range(channels):
                        i=(sx*channels+c)*(bits//8)
                        value=line[i] if bits==8 else int.from_bytes(line[i:i+2],'big')*255//65535
                        values.append(value)
                    rgb=tuple(values) if color==2 else (values[0],)*3
                target=(wanted[y]*tw+x)*3;pixels[target:target+3]=bytes(rgb)
        prior=line
    scans=b''.join(b'\0'+pixels[y*tw*3:(y+1)*tw*3] for y in range(th))
    encoded=SIGNATURE+chunk(b'IHDR',struct.pack('>IIBBBBB',tw,th,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(scans))+chunk(b'IEND',b'')
    inspect_subset(encoded,sha(encoded),limits)
    return {'png':encoded,'sha256':sha(encoded),'width':tw,'height':th,
            'source_sha256':source_sha,'source_width':w,'source_height':h,
            'algorithm':profile['algorithm']}

class ThumbnailCache:
    def __init__(self,profile,limits):
        validate_profile(profile);self.profile=copy.deepcopy(profile);self.limits=limits
        self.fingerprint=sha(json.dumps(profile,sort_keys=True,separators=(',',':')).encode())
        self.entries=OrderedDict();self.hits=0;self.generated=0;self.evicted=0;self.closed=False
    def resolve(self,photo_id,raw,source_sha,width,height):
        if self.closed:raise RuntimeError('THUMBNAIL_CACHE_CLOSED')
        key=(photo_id,source_sha,self.fingerprint);entry=self.entries.get(key)
        tw,th=dimensions(width,height,self.profile)
        if entry is not None:
            try:
                valid=(entry['photo_id']==photo_id and entry['source_sha256']==source_sha and
                       entry['source_width']==width and entry['source_height']==height and
                       entry['width']==tw and entry['height']==th and entry['algorithm']==self.profile['algorithm'] and
                       type(entry['png']) is bytes and sha(entry['png'])==entry['sha256'])
                if valid:
                    spec=inspect_subset(entry['png'],entry['sha256'],self.limits)
                    valid=(spec['width'],spec['height'],spec['bit_depth'],spec['color_type'])==(tw,th,8,2)
            except (ValueError,KeyError,TypeError,IdentityError):valid=False
            if valid:self.hits+=1;self.entries.move_to_end(key);return dict(entry)
            del self.entries[key]
        entry=dict(derive(raw,source_sha,self.limits,self.profile),photo_id=photo_id)
        self.generated+=1;self.entries[key]=entry
        while len(self.entries)>self.profile['max_cache_entries']:
            self.entries.popitem(last=False);self.evicted+=1
        return dict(entry)
    def close(self):self.entries.clear();self.closed=True
    def audit(self):
        return {'entries':len(self.entries),'hits':self.hits,'generated':self.generated,
                'evicted':self.evicted,'closed':self.closed,'cached_bytes':sum(len(x['png']) for x in self.entries.values())}
