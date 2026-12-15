# SPDX-License-Identifier: GPL-3.0-or-later
"""Plain-language error messages (HIG Writing Style: the user's terms, not
the system's). describe(exc) gives a short sentence for the screen; the
technical detail stays available behind a Details button."""
from __future__ import annotations

import json
import socket
import ssl
import urllib.error


def is_offline(exc: BaseException) -> bool:
    """True when the error means the network itself is unreachable."""
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, socket.gaierror):
        return True
    if isinstance(reason, OSError) and getattr(reason, "errno", None) in (101, 113):   # ENETUNREACH, EHOSTUNREACH
        return True
    return False


def describe(exc: BaseException) -> str:
    from . import net
    if isinstance(exc, net.GatewayRequired):
        return "O site pede uma verificação do navegador"
    if isinstance(exc, net.HTTPError):
        code = exc.status
        if code == 404:
            return "Não encontrado no site; pode ter sido apagado"
        if code in (401, 403):
            return "O site recusou o acesso"
        if code == 429:
            return "O site recebeu pedidos demais; espere um pouco e tente de novo"
        if 500 <= code < 600:
            return "O site está fora do ar ou com problemas"
        return f"O site respondeu com um erro ({code})"
    if is_offline(exc):
        return "Sem conexão com a internet"
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "O site demorou demais para responder"
    if isinstance(reason, ssl.SSLError):
        return "Problema no certificado de segurança do site"
    if isinstance(reason, ConnectionRefusedError):
        return "O site recusou a conexão"
    if isinstance(reason, (ConnectionError, urllib.error.URLError, OSError)):
        return "Não foi possível falar com o site"
    if isinstance(exc, (json.JSONDecodeError, ValueError, KeyError, IndexError, TypeError)):
        return "O site respondeu algo que o app não entende"
    return "Algo deu errado"


def detail(exc: BaseException) -> str:
    """The technical text, for the Details button."""
    name = type(exc).__name__
    text = str(exc)
    return f"{name}: {text}" if text else name
