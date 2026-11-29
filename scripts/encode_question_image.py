#!/usr/bin/env python3
"""Create a portable, private JSON image field without embedding any licensed assets in source control."""
import argparse
import base64
import json
from pathlib import Path

MAX_BYTES=128*1024

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image',type=Path)
    parser.add_argument('--alt',required=True)
    parser.add_argument('--caption',default=None)
    parser.add_argument('--output',type=Path,default=None)
    args=parser.parse_args()
    raw=args.image.read_bytes()
    if not 16<=len(raw)<=MAX_BYTES:parser.error('image must be at most 128 KiB')
    if raw.startswith(b'\\x89PNG\\r\\n\\x1a\\n'):mime='image/png'
    elif raw.startswith(b'\\xff\\xd8\\xff'):mime='image/jpeg'
    elif raw[:4]==b'RIFF' and raw[8:12]==b'WEBP':mime='image/webp'
    else:parser.error('only PNG, JPEG or WebP is supported')
    if not 1<=len(args.alt.strip())<=250:parser.error('alt must be 1-250 characters')
    if args.caption is not None and not 1<=len(args.caption.strip())<=500:parser.error('caption must be 1-500 characters')
    obj={'image':{'src':'data:'+mime+';base64,'+base64.b64encode(raw).decode('ascii'),'alt':args.alt.strip()}}
    if args.caption is not None:obj['image']['caption']=args.caption.strip()
    data=json.dumps(obj,ensure_ascii=False,indent=2)+'\\n'
    if args.output:args.output.write_text(data,encoding='utf-8')
    else:print(data,end='')

if __name__=='__main__':main()
