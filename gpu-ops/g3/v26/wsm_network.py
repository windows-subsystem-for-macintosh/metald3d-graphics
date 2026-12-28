# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the guest's one-shot configd publisher aligned with the WSL resolver."""
from ipaddress import IPv4Address
from pathlib import Path
import os
import plistlib
import tempfile

TEMPLATE = Path(__file__).with_name('dev.wsm.network.plist')
DEFAULT = 'd.add ServerAddresses * 10.255.255.254'
OWNER = 'user.idroid.owner'
ROOT_WHEEL = bytes(8)


def resolvers(text):
    servers = []
    for row in text.splitlines():
        fields = row.split()
        if len(fields) < 2 or fields[0] != 'nameserver':
            continue
        try:
            ip = IPv4Address(fields[1])
        except ValueError:
            continue
        if not (ip.is_loopback or ip.is_unspecified or ip.is_multicast) and str(ip) not in servers:
            servers.append(str(ip))
    return servers[:4]


def render(servers):
    dns = ' '.join(str(IPv4Address(ip)) for ip in servers)
    raw = TEMPLATE.read_text()
    if not dns or raw.count(DEFAULT) != 1:
        raise ValueError('invalid WSM DNS template or missing resolver')
    return raw.replace(DEFAULT, 'd.add ServerAddresses * '+dns).encode()


def sync(root, servers):
    # Do not touch SystemConfiguration preferences or create a second service.
    jobs = root / 'Library/LaunchDaemons'
    if jobs.resolve() != jobs or not jobs.is_dir():
        raise RuntimeError('unexpected guest LaunchDaemons path')
    path = jobs / TEMPLATE.name
    if path.is_symlink():
        raise RuntimeError('network job must not be a symlink')
    if not servers:
        return 'offline: no WSL IPv4 DNS'
    data = render(servers)
    if path.exists():
        old = path.read_bytes()
        if plistlib.loads(old).get('Label') != 'dev.wsm.network':
            raise RuntimeError('unrelated guest launch job')
        if (old == data and OWNER in os.listxattr(path) and
                os.getxattr(path, OWNER) == ROOT_WHEEL and path.stat().st_mode & 0o777 == 0o644):
            return 'current'
    with tempfile.NamedTemporaryFile(dir=jobs, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fchmod(out.fileno(), 0o644)
            os.setxattr(tmp, OWNER, ROOT_WHEEL)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return 'installed'
