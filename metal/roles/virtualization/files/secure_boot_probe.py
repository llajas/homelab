#!/usr/bin/python3
"""Read-only Secure Boot probe; never changes firmware or host configuration."""
import json
import os
import subprocess
import sys

EFI = '/sys/firmware/efi'
VARS = EFI + '/efivars'
VARIABLE = 'SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c'


def classify(rc, stdout, stderr, mounted, entries, variable):
    """Return only evidence-backed classifications; all ambiguities are unknown."""
    names = [x for x in entries if x.startswith('SecureBoot-')]
    if rc == 0 and stdout == b'SecureBoot disabled\n' and stderr == b'':
        if not mounted or names != [VARIABLE] or variable is None:
            return 'unknown'
        # UEFI 2.11 table 3.3: SecureBoot is BS|RT (0x6), 8-bit.
        # Linux efivarfs prefixes four little-endian attribute bytes.
        if len(variable) != 5 or variable[:4] != b'\x06\x00\x00\x00' or variable[4] != 0:
            return 'unknown'
        return 'disabled'
    if (rc == 255 and stdout == b'' and
            stderr == b"This system doesn't support Secure Boot\n" and
            mounted and not names):
        return 'unsupported'
    return 'unknown'


def main():
    allow_unsupported = sys.argv[1:] == ['--allow-unsupported']
    try:
        p = subprocess.run(['mokutil', '--sb-state'], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env={**os.environ, 'LC_ALL': 'C'},
                           timeout=15, check=False)
        if not os.path.isdir(EFI):
            raise RuntimeError('UEFI sysfs directory unavailable')
        with open('/proc/self/mountinfo', encoding='utf-8') as f:
            mounts = [line.split(' - ', 1) for line in f]
        mounted = any(len(parts) == 2 and len(parts[0].split()) >= 5 and
                      parts[0].split()[4] == VARS and parts[1].split()[0] == 'efivarfs'
                      for parts in mounts)
        if not mounted:
            raise RuntimeError('efivarfs is not mounted at ' + VARS)
        with os.scandir(VARS) as it:
            entries = [entry.name for entry in it]
        names = [x for x in entries if x.startswith('SecureBoot-')]
        variable = None
        if names == [VARIABLE]:
            with open(os.path.join(VARS, VARIABLE), 'rb') as f:
                variable = f.read(6)
        state = classify(p.returncode, p.stdout, p.stderr, mounted, entries, variable)
        print(json.dumps({'state': state, 'mokutil_rc': p.returncode,
                          'mokutil_stdout': p.stdout.decode('utf-8', 'backslashreplace'),
                          'mokutil_stderr': p.stderr.decode('utf-8', 'backslashreplace'),
                          'secureboot_variables': names}))
        if state != 'disabled' and not (state == 'unsupported' and allow_unsupported):
            sys.exit(1)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, IndexError) as e:
        print(json.dumps({'state': 'unknown', 'error': str(e)}))
        sys.exit(1)


if __name__ == '__main__':
    main()
