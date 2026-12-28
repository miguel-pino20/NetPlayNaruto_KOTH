"""Opt-in, session-scoped UDP lease for one P2P session."""
from contextlib import contextmanager
from ipaddress import IPv4Address
from pathlib import Path
import os
import socket
import struct
import subprocess
import sys
import threading

PORT = 47400
LIFETIME = 60


def android_route():
    """Read the active LAN from the Android foreground service, not /proc."""
    try:
        from jnius import autoclass
        context = autoclass('org.kivy.android.PythonService').mService
        manager = context.getSystemService('connectivity')
        network = manager.getActiveNetwork()
        caps = manager.getNetworkCapabilities(network)
        types = autoclass('android.net.NetworkCapabilities')
        if (not caps or caps.hasTransport(types.TRANSPORT_VPN)
                or not (caps.hasTransport(types.TRANSPORT_WIFI)
                        or caps.hasTransport(types.TRANSPORT_ETHERNET))):
            raise OSError('La reserva requiere Wi-Fi o Ethernet sin VPN.')
        routes = manager.getLinkProperties(network).getRoutes()
        for index in range(routes.size()):
            route = routes.get(index)
            gateway = route.getGateway()
            if route.isDefaultRoute() and gateway and not gateway.isAnyLocalAddress():
                address = gateway.getHostAddress()
                if ':' not in address:
                    return local_router(address), network.getNetworkHandle()
    except OSError:
        raise
    except Exception as exc:
        raise OSError('Android no pudo consultar la red activa.') from exc
    raise OSError('No se encontró la puerta de enlace IPv4.')


def local_router(address):
    ip = IPv4Address(address)
    if not ip.is_private or ip.is_loopback or ip.is_unspecified or ip.is_reserved or ip.is_link_local:
        raise OSError('La puerta de enlace no es un router local.')
    return str(ip)


def gateway():
    routes = []
    if sys.platform == 'win32':
        output = subprocess.check_output(['route.exe', 'print', '-4'], timeout=3,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
        for row in output.decode('ascii', 'ignore').splitlines():
            fields = row.split()
            if len(fields) == 5 and fields[:2] == ['0.0.0.0', '0.0.0.0']:
                routes.append((int(fields[4]), fields[2]))
    else:
        for row in Path('/proc/net/route').read_text().splitlines()[1:]:
            fields = row.split()
            if len(fields) >= 8 and fields[1] == fields[7] == '00000000' and int(fields[3], 16) & 3 == 3:
                raw = int(fields[2], 16).to_bytes(4, sys.byteorder)
                routes.append((int(fields[6]), socket.inet_ntoa(raw)))
    if not routes:
        raise OSError('No se encontró la puerta de enlace IPv4.')
    return local_router(min(routes)[1])


def request(router, lifetime):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((router, 5351))
        data = struct.pack('!BBHHHI', 0, 1, 0, PORT, PORT, lifetime)
        for timeout in (.25, .5, 1):
            sock.settimeout(timeout)
            sock.send(data)
            try:
                reply = sock.recv(64)
            except socket.timeout:
                continue
            if len(reply) < 8 or reply[:2] != b'\x00\x81':
                raise OSError('Respuesta NAT-PMP inválida.')
            result = int.from_bytes(reply[2:4], 'big')
            if result:
                raise OSError(f'El router rechazó la solicitud ({result}).')
            if len(reply) != 16:
                raise OSError('Respuesta NAT-PMP incompleta.')
            internal, external, granted = struct.unpack('!HHI', reply[8:])
            if internal != PORT:
                raise OSError('El puerto confirmado no coincide.')
            return external, granted
    raise OSError('El router no respondió a NAT-PMP.')


@contextmanager
def temporary_mapping():
    """Keep the mapping while the host is running. Never request a permanent rule."""
    stop = threading.Event()
    router = None
    worker = None
    seconds = 0
    android = hasattr(sys, 'getandroidapilevel') or 'PYTHON_SERVICE_ARGUMENT' in os.environ
    route = None

    def same_network():
        if not android:
            return True
        try:
            return android_route() == route
        except (OSError, ValueError):
            return False
    try:
        try:
            if android:
                route = android_route()
                router = route[0]
            else:
                router = gateway()
            external, seconds = request(router, LIFETIME)
            if external != PORT or not 0 < seconds <= LIFETIME:
                raise OSError('El router no concedió la reserva temporal solicitada.')
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f'NAT-PMP: {error} Se intentará P2P directo sin reserva.', flush=True)
            if router and seconds and same_network():
                release(router)
            router = None
        else:
            print(f'NAT-PMP: UDP {PORT} reservado por {seconds} s. Se renovará durante la sesión.', flush=True)

            def renew():
                lease = seconds
                while not stop.wait(lease / 2):
                    try:
                        if not same_network():
                            raise OSError('Cambió la red activa.')
                        port, lease = request(router, LIFETIME)
                        if port != PORT or not 0 < lease <= LIFETIME:
                            raise OSError('Cambió la reserva del router.')
                    except OSError as error:
                        print(f'NAT-PMP: no se pudo renovar la reserva. {error}', flush=True)
                        return

            worker = threading.Thread(target=renew, name='nat-pmp', daemon=True)
            worker.start()
        yield
    finally:
        stop.set()
        if worker:
            worker.join()
        if router and same_network():
            release(router)


def release(router):
    try:
        _, remaining = request(router, 0)
        if remaining:
            raise OSError('El router aún informa una reserva activa.')
        print('NAT-PMP: reserva UDP eliminada.', flush=True)
    except OSError as error:
        print(f'NAT-PMP: no se confirmó la eliminación. {error}', flush=True)
