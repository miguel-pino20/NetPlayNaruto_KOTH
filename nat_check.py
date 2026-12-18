"""Read-only IPv4 diagnostic shared by desktop and Android."""
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
import socket
import time

import netlink
import ipv6_link


def _gateway_seen():
    """Discover an IGD on the local link. Never follow URLs or request port changes."""
    target = b'urn:schemas-upnp-org:device:InternetGatewayDevice:1'
    request = (b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
               b'MAN: "ssdp:discover"\r\nMX: 1\r\nST: ' + target + b'\r\n\r\n')
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            sock.sendto(request, ('239.255.255.250', 1900))
            end = time.monotonic() + 1.2
            while (remaining := end - time.monotonic()) > 0:
                sock.settimeout(remaining)
                data = sock.recv(4096)
                if data.startswith(b'HTTP/1.1 200') and target.lower() in data.lower():
                    return True
    except OSError:
        pass
    return False


@dataclass(frozen=True)
class Report:
    local: str = ''
    port: int = 0
    primary: tuple | None = None
    secondary: tuple | None = None
    gateway: bool = False
    ipv6: str = ""

    @property
    def result(self):
        if not self.port:
            return 'busy'
        if not self.primary:
            return 'offline'
        if not self.secondary:
            return 'partial'
        return 'stable' if self.primary == self.secondary else 'variable'

    def text(self, language='es'):
        def pick(es, en, pt):
            return {'es': es, 'en': en, 'pt': pt}.get(language, es)

        if not self.port:
            return pick('UDP 47400 no disponible. Cierra la partida y vuelve a probar.',
                        'UDP 47400 unavailable. Close the match and retry.',
                        'UDP 47400 indisponível. Feche a partida e tente novamente.')
        advice = {
            'offline': pick('UN5 no respondió por UDP. Reintenta o cambia de red.',
                            'No UDP reply from UN5. Retry or change networks.',
                            'UN5 não respondeu por UDP. Tente novamente ou troque de rede.'),
            'partial': pick('NAT indeterminada. Solo respondió UN5.',
                            'NAT unknown. Only UN5 replied.', 'NAT indeterminada. Só UN5 respondeu.'),
            'stable': pick('Mapeo estable. Condiciones favorables para P2P.',
                           'Stable mapping. Favorable for P2P.', 'Mapeamento estável. Favorável para P2P.'),
            'variable': pick('Mapeo variable. Si P2P falla, prueba otra red o Netplay.',
                             'Mapping varies. If P2P fails, try another network or Netplay.',
                             'Mapeamento variável. Se P2P falhar, tente outra rede ou Netplay.')
        }
        def masked(endpoint):
            return f'***.***.***.{endpoint[0].split(".")[-1]}:{endpoint[1]}' if endpoint else '—'

        shared = self.local and IPv4Address(self.local) in IPv4Network('100.64.0.0/10')
        cgnat = pick('posible', 'possible', 'possível') if shared else pick('sin confirmar', 'unknown', 'incerto')
        upnp = pick('detectado', 'detected', 'detectado') if self.gateway else pick('sin confirmar', 'unknown', 'incerto')
        route = {'global': pick('ruta pública', 'public route', 'rota pública'),
                 'lan': pick('solo local', 'local only', 'apenas local')}.get(
                     self.ipv6, pick('sin ruta detectada', 'no route detected', 'sem rota detectada'))
        return '\n'.join([advice[self.result], f'IPv6   {route}', f'UDP local   {self.local or "—"}:{self.port}',
                          f'UDP UN5   {masked(self.primary)}', f'UDP NAT    {masked(self.secondary)}',
                          f'UPnP   {upnp}    ·    CGNAT   {cgnat}',
                          pick('Solo una prueba con el rival confirma el enlace. Repite si cambias de red.',
                               'Only a peer test confirms connectivity. Retest after switching networks.',
                               'Só o teste com o rival confirma a conexão. Repita ao trocar de rede.')])


def observe(sock, server, *, proof=False, tries=2):
    try:
        reply = netlink.whoami(sock, netlink.resolve(server), tries=tries, proof=proof)
        return reply[0] if proof else reply
    except (OSError, ValueError, netlink.ServerError):
        return None


def mapping_code(sock, primary):
    secondary = observe(sock, netlink.NAT_PROBE_SERVER, proof=True, tries=1)
    return 'U' if not secondary else 'S' if primary == secondary else 'V'


def room_nick(sock, primary, nick, code=None):
    """Publish only the mapping estimate in the room name."""
    code = code or mapping_code(sock, primary)
    return f'{netlink.P2P_ROOM_PREFIX}{code}-{nick[:9]}'


def room_label(room, name, language):
    prefix = netlink.P2P_ROOM_PREFIX
    marker = str(room.get('nick', ''))[len(prefix):len(prefix)+2]
    labels = {'es': ('estable', 'variable'), 'en': ('stable', 'variable'), 'pt': ('estável', 'variável')}
    stable, variable = labels.get(language, labels['es'])
    status = {'S-': stable, 'V-': variable}.get(marker, '?')
    return f'{name.removeprefix(prefix + marker)} · NAT {status}'


def check():
    try:
        sock = netlink.open_socket(47400)
    except OSError:
        return Report()
    local = ''
    with sock:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
                route.connect(netlink.resolve(netlink.DEFAULT_SERVER))
                local = route.getsockname()[0]
        except (OSError, netlink.ServerError):
            pass
        primary = observe(sock, netlink.DEFAULT_SERVER)
        secondary = observe(sock, netlink.NAT_PROBE_SERVER, proof=True)
        port = sock.getsockname()[1]
    route = 'global' if ipv6_link.public_address() else 'lan' if next(ipv6_link.interfaces(), None) else ''
    return Report(local, port, primary, secondary, _gateway_seen(), route)
