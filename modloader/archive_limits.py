"""Shared limits for the Mod Studio editor and local game launcher (MiB)."""
MAX_MIB = 1024
MAX_BYTES = MAX_MIB * 1024 * 1024
MAX_FILES = 20_000

def mib(n):
    return f'{n / (1024 * 1024):,.1f} MiB'

def check_limits(count, expanded, packed=None):
    if count > MAX_FILES:
        raise ValueError(f'Too many archive files: {count:,} (limit {MAX_FILES:,}).')
    if expanded > MAX_BYTES:
        raise ValueError(f'Uncompressed project size: {mib(expanded)} (limit {MAX_MIB:,} MiB).')
    if packed is not None and packed > MAX_BYTES:
        raise ValueError(f'Compressed archive size: {mib(packed)} (limit {MAX_MIB:,} MiB).')
