"""Private IPv6 UDP invitations. Link-local scope IDs never cross devices."""
import hmac
from ipaddress import IPv6Address, IPv6Network
import secrets
import socket
import sys

PORT = 47400
PUBLIC = IPv6Network('2000::/3')
LOCAL = IPv6Network('fc00::/7')


def public_address():
    """Ask the OS for its outbound IPv6 source, without sending a packet."""
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as route:
            route.connect(('2606:4700:4700::1111', PORT))
            source = IPv6Address(route.getsockname()[0])
            if source in PUBLIC:
                return str(source)
    except (OSError, AttributeError):
        pass
    return ''


def interfaces():
    if hasattr(sys, 'getandroidapilevel'):
        # Android restricts netlink enumeration. Java can query the Wi-Fi interface.
        try:
            from jnius import autoclass
            interface = autoclass('java.net.NetworkInterface').getByName('wlan0')
            if interface:
                addresses = interface.getInetAddresses()
                while addresses.hasMoreElements():
                    addr = addresses.nextElement()
                    if addr.isLinkLocalAddress() and ':' in addr.getHostAddress():
                        yield str(IPv6Address(addr.getHostAddress().split('%')[0])), interface.getIndex()
                        return
        except Exception:
            pass
    try:
        available = socket.if_nameindex()
    except (AttributeError, OSError):
        available = []
    if not available:
        try:
            available = [(socket.if_nametoindex('wlan0'), 'wlan0')]
        except (AttributeError, OSError):
            pass
    physical = [(i, name) for i, name in available if name.startswith(('en', 'eth', 'wl'))]
    for index, name in physical or available:
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as route:
                route.connect(('ff02::1', PORT, 0, index))
                source = IPv6Address(route.getsockname()[0])
                if source.is_link_local:
                    yield str(source), index
        except (OSError, AttributeError):
            continue


def suggested():
    return public_address() or next((addr for addr, _ in interfaces()), '')


def parse(invitation):
    address, _, key = invitation.strip().partition('@')
    try:
        ip = IPv6Address(address)
        if ip.scope_id or not (ip in PUBLIC or ip in LOCAL or ip.is_link_local):
            raise ValueError
        if len(key) != 32 or len(bytes.fromhex(key)) != 16:
            raise ValueError
    except ValueError:
        raise ValueError('Invitación IPv6 inválida. Pega la dirección y la clave de P1 completas.') from None
    return str(ip), bytes.fromhex(key)


def create(address):
    invitation = address.strip() + '@' + secrets.token_hex(16)
    parse(invitation)
    return invitation


class SignedSocket(socket.socket):
    """Authenticate the whole datagram before allowing a private guest to join."""
    def __init__(self, key, host):
        super().__init__(socket.AF_INET6, socket.SOCK_DGRAM)
        self.tx = hmac.digest(key, b'host' if host else b'guest', 'sha256')
        self.rx = hmac.digest(key, b'guest' if host else b'host', 'sha256')

    def sendto(self, data, addr):
        tag = hmac.digest(self.tx, data, 'sha256')[:16]
        return super().sendto(tag + data, addr) - 16

    def recvfrom(self, size):
        packet, addr = super().recvfrom(size + 17)
        tag, data = packet[:16], packet[16:]
        if len(data) > size or not hmac.compare_digest(tag, hmac.digest(self.rx, data, 'sha256')[:16]):
            return b'', addr
        return data, addr


def open_link(invitation, host):
    address, key = parse(invitation)
    scopes = [0]
    if IPv6Address(address).is_link_local:
        scopes = [index for local, index in interfaces() if not host or local == address]
        if not scopes:
            raise ValueError('IPv6 local no disponible. Comprueba la conexión Wi-Fi o Ethernet.')
    sock = SignedSocket(key, host)
    try:
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        endpoints = [(address, PORT, 0, index) for index in scopes]
        sock.bind(endpoints[0] if host else ('::', 0))
        if not host and scopes == [0]:
            sock.connect(endpoints[0])
        return sock, endpoints
    except Exception:
        sock.close()
        raise
