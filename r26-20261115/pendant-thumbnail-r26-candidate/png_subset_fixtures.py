"""Small generated test bytes only; no files, user photographs or network."""
import struct,zlib
def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
def png(*,color=2,bits=8,width=3,height=2,seed=17,ancillary=None):
    channels={0:1,2:3,3:1,4:2,6:4}[color];rowbytes=(width*channels*bits+7)//8
    rows=b''.join(b'\0'+bytes(((seed+j+i)%128 for j in range(rowbytes))) for i in range(height))
    if color==3:rows=b''.join(b'\0'+b'\0'*rowbytes for _ in range(height))
    body=chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,bits,color,0,0,0))
    if color==3:body+=chunk(b'PLTE',b'\x10\x20\x30')
    if ancillary:body+=chunk(*ancillary)
    return b'\x89PNG\r\n\x1a\n'+body+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')
