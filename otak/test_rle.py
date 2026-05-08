"""Test cepat untuk verifikasi RLE decoder format (count)char."""
import sys
sys.path.insert(0, '.')
from map_env import MapEnvironment
me = MapEnvironment()

# Test RLE decoder format baru: (count)char
tests = [
    ('0102', '0102'),                        # Semua tunggal
    ('(4)0', '0000'),                        # 4x '0'
    ('(12)1', '111111111111'),               # 12x '1'
    ('(3)0210', '000210'),                   # 3x0, lalu 2,1,0
    ('(5)0(12)0', '0' * 5 + '0' * 12),      # 5x0 + 12x0
    ('0011', '0011'),                        # Campuran tunggal
    ('(4)0(3)122', '00001112' + '2'),        # 4x0, 3x1, 2, 2
    ('(41)0', '0' * 41),                     # Besar
    ('', ''),                                # Empty
    ('012', '012'),                          # Tiga tunggal
]
all_ok = True
for rle, expected in tests:
    got = me._decode_rle_robust(rle)
    status = 'OK' if got == expected else 'FAIL'
    if got != expected:
        all_ok = False
        print(f'{status} RLE "{rle}" -> "{got}" (expect "{expected}")')
    else:
        print(f'{status} RLE "{rle}" len={len(got)}')

# Test decode + format
data = {
    'cx': 10, 'cy': 10, 'r': 2,
    'x0': 8, 'y0': 8, 'sw': 5, 'sh': 5,
    'rle': '(5)0(5)0101200(5)001(3)0',
    'b': 'PB,2,2,1;BN,4,4,0'
}
result = me.decode_area_scan(data)
print(f'\nGrid shape: {result["grid"].shape}')
print(f'Buildings: {len(result["buildings"])}')
print()
print(me.format_area_for_ai(result))
print()
print('All tests passed!' if all_ok else 'SOME TESTS FAILED!')
