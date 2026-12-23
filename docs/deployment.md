# Deployment

[Public replay](https://inferscale-replay.vercel.app) · [Local worker monitor](http://127.0.0.1:8000/admin/workers)

The public page is a standalone recording of fault-kill-1. It uses half-second intervals and groups client requests by the final worker in the log. This includes queue time and cannot identify every retry attempt. The local monitor reads live worker state.

## Rebuild the public files

Run from the repository root with Python 3.14. No API key is needed.

```powershell
python -m scripts.build_site
Copy-Item site/vercel.json site-build/vercel.json
python -m http.server 8080 --bind 127.0.0.1 --directory site-build
```

Visit http://127.0.0.1:8080 and check Jump to outage and Play. Deploy only the two files in site-build to the Vercel project inferscale-replay. The deployment is independent of GitHub pushes.

## Running the full service

Use Start.cmd or the Compose instructions in the README. The gateway keeps reservations and cache state in one process, polls workers every two seconds and appends request logs locally. The mock fault controls and health monitor are intended for local testing. Keep them on loopback.

## Benchmark provenance

The original trial metadata records revision `3ba601496a8df5cd6cf7fc7c0966510935cfd732`. Its identical source tree is available at `079ee101c14dbd0edae84ede1677935f4cf16916` after the Git identity update. The original measurements and settings are unchanged. See the assistance disclosure in [the report](report.md#assistance).
