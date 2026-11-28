"""Rebuild fictional FIT fixtures with the pinned official SDK; no personal data."""
from datetime import UTC, datetime, timedelta
from pathlib import Path
import struct

from garmin_fit_sdk import CrcCalculator, Encoder, Profile

ROOT = Path(__file__).resolve().parent
START = datetime(2026, 1, 1, 12, tzinfo=UTC)


def make(kind):
    encoder = Encoder()
    def write(message, **fields):
        encoder.on_mesg(Profile['mesg_num'][message], fields)
    write('FILE_ID', type=kind, manufacturer='development', product=1, time_created=START)
    if kind == 'course':
        write('COURSE', name='Synthetische FIT-Strecke', sport='cycling')
    def point(second, lon, height=100):
        fields = dict(timestamp=START + timedelta(seconds=second),
                      position_lat=round(52.52 * 2**31 / 180),
                      position_long=round(lon * 2**31 / 180))
        if height is not None:
            fields['enhanced_altitude'] = height
        write('RECORD', **fields)
    point(0, 13.405)
    point(15, 13.40575, 100.5)
    point(30, 13.4065, 101)
    if kind == 'activity':
        write('EVENT', timestamp=START+timedelta(seconds=30), event='timer', event_type='stop_all')
        write('EVENT', timestamp=START+timedelta(seconds=40), event='timer', event_type='start')
        point(40, 13.407, None)
        point(50, 13.40775, 103)
        write('RECORD', timestamp=START+timedelta(seconds=55), power=150)
        point(60, 13.409, 104)
        point(70, 13.40975, 105)
    return bytes(encoder.close())


def compressed():
    # Independently assembled big-endian definitions and compressed timestamp records.
    epoch = datetime(1989, 12, 31, tzinfo=UTC)
    stamp = int((START - epoch).total_seconds())
    data = bytes([0x41, 0, 1]) + struct.pack('>H', 0) + bytes([1, 0, 1, 0, 1, 6])
    data += bytes([0x40, 0, 1]) + struct.pack('>H', 20)
    data += bytes([4, 253, 4, 0x86, 0, 4, 0x85, 1, 4, 0x85, 2, 2, 0x84])
    data += bytes([0]) + struct.pack('>IiiH', stamp, 0, 0, 3000)
    data += bytes([0x41, 0, 1]) + struct.pack('>H', 20)
    data += bytes([3, 0, 4, 0x85, 1, 4, 0x85, 2, 2, 0x84])
    data += bytes([0xA0 | ((stamp + 10) & 31)]) + struct.pack('>iiH', 0, 1000, 3005)
    data += bytes([0xA0 | ((stamp + 20) & 31)]) + struct.pack('>iiH', 0, 2000, 3010)
    header = struct.pack('<BBHI4s', 14, 0x10, 21000, len(data), b'.FIT')
    header += struct.pack('<H', CrcCalculator.calculate_crc(header, 0, len(header)))
    full = header + data
    return full + struct.pack('<H', CrcCalculator.calculate_crc(full, 0, len(full)))


if __name__ == '__main__':
    (ROOT / 'synthetic-compressed.fit').write_bytes(compressed())
    for kind in ('activity', 'course'):
        (ROOT / f'synthetic-{kind}.fit').write_bytes(make(kind))
