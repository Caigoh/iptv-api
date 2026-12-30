# IPTV-API (Personal Fork)

This is a public fork of [Guovin/iptv-api](https://github.com/Guovin/iptv-api), licensed under **GNU AGPL-3.0**. This repository only contains the IPTV-API server, web panel, H68K/iStoreOS deployment template, and build-time patches. It does **not** include any TV-side player code or the closed-source CCTV Video gateway scripts.

## Customizations

- Panel and M3U share port `21029` via `panel-overlay/nginx.conf.template`.
- Cron-based scheduling: set `update_mode = cron` and a standard 5-field `update_cron` expression (for example `0 6,18 * * *`). The panel only shows the Cron field when this mode is selected.
- Chinese web panel with authentication, config validation, snapshots, logs and file management.
- H68K resource limits: 1 CPU, 768 MB memory, no container logs on disk, tmpfs for output/tmp.
- Local customizations are applied at image build time from `patches/cron_patch.json`; upstream source files stay clean for easier merges.

> Channel sources, the 6 categories and CCTV Video priority lines are runtime configuration stored in the deployment's `config/` directory. The `config/` folder in this repository is an early example snapshot and contains no panel password.

## H68K Deployment

Set the panel password with an environment variable (never commit it):

```bash
export PANEL_PASSWORD='your-panel-password'
docker compose -f docker-compose.h68k.yml up -d --build
```

- Panel: `http://192.168.2.1:21029/`
- M3U: `http://192.168.2.1:21029/m3u`
- EPG: `http://192.168.2.1:21029/epg/epg.gz`

## License and Third-Party Boundary

- License: [GNU AGPL-3.0](./LICENSE). Modifications to upstream files are documented in `patches/README.md`.
- The CCTV Video gateway is a separate closed-source service and is not distributed in this repository.
- No copyrighted live streams are bundled; users are responsible for ensuring their sources and usage comply with applicable laws.
