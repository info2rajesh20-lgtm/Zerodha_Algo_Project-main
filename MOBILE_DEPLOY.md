# Mobile App + Free Hosting

This project now supports a mobile-app style install using PWA features:

- Install on Android/iPhone from the browser home-screen flow
- Standalone app window with app icon and theme color
- Cached app shell for faster repeat loads

## Best free hosting option right now

The safest free path for this repo is a Docker-based host. This codebase already includes:

- `Dockerfile`
- `wsgi.py`
- `Procfile`
- `render.yaml`

If you want a no-code deploy button flow, use a host that can deploy directly from Docker.

## Koyeb deployment

1. Push this repo to GitHub.
2. Create a new Web Service in Koyeb from the GitHub repo.
3. Let Koyeb detect the `Dockerfile`.
4. Set the exposed port to `5000` if prompted.
5. Add your environment variables from `.env`.
6. Deploy and wait for `/health` to return `healthy`.

## Render deployment

1. Push this repo to GitHub.
2. Create a new Web Service in Render.
3. Choose `Docker` runtime.
4. Render can read `render.yaml`, or you can point it at the repo manually.
5. Add the same environment variables from `.env`.
6. Deploy and verify `/health`.

## Install on phone

After deploy:

1. Open the deployed URL on your phone.
2. Sign in.
3. Tap the install prompt, or use the browser menu and choose `Add to Home Screen`.

## Notes

- Some broker login steps may still open external auth pages; that is normal.
- For production secrets, do not commit `.env`, `.env.encrypted`, or private broker credentials.
- I prepared the app for hosting, but the final publish step still needs your hosting account.
