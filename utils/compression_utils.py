import zlib


def compress(data):
    return zlib.compress(data, level=6)


def decompress(data):
    return zlib.decompress(data)
