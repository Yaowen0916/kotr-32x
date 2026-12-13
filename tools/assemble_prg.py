import zipfile, struct

z = zipfile.ZipFile(__import__('sys').argv[1] if len(__import__('sys').argv)>1 else 'knights.zip')
a = z.read('kr_23e.8f')   # 512KB, board loc 8f
b = z.read('kr_22.7f')    # 512KB, board loc 7f
print('kr_23e.8f', len(a), 'kr_22.7f', len(b))

def swap(d):
    x = bytearray(d); x[0::2], x[1::2] = d[1::2], d[0::2]; return bytes(x)

def interleave(x, y):
    out = bytearray(len(x)+len(y))
    out[0::2] = x; out[1::2] = y; return bytes(out)

cands = {
  'A: swap(23e)+swap(22)': swap(a)+swap(b),
  'B: swap(22)+swap(23e)': swap(b)+swap(a),
  'C: interleave(23e,22)': interleave(a,b),
  'D: interleave(22,23e)': interleave(b,a),
  'E: 23e+22 plain': a+b,
  'F: 22+23e plain': b+a,
}
for name, img in cands.items():
    vecs = struct.unpack('>8I', img[:32])
    print('%s  len=%d  SSP=%08X PC0=%08X v2=%08X v3=%08X v4=%08X v5=%08X v6=%08X v7=%08X' %
          (name, len(img), *vecs))
