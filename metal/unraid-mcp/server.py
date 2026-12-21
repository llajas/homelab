"""Thin TLS entrypoint for the pinned Unraid MCP 0.15.0 image."""
import ssl
from ipaddress import IPv4Address
from pathlib import Path

import uvicorn
from unraid_mcp import cli

ROOT = Path(__file__).resolve().parent
TOOLS = 'whoami,list_vms,get_health_summary,get_array_status,list_disks,list_shares,list_docker_containers,get_system_info,get_system_metrics'


def main():
    def read(name):
        value = (ROOT / name).read_text().strip()
        if not value:
            raise ValueError(f'Empty {name}')
        return value

    peers = {str(IPv4Address(ip)) for ip in read('peers').splitlines()}
    token = read('bearer')
    key = read('api-key')
    if len(token) < 43 or token == key:
        raise ValueError('Use a distinct 256-bit bearer')
    cli.configure_logging('INFO', key, secrets=[token])
    settings = cli.load_settings(
        _env_file=None, UNRAID_API_URL='http://127.0.0.1:8080/graphql',
        UNRAID_API_KEY=key, UNRAID_MCP_BEARER_TOKEN=token,
        UNRAID_MCP_HOST='10.33.0.5', UNRAID_MCP_PORT=6750,
        UNRAID_MCP_ALLOWED_HOSTS='unraid.mgmt.lajas.tech:6750',
        UNRAID_MCP_TRANSPORT='streamable-http', UNRAID_MCP_TOOLS=TOOLS,
        UNRAID_MCP_ALLOW_RAW_QUERY=False, UNRAID_MCP_ALLOW_MUTATIONS=False,
        UNRAID_MCP_ALLOW_DANGEROUS=False,
    )
    app = cli._build_http_app(cli.build_server(settings), settings, token)

    async def restricted(scope, receive, send):
        if scope['type'] == 'http' and scope['client'][0] not in peers:
            await send({'type': 'http.response.start', 'status': 403, 'headers': []})
            await send({'type': 'http.response.body', 'body': b''})
            return
        await app(scope, receive, send)

    uvicorn.run(restricted, host=settings.host, port=settings.port,
                proxy_headers=False, ws='none', access_log=False, log_config=None,
                ssl_certfile=str(ROOT / 'server.crt'), ssl_keyfile=str(ROOT / 'server.key'),
                ssl_ca_certs=str(ROOT / 'client-ca.crt'), ssl_cert_reqs=ssl.CERT_REQUIRED)


if __name__ == '__main__':
    main()
